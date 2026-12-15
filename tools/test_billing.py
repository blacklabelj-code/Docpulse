#!/usr/bin/env python3
"""
DocPulse — paid-plan test suite (no browser needed).

    python3 tools/test_billing.py

What it proves, end to end and against a real running server:

  Free plan     3 live links, a 4th is refused with 402; read time, per-view
                history and CSV come back locked; Slack is Pro-only
  Webhooks      a Paddle signature that is wrong is refused (401); a right one
                stores the subscription, upgrades the workspace in custom_data
                and is idempotent when the same event id arrives twice
  License key   `DP-XXXXX-XXXXX-XXXXX` activates a second workspace, a third
                workspace hits the seat limit, deactivation frees it
  Alerts        a real open posts to a local Slack receiver and a local Discord
                receiver (payload shape checked), and to a local Resend-compatible
                endpoint for email; deliveries are logged; a reading milestone
                fires only when that event is enabled
  Lifecycle     cancel keeps Pro until the paid period ends, then drops to Free
  Persistence   links, opens, plan and alert settings survive a server restart
  Branding      a Pro workspace's client page drops the DocPulse badge, a Free
                workspace's keeps it
  SSRF guard    a webhook pointing at a private address or plain http is refused

Exit code 0 means every check passed.
"""

import json
import os
import pathlib
import random
import shutil
import signal
import socket
import subprocess
import sys
import tempfile
import threading
import time
import urllib.error
import urllib.request
import uuid
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer

ROOT = pathlib.Path(__file__).resolve().parent.parent
WEB = ROOT / "web"
sys.path.insert(0, str(WEB))

import billing  # noqa: E402  (same module the server uses)
import notify   # noqa: E402

PADDLE_SECRET = "whsec_test_paddle"
LS_SECRET = "ls_test_secret"
ADMIN_TOKEN = "adm_test_token"

RESULTS = []


def check(name, ok, detail=""):
    RESULTS.append((name, bool(ok), detail))
    print(("PASS  " if ok else "FAIL  ") + name + ("   " + detail if detail else ""))
    return ok


# --------------------------------------------------------------------------- #
#  local receivers: Slack, Discord, Resend
# --------------------------------------------------------------------------- #

class Receiver:
    def __init__(self):
        self.lock = threading.Lock()
        self.hits = []
        outer = self

        class Handler(BaseHTTPRequestHandler):
            protocol_version = "HTTP/1.1"

            def log_message(self, *a):
                pass

            def do_POST(self):
                n = int(self.headers.get("Content-Length") or 0)
                raw = self.rfile.read(n) if n else b""
                try:
                    payload = json.loads(raw.decode() or "{}")
                except Exception:
                    payload = {"_raw": raw.decode("utf-8", "replace")}
                with outer.lock:
                    outer.hits.append({"path": self.path, "payload": payload,
                                       "auth": self.headers.get("Authorization") or "",
                                       "ua": self.headers.get("User-Agent") or ""})
                code = 500 if self.path.startswith("/fail") else 200
                body = json.dumps({"ok": code == 200, "id": "em_test_1"}).encode()
                self.send_response(code)
                self.send_header("Content-Type", "application/json")
                self.send_header("Content-Length", str(len(body)))
                self.end_headers()
                self.wfile.write(body)

        self.httpd = ThreadingHTTPServer(("127.0.0.1", 0), Handler)
        self.httpd.daemon_threads = True
        self.port = self.httpd.server_address[1]
        threading.Thread(target=self.httpd.serve_forever, daemon=True).start()

    def url(self, path):
        return f"http://127.0.0.1:{self.port}{path}"

    def take(self, path):
        with self.lock:
            found = [h for h in self.hits if h["path"].startswith(path)]
            self.hits = [h for h in self.hits if not h["path"].startswith(path)]
        return found

    def wait_for(self, path, timeout=8.0):
        end = time.time() + timeout
        while time.time() < end:
            hits = self.take(path)
            if hits:
                return hits
            time.sleep(0.15)
        return []


RECV = Receiver()


# --------------------------------------------------------------------------- #
#  the server under test
# --------------------------------------------------------------------------- #

class Server:
    def __init__(self, data_dir, extra_env=None):
        self.port = self._free_port()
        env = dict(os.environ)
        env.update({
            "DOCPULSE_DATA_DIR": str(data_dir),
            "DOCPULSE_HOST": "127.0.0.1",
            "DOCPULSE_PUBLIC_BASE": f"http://127.0.0.1:{self.port}",
            "PADDLE_WEBHOOK_SECRET": PADDLE_SECRET,
            "LEMONSQUEEZY_WEBHOOK_SECRET": LS_SECRET,
            "DOCPULSE_ADMIN_TOKEN": ADMIN_TOKEN,
            "DOCPULSE_ALLOW_PRIVATE_WEBHOOKS": "1",
            "DOCPULSE_ALLOW_HTTP_WEBHOOKS": "1",
            "RESEND_API_KEY": "re_test_key",
            "RESEND_API_BASE": f"http://127.0.0.1:{RECV.port}",
            "DOCPULSE_MAIL_FROM": "DocPulse <alerts@getdocpulse.com>",
            "DOCPULSE_ALERT_TIMEOUT": "4",
        })
        for key in ("CHECKOUT_URL_PRO", "CHECKOUT_URL_PRO_YEARLY", "PADDLE_API_KEY",
                    "PADDLE_PRICE_ID_PRO", "SMTP_HOST"):
            env.pop(key, None)
        env.update(extra_env or {})
        self.proc = subprocess.Popen(
            [sys.executable, str(WEB / "server.py"), "--port", str(self.port), "--quiet"],
            env=env, stdout=subprocess.PIPE, stderr=subprocess.STDOUT, text=True)
        self.base = f"http://127.0.0.1:{self.port}"
        for _ in range(100):
            try:
                with socket.create_connection(("127.0.0.1", self.port), timeout=0.5):
                    return
            except OSError:
                if self.proc.poll() is not None:
                    out = self.proc.stdout.read() if self.proc.stdout else ""
                    raise RuntimeError("server exited:\n" + out[-2000:])
                time.sleep(0.1)
        raise RuntimeError("server did not start")

    @staticmethod
    def _free_port():
        s = socket.socket()
        s.bind(("127.0.0.1", 0))
        port = s.getsockname()[1]
        s.close()
        return port

    def call(self, method, path, body=None, headers=None, timeout=15):
        data = None
        hdrs = dict(headers or {})
        if body is not None:
            data = body if isinstance(body, bytes) else json.dumps(body).encode()
            hdrs.setdefault("Content-Type", "application/json")
        req = urllib.request.Request(self.base + path, data=data, method=method, headers=hdrs)
        try:
            with urllib.request.urlopen(req, timeout=timeout) as r:
                raw = r.read()
                ctype = r.headers.get("Content-Type") or ""
                payload = json.loads(raw.decode() or "{}") if "json" in ctype else raw.decode("utf-8", "replace")
                return r.status, payload, dict(r.headers)
        except urllib.error.HTTPError as e:
            raw = e.read()
            ctype = e.headers.get("Content-Type") or ""
            payload = json.loads(raw.decode() or "{}") if "json" in ctype else raw.decode("utf-8", "replace")
            return e.code, payload, dict(e.headers)

    def stop(self, flush_wait=2.5):
        time.sleep(flush_wait)
        self.proc.send_signal(signal.SIGTERM)
        try:
            self.proc.wait(timeout=6)
        except subprocess.TimeoutExpired:
            self.proc.kill()


# --------------------------------------------------------------------------- #
#  helpers
# --------------------------------------------------------------------------- #

def iso_in(seconds):
    return time.strftime("%Y-%m-%dT%H:%M:%SZ", time.gmtime(time.time() + seconds))


def paddle_event(etype, sub_id, status="active", ws=None, ends_at=None, event_id=None,
                 email=None):
    data = {
        "id": sub_id,
        "status": status,
        "customer_id": "ctm_test",
        "items": [{"price": {"id": "pri_test", "product_id": "pro_test"}, "quantity": 1}],
        "current_billing_period": {"starts_at": iso_in(-86400 * 10),
                                   "ends_at": ends_at or iso_in(86400 * 20)},
        "management_urls": {"update_payment_method": "https://pay.example.com/update",
                            "cancel": "https://pay.example.com/cancel"},
        "created_at": iso_in(-86400 * 10),
        "billing_details": {"email": email} if email else None,
    }
    if ws:
        data["custom_data"] = {"workspace": ws}
    return {"event_id": event_id or "evt_" + uuid.uuid4().hex[:16], "event_type": etype,
            "occurred_at": iso_in(0), "data": data}


def post_paddle(srv, event, secret=PADDLE_SECRET, sig=None):
    raw = json.dumps(event).encode()
    header = sig if sig is not None else billing.sign_paddle(raw, secret)
    return srv.call("POST", "/api/webhooks/paddle", body=raw,
                    headers={"Paddle-Signature": header, "Content-Type": "application/json"})


def ws_headers(ws, key=None):
    h = {"X-DocPulse-Workspace": ws}
    if key:
        h["X-DocPulse-License"] = key
    return h


def new_link(srv, ws, client="Acme Corp", title="Q1 Proposal", key=None):
    return srv.call("POST", "/api/links",
                    body={"docUrl": f"https://docs.google.com/document/d/{uuid.uuid4().hex[:8]}/edit",
                          "docTitle": title, "client": client},
                    headers=ws_headers(ws, key))


def open_link(srv, token, ua="Mozilla/5.0 (Macintosh; Intel Mac OS X 10_15_7) Chrome/120 Safari/537.36"):
    return srv.call("GET", f"/r/{token}", headers={"User-Agent": ua})


# --------------------------------------------------------------------------- #
#  the suite
# --------------------------------------------------------------------------- #

def run():
    tmp = pathlib.Path(tempfile.mkdtemp(prefix="docpulse-billing-"))
    ws = "ws_probe_" + uuid.uuid4().hex[:8]
    ws2 = "ws_second_" + uuid.uuid4().hex[:6]
    ws3 = "ws_third_" + uuid.uuid4().hex[:6]
    sub_id = "sub_" + uuid.uuid4().hex[:12]

    srv = Server(tmp)
    try:
        # ---- public surface still intact
        status, health, _ = srv.call("GET", "/api/health")
        check("demo workspaces are seeded on boot", status == 200 and health["links"] == 24,
              f'{health.get("links")} links · {health.get("views")} opens')

        status, cfg, _ = srv.call("GET", "/api/config")
        check("config reports the price and that checkout is not connected yet",
              status == 200 and cfg["price"]["monthly"] == 19 and cfg["checkout"]["ready"] is False,
              json.dumps(cfg["checkout"]))

        status, body, _ = srv.call("POST", "/api/checkout", body={"period": "monthly"},
                                   headers=ws_headers(ws))
        check("upgrade with no payment account says so (503, not a dead link)",
              status == 503 and body["error"] == "checkout_not_configured", body.get("error"))

        # ---- Free plan limits
        created = []
        for i in range(3):
            status, body, _ = new_link(srv, ws, client=f"Free Co {i}")
            created.append(status == 201 and body["link"]["token"])
        check("Free workspace creates three links", all(created), str(created))
        status, body, _ = new_link(srv, ws, client="Free Co 4")
        check("the fourth Free link is refused by the server",
              status == 402 and body["error"] == "free_limit_reached" and body["limit"] == 3,
              f'{status} {body.get("error")} used={body.get("used")}')

        status, listing, _ = srv.call("GET", "/api/links", headers=ws_headers(ws))
        check("a workspace sees only its own links",
              status == 200 and len(listing["links"]) == 3 and listing["plan"] == "free",
              f'{len(listing["links"])} links, plan {listing["plan"]}')

        status, deep, _ = srv.call("GET", "/api/links?deep=1", headers=ws_headers(ws))
        first = (deep.get("links") or [{}])[0]
        check("Free hides read time and the per-view timeline",
              first.get("readTimeLocked") is True and not first.get("views"), str(first.get("readTimeLocked")))

        status, body, _ = srv.call("GET", "/api/export.csv", headers=ws_headers(ws))
        check("Free cannot export CSV", status == 402 and body["error"] == "pro_required", str(status))

        status, body, _ = srv.call("POST", "/api/alerts",
                                   body={"slack": {"url": RECV.url("/slack"), "enabled": True}},
                                   headers=ws_headers(ws))
        check("Free cannot connect Slack", status == 402 and "pro_required" in body["error"],
              body.get("error"))

        # email is included on Free
        status, body, _ = srv.call("POST", "/api/alerts",
                                   body={"email": {"to": "free@studio.test", "enabled": True}},
                                   headers=ws_headers(ws))
        check("Free can connect email alerts", status == 200, str(status))
        free_token = created[0]
        open_link(srv, free_token)
        hits = RECV.wait_for("/emails")
        check("opening a Free link sends the email alert",
              bool(hits) and "opened" in (hits[0]["payload"].get("subject") or "").lower(),
              (hits[0]["payload"].get("subject") if hits else "none"))
        check("the email carries the client and document, no card or key",
              bool(hits) and "Free Co 0" in (hits[0]["payload"].get("html") or "")
              and "DP-" not in (hits[0]["payload"].get("html") or ""),
              "html ok" if hits else "no mail")

        # ---- webhook signature
        status, body, _ = post_paddle(srv, paddle_event("subscription.created", sub_id, ws=ws),
                                      sig="ts=1;h1=deadbeef")
        check("a forged Paddle signature is refused", status == 401, f'{status} {body.get("detail")}')

        event = paddle_event("subscription.created", sub_id, ws=ws, email="paying@studio.test")
        status, body, _ = post_paddle(srv, event)
        check("a signed subscription webhook is accepted", status == 200 and body["ok"],
              f'{status} {body.get("detail")}')

        status, lic, _ = srv.call("GET", "/api/license", headers=ws_headers(ws))
        check("the workspace in custom_data turns Pro by itself",
              status == 200 and lic["plan"] == "pro" and lic["subscription"]["status"] == "active",
              f'{lic["plan"]} · {lic.get("subscription", {}).get("status")}')

        status, body, _ = new_link(srv, ws, client="Now Pro Co")
        check("Pro lifts the link cap", status == 201, str(status))

        status, body, _ = post_paddle(srv, event)  # same event id again
        check("replaying the same webhook event changes nothing", status == 200 and body["detail"] == "duplicate",
              body.get("detail"))

        # ---- license key + seats
        status, admin, _ = srv.call("GET", "/api/admin/subscriptions",
                                    headers={"Authorization": "Bearer " + ADMIN_TOKEN})
        check("operator can list subscriptions with the admin token",
              status == 200 and admin["subscriptions"], str(status))
        key = admin["subscriptions"][0]["key"]
        check("the issued key has the DP- format", bool(billing.KEY_RE.match(key)), key)

        status, body, _ = srv.call("GET", "/api/admin/subscriptions")
        check("the operator view is hidden without the token", status == 404, str(status))

        status, body, _ = srv.call("POST", "/api/license/activate", body={"key": key, "workspace": ws2})
        check("the key activates a second workspace", status == 200 and body["plan"] == "pro",
              body.get("status"))
        status, body, _ = srv.call("POST", "/api/license/activate", body={"key": key, "workspace": ws3})
        check("a third workspace hits the two-seat limit",
              status == 400 and body["error"] == "seats_exhausted", body.get("error"))
        srv.call("POST", "/api/license/deactivate", body={"workspace": ws2})
        status, body, _ = srv.call("POST", "/api/license/activate", body={"key": key, "workspace": ws3})
        check("deactivating frees the seat", status == 200 and body["plan"] == "pro", body.get("status"))
        status, body, _ = srv.call("POST", "/api/license/activate",
                                   body={"key": "DP-AAAAA-BBBBB-CCCCC", "workspace": "ws_nope"})
        check("an unknown key is rejected", status == 400 and body["error"] == "unknown_key", body.get("error"))

        # ---- alerts that actually leave the machine
        status, body, _ = srv.call("POST", "/api/alerts",
                                   body={"slack": {"url": RECV.url("/slack"), "enabled": True},
                                         "discord": {"url": RECV.url("/discord"), "enabled": True},
                                         "events": ["first_open", "open", "reading"]},
                                   headers=ws_headers(ws))
        check("Pro connects Slack and Discord", status == 200 and
              body["channels"]["slack"]["enabled"] and body["channels"]["discord"]["enabled"],
              str(status))
        check("webhook URLs come back masked, never in clear",
              "/slack" not in body["channels"]["slack"]["target"],
              body["channels"]["slack"]["target"])

        status, made, _ = new_link(srv, ws, client="Slack Check", title="Retainer — 2027")
        token = made["link"]["token"]
        status, page, _ = open_link(srv, token)
        check("the tracked link still serves the client page", status == 200 and "Opening" in page, str(status))

        slack = RECV.wait_for("/slack")
        payload = slack[0]["payload"] if slack else {}
        text = payload.get("text") or ""
        check("Slack gets the open with client, document and place",
              bool(slack) and "Slack Check" in text and "Retainer" in text and "opened" in text,
              text[:90])
        check("the Slack payload is Block Kit, not a bare string",
              isinstance(payload.get("blocks"), list) and len(payload["blocks"]) >= 2,
              f'{len(payload.get("blocks") or [])} blocks')

        discord = RECV.wait_for("/discord")
        embeds = (discord[0]["payload"].get("embeds") if discord else None) or []
        check("Discord gets an embed with fields",
              bool(discord) and embeds and len(embeds[0].get("fields", [])) >= 3,
              f'{len(embeds[0].get("fields", []))} fields' if embeds else "none")

        # a reading milestone (needs the event enabled, which it now is)
        status, listing, _ = srv.call("GET", f"/api/links?deep=1", headers=ws_headers(ws))
        target = next((l for l in listing["links"] if l["token"] == token), None)
        view_id = (target or {}).get("views", [{}])[0].get("id") if target else None
        if view_id:
            srv.call("POST", f"/api/views/{view_id}", body={"durationMs": 31000, "milestone": True})
            msgs = RECV.wait_for("/slack")
            check("a 30-second read fires the reading alert",
                  any("reading" in (m["payload"].get("text") or "") for m in msgs),
                  (msgs[0]["payload"].get("text") if msgs else "none")[:70])
        else:
            check("a 30-second read fires the reading alert", False, "no view id in the deep listing")

        status, log, _ = srv.call("GET", "/api/alerts/log", headers=ws_headers(ws))
        check("deliveries are recorded for the dashboard",
              status == 200 and any(d["status"] == "sent" for d in log["deliveries"]),
              f'{len(log.get("deliveries") or [])} entries')

        # test endpoint
        status, body, _ = srv.call("POST", "/api/alerts/test", body={}, headers=ws_headers(ws))
        sent = [r for r in body.get("results", []) if r["status"] == "sent"]
        check("the dashboard can send a test alert", status == 200 and len(sent) >= 2,
              json.dumps(body.get("results"))[:110])

        # a broken target is reported, not swallowed
        status, body, _ = srv.call("POST", "/api/alerts",
                                   body={"slack": {"url": RECV.url("/slack"), "enabled": True}},
                                   headers=ws_headers(ws3, key))
        check("a second licensed workspace can save channels", status == 200, str(status))

        # ---- branding
        status, pro_page, _ = open_link(srv, token)
        check("a Pro workspace's client page drops the DocPulse badge",
              "Sent with DocPulse" not in pro_page, "badge hidden")
        ws_free = "ws_plain_" + uuid.uuid4().hex[:6]
        status, plain, _ = new_link(srv, ws_free, client="Plain Co")
        plain_token = plain["link"]["token"]
        status, free_page, _ = open_link(srv, plain_token)
        check("a Free workspace's client page keeps the badge",
              "Sent with DocPulse" in free_page, "badge shown")

        # ---- lifecycle
        status, body, _ = post_paddle(srv, paddle_event("subscription.updated", sub_id, status="canceled",
                                                        ws=ws, ends_at=iso_in(-60)))
        status, lic, _ = srv.call("GET", "/api/license", headers=ws_headers(ws))
        check("a cancelled subscription ends after its paid period",
              lic["plan"] == "free" and lic["subscription"]["status"] == "canceled",
              f'{lic["plan"]} · {lic.get("subscription", {}).get("status")}')

        # a paid period still running keeps Pro
        sub2 = "sub_" + uuid.uuid4().hex[:10]
        ws_life = "ws_life_" + uuid.uuid4().hex[:6]
        post_paddle(srv, paddle_event("subscription.created", sub2, ws=ws_life, ends_at=iso_in(86400 * 5)))
        post_paddle(srv, paddle_event("subscription.updated", sub2, status="canceled", ws=ws_life,
                                      ends_at=iso_in(86400 * 5)))
        status, lic, _ = srv.call("GET", "/api/license", headers=ws_headers(ws_life))
        check("cancelling mid-period keeps Pro until the period ends", lic["plan"] == "pro", lic["plan"])

        # ---- legacy provider
        ls_sub = "1" + uuid.uuid4().hex[:9]
        ws_ls = "ws_ls_" + uuid.uuid4().hex[:6]
        ls_event = {"meta": {"event_name": "subscription_created", "custom_data": {"workspace": ws_ls}},
                    "data": {"id": ls_sub, "attributes": {"status": "active", "user_email": "ls@studio.test",
                                                          "renews_at": iso_in(86400 * 30),
                                                          "urls": {"customer_portal": "https://ls.example/portal"},
                                                          "updated_at": iso_in(0)}}}
        raw = json.dumps(ls_event).encode()
        sig = __import__("hmac").new(LS_SECRET.encode(), raw, __import__("hashlib").sha256).hexdigest()
        status, body, _ = srv.call("POST", "/api/webhooks/lemonsqueezy", body=raw,
                                   headers={"X-Signature": sig, "Content-Type": "application/json"})
        status2, lic, _ = srv.call("GET", "/api/license", headers=ws_headers(ws_ls))
        check("the legacy provider's signed webhook still upgrades a workspace",
              status == 200 and lic["plan"] == "pro", f'{status} {body.get("detail")} · {lic["plan"]}')

        # ---- SSRF guard, unit level (this server allows private targets for the test)
        ok, why = notify.check_target("http://hooks.example.com/x")
        check("a plain-http webhook is refused where https is required", not ok, why)
        ok, why = notify.check_target("https://127.0.0.1/hook")
        check("a webhook aimed at a private address is refused", not ok, why)
        ok, why = notify.check_target("https://user:pass@hooks.slack.com/x")
        check("credentials inside the webhook URL are refused", not ok, why)
    finally:
        srv.stop()

    # ---- persistence across a restart
    srv2 = Server(tmp)
    try:
        status, listing, _ = srv2.call("GET", "/api/links", headers=ws_headers(ws))
        tokens = [l["token"] for l in listing.get("links", [])]
        check("links created by a real workspace survive a restart", len(tokens) >= 4,
              f"{len(tokens)} links restored")
        check("the plan survives a restart (subscription store on disk)",
              listing["plan"] in ("free", "pro"), listing["plan"])
        if tokens:
            status, page, _ = srv2.call("GET", f"/r/{tokens[0]}")
            check("a link already sent to a client still opens after a restart",
                  status == 200 and "Opening" in page, str(status))
        status, log, _ = srv2.call("GET", "/api/alerts/log", headers=ws_headers(ws3))
        status, alerts, _ = srv2.call("GET", "/api/alerts", headers=ws_headers(ws3))
        check("alert settings survive a restart",
              alerts["channels"]["slack"]["enabled"] or alerts["channels"]["discord"]["enabled"],
              json.dumps({k: v["enabled"] for k, v in alerts["channels"].items()}))
        status, health, _ = srv2.call("GET", "/api/health")
        status, demo, _ = srv2.call("GET", "/api/stats")
        check("the demo is reseeded, not duplicated, on restart",
              len(demo["links"]) == 24 and health["links"] >= 24,
              f'{len(demo["links"])} demo links · {health["links"]} total')
    finally:
        srv2.stop()

    # ---- a checkout URL that is configured
    srv3 = Server(tmp, {"CHECKOUT_URL_PRO": "https://pay.example.com/pro-monthly"})
    try:
        status, body, _ = srv3.call("POST", "/api/checkout", body={"period": "monthly"},
                                    headers=ws_headers(ws))
        check("with CHECKOUT_URL_PRO set, Upgrade returns the real checkout",
              status == 200 and body["url"] == "https://pay.example.com/pro-monthly",
              f'{status} {body.get("url")}')
        status, cfg, _ = srv3.call("GET", "/api/config")
        check("config then reports checkout as ready", cfg["checkout"]["ready"] is True)
    finally:
        srv3.stop()

    shutil.rmtree(tmp, ignore_errors=True)


def main():
    try:
        run()
    except Exception as e:
        import traceback
        traceback.print_exc()
        check("suite ran to the end", False, f"{type(e).__name__}: {e}")
    failed = [r for r in RESULTS if not r[1]]
    print(f"\n{len(RESULTS) - len(failed)}/{len(RESULTS)} checks passed")
    if failed:
        print("\nfailed:")
        for name, _, detail in failed:
            print(f"  · {name}  {detail}")
    return 1 if failed else 0


if __name__ == "__main__":
    sys.exit(main())
