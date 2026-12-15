#!/usr/bin/env python3
"""
DocPulse — real-time alert delivery (Slack, Discord, email; Python stdlib only).

The alert pipeline already existed (open -> event -> SSE -> dashboard). What was
missing was the part that leaves the machine: this module. When a tracked link is
opened, every channel the workspace connected gets a message within a second —
a Slack webhook, a Discord webhook, or an email.

Delivery never blocks the redirect the client is waiting on: the open is handed to
a queue and two worker threads do the HTTP/SMTP work. Every attempt lands in a
ring buffer the dashboard can read (`GET /api/alerts/log`), so a silent failure is
visible instead of guessed at.

Configuration is per workspace and stored as JSON in
`$DOCPULSE_DATA_DIR/alerts.json`. Webhook URLs are treated as secrets: the API
returns them masked (`https://hooks.slack.com/…f3a2`) and never echoes the full
value back.

Email goes out through one of two paths, chosen by what is configured:
  * Resend HTTP API  — RESEND_API_KEY (+ RESEND_API_BASE, DOCPULSE_MAIL_FROM)
  * SMTP             — SMTP_HOST, SMTP_PORT, SMTP_USER, SMTP_PASS, SMTP_FROM
Both are optional: with neither, the email channel simply reports
`configured: false` and Slack/Discord alerts keep working.

Outbound webhook targets are checked before anything is sent: https only (http
only when DOCPULSE_ALLOW_HTTP_WEBHOOKS=1, which the tests set), no credentials in
the URL, and the host must resolve to a public address unless
DOCPULSE_ALLOW_PRIVATE_WEBHOOKS=1 — so a user cannot point DocPulse at
`http://169.254.169.254/` and read the host's metadata service through it.
Redirects are refused for the same reason.
"""

import html
import ipaddress
import json
import os
import queue
import re
import smtplib
import socket
import ssl
import threading
import time
import urllib.error
import urllib.parse
import urllib.request
from collections import deque
from email.message import EmailMessage
from email.utils import formatdate, make_msgid

EVENTS = ("first_open", "open", "reading")
DEFAULT_EVENTS = ["first_open", "open"]
CHANNELS = ("slack", "discord", "email")
PRO_CHANNELS = ("slack", "discord")     # email is available on Free too
TIMEOUT = float(os.environ.get("DOCPULSE_ALERT_TIMEOUT") or 6)
UA = "DocPulse-Alerts/1.0 (+https://getdocpulse.com)"

URL_RE = re.compile(r"^https?://[^\s/$.?#].[^\s]*$", re.I)


def _now():
    return time.time()


def _iso(ts=None):
    return time.strftime("%Y-%m-%dT%H:%M:%SZ", time.gmtime(ts or _now()))


def mask_url(url):
    if not url:
        return ""
    p = urllib.parse.urlsplit(url)
    tail = (p.path or "").strip("/").split("/")[-1][-4:]
    return "%s://%s/…%s" % (p.scheme, p.netloc, tail) if tail else "%s://%s/…" % (p.scheme, p.netloc)


def mask_email(addr):
    if not addr or "@" not in addr:
        return addr or ""
    name, dom = addr.split("@", 1)
    keep = name[:2] if len(name) > 2 else name[:1]
    return "%s…@%s" % (keep, dom)


# --------------------------------------------------------------------------- #
#  outbound target checks
# --------------------------------------------------------------------------- #

class _NoRedirect(urllib.request.HTTPRedirectHandler):
    def redirect_request(self, req, fp, code, msg, headers, newurl):
        return None  # refuse to follow: a redirect could reach an internal host


_OPENER = urllib.request.build_opener(_NoRedirect)


def check_target(url):
    """Return (ok, reason). Cheap SSRF guard for a user-supplied webhook URL."""
    if not url:
        return False, "empty"
    if not URL_RE.match(url):
        return False, "not_a_url"
    p = urllib.parse.urlsplit(url)
    allow_http = os.environ.get("DOCPULSE_ALLOW_HTTP_WEBHOOKS") == "1"
    if p.scheme != "https" and not (allow_http and p.scheme == "http"):
        return False, "https_required"
    if p.username or p.password:
        return False, "credentials_in_url"
    host = (p.hostname or "").lower()
    if not host:
        return False, "not_a_url"
    if os.environ.get("DOCPULSE_ALLOW_PRIVATE_WEBHOOKS") == "1":
        return True, "ok"
    if host in ("localhost", "localhost.localdomain") or host.endswith((".internal", ".local")):
        return False, "private_host"
    try:
        infos = socket.getaddrinfo(host, None)
    except OSError:
        return False, "unresolvable"
    for info in infos:
        try:
            ip = ipaddress.ip_address(info[4][0])
        except ValueError:
            return False, "unresolvable"
        if not ip.is_global or ip.is_multicast:
            return False, "private_host"
    return True, "ok"


# --------------------------------------------------------------------------- #
#  message bodies
# --------------------------------------------------------------------------- #

def _verb(kind):
    return {"first_open": "opened", "open": "reopened", "reading": "is reading"}.get(kind, "opened")


def _when(view):
    dur = int(view.get("durationMs") or 0)
    if dur >= 1000:
        return "%s in" % (("%dm %02ds" % (dur // 60000, (dur % 60000) // 1000))
                          if dur >= 60000 else "%ds" % (dur // 1000))
    return "just now"


def build_context(link, view, kind, workspace_name, dashboard_url):
    region = view.get("region") or "Unknown region"
    device = view.get("device") or "Unknown device"
    return {
        "kind": kind,
        "client": link.get("client") or "A client",
        "docTitle": link.get("docTitle") or "your document",
        "region": region,
        "device": device,
        "browser": view.get("browser") or "",
        "durationMs": int(view.get("durationMs") or 0),
        "workspace": workspace_name,
        "dashboardUrl": dashboard_url,
        "docUrl": link.get("shortUrl") or "",
        "token": link.get("token") or "",
        "at": view.get("at") or _iso(view.get("ts")),
    }


def _slack_payload(ctx):
    text = "%s %s %s “%s” — %s · %s · %s" % (
        "👀" if ctx["kind"] != "reading" else "📖",
        ctx["client"], _verb(ctx["kind"]), ctx["docTitle"],
        _when(ctx), ctx["region"], ctx["device"])
    fields = [
        {"type": "mrkdwn", "text": "*Document*\n%s" % ctx["docTitle"]},
        {"type": "mrkdwn", "text": "*Client*\n%s" % ctx["client"]},
        {"type": "mrkdwn", "text": "*When*\n%s" % _when(ctx)},
        {"type": "mrkdwn", "text": "*Where*\n%s · %s" % (ctx["region"], ctx["device"])},
    ]
    blocks = [
        {"type": "section", "text": {"type": "mrkdwn",
                                     "text": "*%s %s*" % (ctx["client"], _verb(ctx["kind"]))}},
        {"type": "section", "fields": fields},
    ]
    if ctx.get("dashboardUrl"):
        blocks.append({"type": "actions", "elements": [{
            "type": "button",
            "text": {"type": "plain_text", "text": "Open DocPulse"},
            "url": ctx["dashboardUrl"]}]})
    blocks.append({"type": "context", "elements": [{
        "type": "mrkdwn", "text": "%s · sent by DocPulse" % ctx["workspace"]}]})
    return {"text": text, "blocks": blocks,
            "unfurl_links": False, "unfurl_media": False}


def _discord_payload(ctx):
    fields = [
        {"name": "Document", "value": ctx["docTitle"][:1024], "inline": True},
        {"name": "Client", "value": ctx["client"][:1024], "inline": True},
        {"name": "When", "value": _when(ctx), "inline": True},
        {"name": "Where", "value": "%s · %s" % (ctx["region"], ctx["device"]), "inline": True},
    ]
    embed = {"title": "%s %s" % (ctx["client"], _verb(ctx["kind"])),
             "description": "“%s”" % ctx["docTitle"],
             "color": 0x4B4BF7, "fields": fields,
             "footer": {"text": "%s · DocPulse" % ctx["workspace"]}}
    if ctx.get("docUrl"):
        embed["url"] = ctx["docUrl"]
    return {"username": "DocPulse", "embeds": [embed],
            "allowed_mentions": {"parse": []}}


def _email_parts(ctx):
    subject = "%s %s “%s”" % (ctx["client"], _verb(ctx["kind"]), ctx["docTitle"])
    text = ("%s %s your document “%s”.\n\n"
            "When:  %s\nWhere: %s · %s\n\n"
            "Open the dashboard: %s\n\n— DocPulse for %s") % (
        ctx["client"], _verb(ctx["kind"]), ctx["docTitle"], _when(ctx),
        ctx["region"], ctx["device"], ctx.get("dashboardUrl") or "https://getdocpulse.com/app",
        ctx["workspace"])
    e = html.escape
    rows = [("Document", ctx["docTitle"]), ("Client", ctx["client"]),
            ("When", _when(ctx)), ("Where", "%s · %s" % (ctx["region"], ctx["device"]))]
    row_html = "".join(
        '<tr><td style="padding:6px 14px 6px 0;color:#8B93A7;font-size:12px;'
        'white-space:nowrap">%s</td><td style="padding:6px 0;color:#14161C;'
        'font-size:13px;font-weight:600">%s</td></tr>' % (e(k), e(v)) for k, v in rows)
    button = ""
    if ctx.get("dashboardUrl"):
        button = ('<p style="margin:22px 0 0"><a href="%s" style="background:#4B4BF7;'
                  'color:#fff;text-decoration:none;padding:10px 18px;border-radius:8px;'
                  'font-size:13px;font-weight:600">Open DocPulse</a></p>'
                  % e(ctx["dashboardUrl"]))
    body = (
        '<div style="font:15px/1.55 -apple-system,BlinkMacSystemFont,\'Segoe UI\','
        'Inter,system-ui,sans-serif;background:#F6F7FB;padding:26px">'
        '<div style="max-width:520px;margin:0 auto;background:#fff;border-radius:14px;'
        'padding:26px 26px 22px;border:1px solid #E6E8F0">'
        '<p style="margin:0 0 4px;color:#4B4BF7;font-size:11px;font-weight:700;'
        'letter-spacing:.08em;text-transform:uppercase">DocPulse alert</p>'
        '<h1 style="margin:0 0 14px;font-size:18px;color:#14161C;letter-spacing:-.01em">'
        '%s %s your document</h1>'
        '<table style="border-collapse:collapse">%s</table>%s'
        '<p style="margin:24px 0 0;color:#9AA1B2;font-size:11px">Sent by DocPulse'
        ' for %s · you can turn these off in the dashboard.</p>'
        '</div></div>' % (e(ctx["client"]), e(_verb(ctx["kind"])), row_html, button,
                          e(ctx["workspace"])))
    return subject, text, body


# --------------------------------------------------------------------------- #
#  the notifier
# --------------------------------------------------------------------------- #

class Alerts:
    def __init__(self, data_dir):
        self.lock = threading.RLock()
        self.data_dir = data_dir
        self.path = os.path.join(data_dir, "alerts.json") if data_dir else None
        self.settings = {}       # ws -> {slack:{url,enabled}, discord:{}, email:{to,enabled}, events:[]}
        self.log = deque(maxlen=400)
        self.q = queue.Queue(maxsize=500)
        self._load()
        for i in range(2):
            t = threading.Thread(target=self._work, daemon=True, name="docpulse-alerts-%d" % i)
            t.start()

    # -- persistence ---------------------------------------------------------
    def _load(self):
        if not self.path or not os.path.isfile(self.path):
            return
        try:
            with open(self.path, "r", encoding="utf-8") as f:
                self.settings = (json.load(f) or {}).get("settings") or {}
        except Exception as e:
            print("  alerts: could not read %s (%s) — starting empty" % (self.path, e))
            self.settings = {}

    def _save(self):
        if not self.path:
            return
        try:
            os.makedirs(self.data_dir, exist_ok=True)
            tmp = self.path + ".tmp"
            with open(tmp, "w", encoding="utf-8") as f:
                json.dump({"settings": self.settings}, f, indent=1, sort_keys=True)
            os.replace(tmp, self.path)
        except Exception as e:
            print("  alerts: could not write %s (%s)" % (self.path, e))

    # -- configuration -------------------------------------------------------
    def _default(self):
        return {"slack": {"url": "", "enabled": False},
                "discord": {"url": "", "enabled": False},
                "email": {"to": "", "enabled": False},
                "events": list(DEFAULT_EVENTS)}

    def raw(self, ws):
        with self.lock:
            cur = self.settings.get(ws) or {}
        out = self._default()
        for ch in CHANNELS:
            out[ch].update(cur.get(ch) or {})
        out["events"] = cur.get("events") or list(DEFAULT_EVENTS)
        return out

    def public(self, ws, plan):
        cfg = self.raw(ws)
        out = {"workspace": ws, "plan": plan,
               "events": cfg["events"],
               "emailConfigured": email_configured(),
               "channels": {}}
        for ch in CHANNELS:
            url = cfg[ch].get("url") or ""
            to = cfg[ch].get("to") or ""
            out["channels"][ch] = {
                "enabled": bool(cfg[ch].get("enabled")),
                "locked": ch in PRO_CHANNELS and plan == "free",
                "target": mask_url(url) if ch != "email" else mask_email(to),
                "set": bool(url if ch != "email" else to),
            }
        return out

    def update(self, ws, patch, plan):
        """Validate and store a settings patch. Returns (ok, error)."""
        if not isinstance(patch, dict):
            return False, "bad_body"
        cfg = self.raw(ws)
        events = patch.get("events")
        if events is not None:
            if not isinstance(events, list) or any(e not in EVENTS for e in events):
                return False, "bad_events"
            cfg["events"] = [e for e in EVENTS if e in events] or list(DEFAULT_EVENTS)
        for ch in CHANNELS:
            incoming = patch.get(ch)
            if incoming is None:
                continue
            if not isinstance(incoming, dict):
                return False, "bad_channel_" + ch
            cur = cfg[ch]
            if ch in PRO_CHANNELS and plan == "free" and (
                    incoming.get("enabled") or incoming.get("url")):
                return False, "pro_required_" + ch
            if "url" in incoming:
                url = (incoming.get("url") or "").strip()
                if url:
                    ok, why = check_target(url)
                    if not ok:
                        return False, "bad_url_" + ch + ":" + why
                cur["url"] = url
            if ch == "email" and "to" in incoming:
                to = (incoming.get("to") or "").strip()
                if to and not re.match(r"^[^@\s]+@[^@\s]+\.[^@\s]{2,}$", to):
                    return False, "bad_email"
                if to and ch == "email" and not email_configured():
                    return False, "email_not_configured"
                cur["to"] = to
            if "enabled" in incoming:
                want = bool(incoming.get("enabled"))
                if want and ch != "email" and not cur.get("url"):
                    return False, "missing_url_" + ch
                if want and ch == "email" and not (cur.get("to") and email_configured()):
                    return False, "missing_email"
                cur["enabled"] = want
            cfg[ch] = cur
        with self.lock:
            self.settings[ws] = cfg
            self._save()
        return True, "saved"

    # -- delivery ------------------------------------------------------------
    def _record(self, ws, channel, status, detail="", event=None):
        entry = {"at": _iso(), "workspace": ws, "channel": channel,
                 "status": status, "detail": detail,
                 "event": event or "", "client": "", "docTitle": ""}
        with self.lock:
            self.log.append(entry)
        return entry

    def notify_open(self, link, view, kind, workspace_name, dashboard_url, plan):
        """Called from the tracked-link handler. Never blocks, never raises."""
        try:
            ws = link.get("ws") or "demo"
            cfg = self.raw(ws)
            if kind not in cfg["events"]:
                return 0
            # a lapsed subscription stops the paid channels, even if left enabled
            allowed = [ch for ch in CHANNELS
                       if cfg[ch].get("enabled") and cfg[ch].get("url" if ch != "email" else "to")
                       and not (ch in PRO_CHANNELS and plan == "free")]
            per_link = (link.get("notify") or {})
            if per_link.get("email") is False:
                allowed = [c for c in allowed if c != "email"]
            if per_link.get("slack") is False:
                allowed = [c for c in allowed if c != "slack"]
            if not allowed:
                return 0
            ctx = build_context(link, view, kind, workspace_name, dashboard_url)
            for ch in allowed:
                self.q.put_nowait({"ws": ws, "channel": ch, "target": cfg[ch].get("url") or cfg[ch].get("to"),
                                   "ctx": ctx})
            return len(allowed)
        except queue.Full:
            self._record(link.get("ws") or "demo", "queue", "dropped", "alert queue full")
            return 0
        except Exception as e:  # a broken alert must never break a page view
            self._record(link.get("ws") or "demo", "-", "error", str(e)[:120])
            return 0

    def test(self, ws, workspace_name, plan, dashboard_url="https://getdocpulse.com/app"):
        """Send a test alert to every enabled channel, synchronously."""
        cfg = self.raw(ws)
        sample_link = {"client": "Acme Corp", "docTitle": "Q1 Brand Refresh — Proposal",
                       "token": "test", "ws": ws}
        sample_view = {"region": "Austin, US", "device": "Desktop", "browser": "Chrome",
                       "durationMs": 132000, "at": _iso()}
        ctx = build_context(sample_link, sample_view, "first_open", workspace_name, dashboard_url)
        out = []
        for ch in CHANNELS:
            if not cfg[ch].get("enabled"):
                continue
            if ch in PRO_CHANNELS and plan == "free":
                out.append({"channel": ch, "status": "locked", "detail": "pro_required"})
                continue
            target = cfg[ch].get("url") or cfg[ch].get("to")
            if not target:
                out.append({"channel": ch, "status": "skipped", "detail": "no_target"})
                continue
            status, detail = self._deliver(ch, target, ctx, ws, test=True)
            out.append({"channel": ch, "status": status, "detail": detail})
        if not out:
            return [{"channel": "-", "status": "skipped", "detail": "no_channels_enabled"}]
        return out

    def _work(self):
        while True:
            job = self.q.get()
            try:
                self._deliver(job["channel"], job["target"], job["ctx"], job["ws"])
            except Exception as e:
                self._record(job["ws"], job["channel"], "error", str(e)[:160])
            finally:
                self.q.task_done()

    def _deliver(self, channel, target, ctx, ws, test=False):
        if channel in ("slack", "discord"):
            ok, why = check_target(target)
            if not ok:
                self._record(ws, channel, "error", "target " + why, ctx.get("kind"))
                return "error", "target_" + why
            payload = _slack_payload(ctx) if channel == "slack" else _discord_payload(ctx)
            body = json.dumps(payload).encode()
            req = urllib.request.Request(
                target, data=body, method="POST",
                headers={"Content-Type": "application/json", "User-Agent": UA})
            try:
                with _OPENER.open(req, timeout=TIMEOUT) as r:
                    r.read(2048)
                    status = r.status
                self._record(ws, channel, "sent" if status < 300 else "error",
                             "HTTP %d" % status, ctx.get("kind"))
                return ("sent", "HTTP %d" % status) if status < 300 else ("error", "HTTP %d" % status)
            except urllib.error.HTTPError as e:
                self._record(ws, channel, "error", "HTTP %d" % e.code, ctx.get("kind"))
                return "error", "HTTP %d" % e.code
            except (urllib.error.URLError, OSError, ValueError) as e:
                detail = getattr(e, "reason", None) or str(e)
                self._record(ws, channel, "error", str(detail)[:120], ctx.get("kind"))
                return "error", str(detail)[:120]

        if channel == "email":
            if not email_configured():
                self._record(ws, "email", "error", "email_not_configured", ctx.get("kind"))
                return "error", "email_not_configured"
            subject, text, body = _email_parts(ctx)
            try:
                via = _send_email(target, subject, text, body)
                self._record(ws, "email", "sent", via, ctx.get("kind"))
                return "sent", via
            except Exception as e:
                self._record(ws, "email", "error", str(e)[:140], ctx.get("kind"))
                return "error", str(e)[:140]
        return "error", "unknown_channel"

    def recent(self, ws=None, limit=20):
        with self.lock:
            items = list(self.log)
        if ws:
            items = [i for i in items if i["workspace"] == ws]
        return items[-limit:][::-1]


# --------------------------------------------------------------------------- #
#  email transports
# --------------------------------------------------------------------------- #

def email_configured():
    if os.environ.get("RESEND_API_KEY"):
        return True
    return bool(os.environ.get("SMTP_HOST") and (os.environ.get("SMTP_FROM")
                                                 or os.environ.get("SMTP_USER")))


def _from_address():
    return (os.environ.get("DOCPULSE_MAIL_FROM")
            or os.environ.get("SMTP_FROM")
            or "DocPulse alerts <alerts@getdocpulse.com>")


def _send_email(to, subject, text, body):
    if os.environ.get("RESEND_API_KEY"):
        base = (os.environ.get("RESEND_API_BASE") or "https://api.resend.com").rstrip("/")
        payload = json.dumps({"from": _from_address(), "to": [to], "subject": subject,
                              "text": text, "html": body}).encode()
        req = urllib.request.Request(
            base + "/emails", data=payload, method="POST",
            headers={"Authorization": "Bearer " + os.environ["RESEND_API_KEY"],
                     "Content-Type": "application/json", "User-Agent": UA})
        with _OPENER.open(req, timeout=TIMEOUT) as r:
            data = json.loads(r.read().decode() or "{}")
        return "resend:" + str(data.get("id") or "ok")

    host = os.environ["SMTP_HOST"]
    port = int(os.environ.get("SMTP_PORT") or 587)
    sender = os.environ.get("SMTP_FROM") or os.environ.get("SMTP_USER")
    user = os.environ.get("SMTP_USER") or ""
    password = os.environ.get("SMTP_PASS") or ""
    msg = EmailMessage()
    msg["From"] = sender
    msg["To"] = to
    msg["Subject"] = subject
    msg["Date"] = formatdate(localtime=True)
    msg["Message-ID"] = make_msgid(domain="getdocpulse.com")
    msg["Auto-Submitted"] = "auto-generated"
    msg.set_content(text)
    msg.add_alternative(body, subtype="html")
    if port == 465:
        conn = smtplib.SMTP_SSL(host, port, timeout=TIMEOUT,
                                context=ssl.create_default_context())
    else:
        conn = smtplib.SMTP(host, port, timeout=TIMEOUT)
        if os.environ.get("SMTP_STARTTLS", "1") != "0":
            conn.starttls(context=ssl.create_default_context())
    try:
        if user:
            conn.login(user, password)
        conn.send_message(msg)
    finally:
        try:
            conn.quit()
        except Exception:
            pass
    return "smtp:" + host
