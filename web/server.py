#!/usr/bin/env python3
"""
DocPulse — demo backend and static server (Python standard library only).

    python3 web/server.py              # http://127.0.0.1:8787
    python3 web/server.py --port 9000 --fresh

What it really does
-------------------
*   `POST /api/links`            create a tracked proposal link (token + real /r/ URL)
*   `GET  /r/<token>`            the link a client clicks: logs the open, then hands
                                 off to the document
*   `POST /api/views/<view_id>`  the document reports its own timezone and reading
                                 time, so region and duration are measured, not faked
*   `GET  /api/links`            every proposal with its open count and last view
*   `GET  /api/stats`            the dashboard's numbers, 14-day series, regions
*   `GET  /api/events`           the alert feed
*   `GET  /api/stream`           server-sent events — instant open alerts
*   `POST /api/simulate`         demo button: make a client open something right now

State lives in memory and is seeded with a studio's worth of proposals on start,
so the dashboard has something to show. `--fresh` reseeds. Nothing is written to
disk, nothing leaves the machine.

The redirect and the document stand-in live on this same origin, which is how the
demo can measure a reading session end to end. In production the client's raw
document stays on Google/Notion and only the two beacons move; the tracked link
is `<public base>/r/<token>`, printed from the origin this server is reached on.
"""

import argparse
import datetime as dt
import json
import mimetypes
import os
import queue
import random
import re
import threading
import time
import urllib.parse
from collections import deque
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer

WEB = os.path.dirname(os.path.abspath(__file__))
PORT = 8787
# Host/port for hosted deploys (Render, Railway, Fly…): they set $PORT and need
# the socket on 0.0.0.0. Locally both default to 127.0.0.1:8787, so the demo
# commands and tools/verify.py behave exactly as before.
HOST = os.environ.get("DOCPULSE_HOST", "127.0.0.1")
# Public origin printed inside tracked links (`<base>/r/<token>`). A hosted
# deploy sets DOCPULSE_PUBLIC_BASE; otherwise the base is taken from the
# request's Host header, so the local demo prints local links and the live
# service prints its own domain.
PUBLIC_BASE = (os.environ.get("DOCPULSE_PUBLIC_BASE") or "").rstrip("/")
START = time.time()

# --------------------------------------------------------------------------- #
#  time helpers
# --------------------------------------------------------------------------- #


def iso(ts):
    return dt.datetime.fromtimestamp(ts, dt.timezone.utc).strftime("%Y-%m-%dT%H:%M:%SZ")


def now():
    return time.time()


# --------------------------------------------------------------------------- #
#  geography — a timezone is the only location signal the browser gives us
# --------------------------------------------------------------------------- #

TZ_REGION = {
    "America/New_York": "New York, US",
    "America/Detroit": "Detroit, US",
    "America/Chicago": "Chicago, US",
    "America/Denver": "Denver, US",
    "America/Phoenix": "Phoenix, US",
    "America/Los_Angeles": "San Francisco, US",
    "America/Anchorage": "Anchorage, US",
    "America/Toronto": "Toronto, CA",
    "America/Vancouver": "Vancouver, CA",
    "America/Mexico_City": "Mexico City, MX",
    "America/Sao_Paulo": "São Paulo, BR",
    "America/Bogota": "Bogotá, CO",
    "Europe/London": "London, UK",
    "Europe/Dublin": "Dublin, IE",
    "Europe/Lisbon": "Lisbon, PT",
    "Europe/Madrid": "Madrid, ES",
    "Europe/Paris": "Paris, FR",
    "Europe/Berlin": "Berlin, DE",
    "Europe/Amsterdam": "Amsterdam, NL",
    "Europe/Brussels": "Brussels, BE",
    "Europe/Zurich": "Zurich, CH",
    "Europe/Stockholm": "Stockholm, SE",
    "Europe/Oslo": "Oslo, NO",
    "Europe/Copenhagen": "Copenhagen, DK",
    "Europe/Helsinki": "Helsinki, FI",
    "Europe/Warsaw": "Warsaw, PL",
    "Europe/Prague": "Prague, CZ",
    "Europe/Istanbul": "Istanbul, TR",
    "Africa/Lagos": "Lagos, NG",
    "Africa/Johannesburg": "Cape Town, ZA",
    "Africa/Nairobi": "Nairobi, KE",
    "Asia/Dubai": "Dubai, AE",
    "Asia/Karachi": "Karachi, PK",
    "Asia/Kolkata": "Bengaluru, IN",
    "Asia/Singapore": "Singapore, SG",
    "Asia/Hong_Kong": "Hong Kong, HK",
    "Asia/Shanghai": "Shanghai, CN",
    "Asia/Tokyo": "Tokyo, JP",
    "Asia/Seoul": "Seoul, KR",
    "Asia/Jakarta": "Jakarta, ID",
    "Asia/Manila": "Manila, PH",
    "Australia/Sydney": "Sydney, AU",
    "Australia/Melbourne": "Melbourne, AU",
    "Australia/Perth": "Perth, AU",
    "Pacific/Auckland": "Auckland, NZ",
}

COUNTRY_FLAG = {
    "US": "🇺🇸", "CA": "🇨🇦", "MX": "🇲🇽", "BR": "🇧🇷", "CO": "🇨🇴", "UK": "🇬🇧",
    "IE": "🇮🇪", "PT": "🇵🇹", "ES": "🇪🇸", "FR": "🇫🇷", "DE": "🇩🇪", "NL": "🇳🇱",
    "BE": "🇧🇪", "CH": "🇨🇭", "SE": "🇸🇪", "NO": "🇳🇴", "DK": "🇩🇰", "FI": "🇫🇮",
    "PL": "🇵🇱", "CZ": "🇨🇿", "TR": "🇹🇷", "NG": "🇳🇬", "ZA": "🇿🇦", "KE": "🇰🇪",
    "AE": "🇦🇪", "PK": "🇵🇰", "IN": "🇮🇳", "SG": "🇸🇬", "HK": "🇭🇰", "CN": "🇨🇳",
    "JP": "🇯🇵", "KR": "🇰🇷", "ID": "🇮🇩", "PH": "🇵🇭", "AU": "🇦🇺", "NZ": "🇳🇿",
}


def region_for(tz):
    if not tz:
        return None, None
    label = TZ_REGION.get(tz)
    if not label:
        tail = tz.split("/")[-1].replace("_", " ")
        return tail, None
    code = label.rsplit(", ", 1)[-1]
    return label, code


def device_for(ua):
    ua = ua or ""
    if re.search(r"iPad|Tablet|PlayBook|Silk", ua, re.I):
        return "Tablet", "iPadOS" if "iPad" in ua else "Android"
    if re.search(r"iPhone|iPod", ua):
        return "Mobile", "iOS"
    if re.search(r"Android", ua, re.I):
        return "Mobile", "Android"
    if re.search(r"Mobile", ua):
        return "Mobile", "Mobile"
    return "Desktop", "Desktop"


def os_for(ua):
    ua = ua or ""
    if "iPhone" in ua or "iPad" in ua or "iPod" in ua:
        return "iOS"
    if "Android" in ua:
        return "Android"
    if "Windows" in ua:
        return "Windows"
    if "Mac OS X" in ua or "Macintosh" in ua:
        return "macOS"
    if "CrOS" in ua:
        return "ChromeOS"
    if "Linux" in ua:
        return "Linux"
    return "Unknown"


def browser_for(ua):
    ua = ua or ""
    if "Edg/" in ua:
        return "Edge"
    if "OPR/" in ua or "Opera" in ua:
        return "Opera"
    if "SamsungBrowser" in ua:
        return "Samsung Internet"
    if "Firefox/" in ua:
        return "Firefox"
    if "Chrome/" in ua or "Chromium/" in ua:
        return "Chrome"
    if "Safari/" in ua:
        return "Safari"
    return "Unknown"


# --------------------------------------------------------------------------- #
#  store
# --------------------------------------------------------------------------- #

DOC_KINDS = {
    "gdoc": ("Google Docs", "gdoc"),
    "gslide": ("Google Slides", "gslide"),
    "gsheet": ("Google Sheets", "gsheet"),
    "notion": ("Notion", "notion"),
    "pdf": ("PDF", "pdf"),
    "drive": ("Google Drive", "drive"),
    "link": ("Web link", "link"),
}


def kind_for(url):
    u = (url or "").lower()
    if "docs.google.com/document" in u:
        return "gdoc"
    if "docs.google.com/presentation" in u:
        return "gslide"
    if "docs.google.com/spreadsheets" in u:
        return "gsheet"
    if "notion.so" in u or "notion.site" in u:
        return "notion"
    if "drive.google.com" in u:
        return "drive"
    if u.endswith(".pdf") or ".pdf?" in u:
        return "pdf"
    return "link"


def slug(text, fallback="proposal"):
    s = re.sub(r"[^a-z0-9]+", "-", (text or "").lower()).strip("-")
    s = re.sub(r"-{2,}", "-", s)
    return (s[:32].strip("-") or fallback)


class Store:
    def __init__(self):
        self.lock = threading.RLock()
        self.links = []
        self.views = []
        self.events = deque(maxlen=400)
        self.subs = []
        self.plan = "pro"
        self.workspace = "Northbeam Studio"

    # -- events -------------------------------------------------------------
    def push(self, event):
        with self.lock:
            self.events.append(event)
            for q in list(self.subs):
                try:
                    q.put_nowait(event)
                except queue.Full:
                    pass
        return event

    def subscribe(self):
        q = queue.Queue(maxsize=64)
        with self.lock:
            self.subs.append(q)
        return q

    def unsubscribe(self, q):
        with self.lock:
            if q in self.subs:
                self.subs.remove(q)

    # -- records ------------------------------------------------------------
    def add_link(self, doc_url, doc_title, client, kind=None, created=None, notify=None):
        with self.lock:
            token = self._token(client)
            link = {
                "token": token,
                "client": (client or "Untitled client").strip()[:80],
                "docTitle": (doc_title or "Untitled document").strip()[:140],
                "docUrl": doc_url,
                "docKind": kind or kind_for(doc_url),
                "createdAt": iso(created or now()),
                "revoked": False,
                "notify": notify or {"email": True, "slack": True},
            }
            self.links.append(link)
            return link

    def _token(self, client):
        base = slug(client, "proposal")
        while True:
            t = f"{base}-{''.join(random.choice('23456789abcdef') for _ in range(4))}"
            if not any(l["token"] == t for l in self.links):
                return t

    def find(self, token):
        for l in self.links:
            if l["token"] == token:
                return l
        return None

    def add_view(self, token, ts=None, device=None, browser=None, os_name=None,
                 region=None, country=None, tz=None, duration_ms=0, referrer=None,
                 ua=None, live=False):
        ts = ts or now()
        if device is None:
            device, _ = device_for(ua)
            browser = browser or browser_for(ua)
            os_name = os_name or os_for(ua)
        v = {
            "id": "v_" + "".join(random.choice("0123456789abcdef") for _ in range(8)),
            "token": token,
            "ts": ts,
            "device": device or "Desktop",
            "browser": browser or "Chrome",
            "os": os_name or "Unknown",
            "region": region,
            "country": country,
            "tz": tz,
            "durationMs": int(duration_ms or 0),
            "referrer": referrer,
            "live": live,
        }
        with self.lock:
            self.views.append(v)
        return v

    def views_for(self, token):
        with self.lock:
            return [v for v in self.views if v["token"] == token]


STORE = Store()


def event_for(link, view, kind):
    """kind: 'first_open' | 'open' | 'reading'"""
    return {
        "id": view["id"] + ":" + kind,
        "type": kind,
        "ts": iso(view["ts"]),
        "token": link["token"],
        "client": link["client"],
        "docTitle": link["docTitle"],
        "region": view["region"],
        "country": view["country"],
        "device": view["device"],
        "durationMs": view["durationMs"],
    }


# --------------------------------------------------------------------------- #
#  aggregate numbers
# --------------------------------------------------------------------------- #


def link_payload(link, deep=False, base=None):
    views = sorted(STORE.views_for(link["token"]), key=lambda v: v["ts"])
    last = views[-1] if views else None
    first = views[0] if views else None
    total_dur = sum(v["durationMs"] for v in views)
    created = dt.datetime.strptime(link["createdAt"], "%Y-%m-%dT%H:%M:%SZ").replace(
        tzinfo=dt.timezone.utc).timestamp()
    reading = bool(last and now() - last["ts"] < 180 and last.get("live"))
    out = {
        "token": link["token"],
        "client": link["client"],
        "docTitle": link["docTitle"],
        "docUrl": link["docUrl"],
        "docKind": link["docKind"],
        "kindLabel": DOC_KINDS.get(link["docKind"], ("Web link", "link"))[0],
        "createdAt": link["createdAt"],
        "revoked": link["revoked"],
        "opens": len(views),
        "shortUrl": (base or PUBLIC_BASE or "http://127.0.0.1:8787").rstrip("/") + "/r/" + link["token"],
        "url": f"/r/{link['token']}",
        "firstOpen": iso(first["ts"]) if first else None,
        "lastOpen": iso(last["ts"]) if last else None,
        "firstOpenDelaySec": int(first["ts"] - created) if first else None,
        "avgDurationMs": int(total_dur / len(views)) if views else 0,
        "totalDurationMs": total_dur,
        "lastDevice": last["device"] if last else None,
        "lastRegion": last["region"] if last else None,
        "lastCountry": last["country"] if last else None,
        "lastBrowser": last["browser"] if last else None,
        "status": "reading" if reading else ("opened" if views else "unopened"),
        "notify": link.get("notify", {}),
    }
    if deep:
        out["views"] = [{
            "id": v["id"],
            "at": iso(v["ts"]),
            "device": v["device"],
            "browser": v["browser"],
            "os": v["os"],
            "region": v["region"],
            "country": v["country"],
            "durationMs": v["durationMs"],
            "live": v.get("live", False),
        } for v in reversed(views[-20:])]
    return out


def stats_payload():
    with STORE.lock:
        links = list(STORE.links)
        views = list(STORE.views)
    payloads = [link_payload(l) for l in links]
    tracked = len(payloads)
    opened = [p for p in payloads if p["opens"]]
    total_opens = len(views)
    week_ago = now() - 7 * 86400
    prev_week = [v for v in views if v["ts"] >= week_ago]
    first_delays = sorted(p["firstOpenDelaySec"] for p in opened if p["firstOpenDelaySec"] is not None)
    durations = [v["durationMs"] for v in views if v["durationMs"]]
    reading = [p for p in payloads if p["status"] == "reading"]
    hot = [p for p in payloads if p["lastOpen"] and
           now() - dt.datetime.strptime(p["lastOpen"], "%Y-%m-%dT%H:%M:%SZ").replace(
               tzinfo=dt.timezone.utc).timestamp() < 3600]

    # 30-day series, oldest first; the dashboard slices the range it shows
    today = dt.datetime.now(dt.timezone.utc).replace(hour=0, minute=0, second=0, microsecond=0)
    series = []
    for i in range(29, -1, -1):
        day = today - dt.timedelta(days=i)
        end = day + dt.timedelta(days=1)
        n = sum(1 for v in views if day.timestamp() <= v["ts"] < end.timestamp())
        series.append({"date": day.strftime("%Y-%m-%d"), "opens": n})

    regions = {}
    for v in views:
        key = v["region"] or "Unknown"
        if key not in regions:
            regions[key] = {"label": key, "country": v["country"], "opens": 0}
        regions[key]["opens"] += 1
    region_list = sorted(regions.values(), key=lambda r: -r["opens"])[:6]

    devices = {}
    for v in views:
        devices[v["device"]] = devices.get(v["device"], 0) + 1

    return {
        "workspace": STORE.workspace,
        "plan": STORE.plan,
        "kpis": {
            "tracked": tracked,
            "opens": total_opens,
            "opensThisWeek": len(prev_week),
            "openRate": round(len(opened) / tracked, 3) if tracked else 0,
            "openedCount": len(opened),
            "uniqueClients": len({p["client"] for p in opened}),
            "medianFirstOpenSec": first_delays[len(first_delays) // 2] if first_delays else 0,
            "avgDurationMs": int(sum(durations) / len(durations)) if durations else 0,
            "reading": len(reading),
            "hot": len(hot),
        },
        "series": series,
        "links": payloads,
        "regions": region_list,
        "devices": devices,
        "generatedAt": iso(now()),
    }


# --------------------------------------------------------------------------- #
#  demo seed — one studio's book of business, deterministic
# --------------------------------------------------------------------------- #

SEED_LINKS = [
    # client, doc title, kind, opens, minutes since last open, who/where, device
    ("Acme Corp", "Q1 Brand Refresh — Proposal", "gdoc", 7, 2, "Austin, US", "Desktop"),
    ("Northwind Brands", "Website Redesign — SOW & Quote", "notion", 4, 51, "Chicago, US", "Desktop"),
    ("Lumen Health", "2027 Retainer — Scope & Pricing", "pdf", 0, None, None, None),
    ("Vertex Labs", "Product Launch — Creative Brief", "gdoc", 9, 96, "New York, US", "Mobile"),
    ("Blue Harbor Coffee", "Packaging Design — Estimate v3", "pdf", 3, 620, "Portland, US", "Desktop"),
    ("Orchard & Co", "Spring Campaign — Proposal", "notion", 6, 188, "London, UK", "Desktop"),
    ("Stackwise", "Design Sprint — Quote", "gdoc", 0, None, None, None),
    ("Pinegrove Dental", "Q1 Brand Kit — Quote", "pdf", 5, 29, "Denver, US", "Desktop"),
    ("Meridian Legal", "Rebrand — Proposal", "gdoc", 2, 1500, "Toronto, CA", "Desktop"),
    ("Bloom & Fern", "E-commerce Build — SOW", "notion", 8, 74, "Amsterdam, NL", "Mobile"),
    ("Copperline Studio", "Photography Retainer — Quote", "pdf", 0, None, None, None),
    ("Alder & Sons", "Stationery System — Estimate", "gdoc", 3, 260, "Dublin, IE", "Desktop"),
    ("Kite Robotics", "Event Identity — Proposal", "pdf", 4, 430, "Berlin, DE", "Desktop"),
    ("Solstice Media", "Content Engine — Retainer", "notion", 1, 2100, "Sydney, AU", "Tablet"),
    ("Harborview Hotels", "Web Redesign — Proposal", "gdoc", 6, 560, "Lisbon, PT", "Desktop"),
    ("Fernway Foods", "Label Redesign — Quote", "pdf", 0, None, None, None),
    ("Atlas Fitness", "Gym Rebrand — Proposal", "notion", 5, 88, "Seoul, KR", "Mobile"),
    ("Nimbus SaaS", "Website & Docs — SOW", "gdoc", 7, 41, "Singapore, SG", "Desktop"),
    ("Redwood Realty", "SEO Audit — Quote", "pdf", 2, 1260, "Vancouver, CA", "Desktop"),
    ("Tandem Cycles", "2027 Line Graphics — Estimate", "gdoc", 0, None, None, None),
    ("Quiet Frame Films", "Title Sequence — Proposal", "notion", 3, 800, "Stockholm, SE", "Desktop"),
    ("Peter & Park Architects", "Firm Identity — Proposal", "pdf", 4, 300, "Tokyo, JP", "Desktop"),
    ("Greenline Logistics", "Brand Guidelines — Quote", "gdoc", 2, 1700, "São Paulo, BR", "Desktop"),
    ("Moss & Stone", "Product Launch — Proposal", "pdf", 0, None, None, None),
]

DEVICES_BY_REGION = {
    "Mobile": ["iOS", "Android"],
    "Desktop": ["Windows", "macOS", "Windows", "macOS", "Linux"],
    "Tablet": ["iOS", "Android"],
}


def seed():
    rnd = random.Random(20261215)
    random.seed(20261215)  # token suffixes are deterministic, so links are stable
    t = now()
    with STORE.lock:
        STORE.links.clear()
        STORE.views.clear()
        STORE.events.clear()

    for idx, (client, title, kind, opens, last_min, region, device) in enumerate(SEED_LINKS):
        created = t - (14 - idx * 0.42) * 86400 - rnd.randint(0, 7000)
        url = {
            "gdoc": "https://docs.google.com/document/d/1" + slug(client) + "/edit",
            "notion": "https://www.notion.so/namu/" + slug(title),
            "pdf": "https://drive.google.com/file/d/1" + slug(client)[:10] + "/view",
        }[kind]
        link = STORE.add_link(url, title, client, kind=kind, created=created,
                              notify={"email": True, "slack": idx % 3 != 2})
        if not opens:
            continue
        country = region.rsplit(", ", 1)[-1]
        tz = next((k for k, v in TZ_REGION.items() if v == region), None)
        last_ts = t - last_min * 60
        # spread the opens between creation and the last open, newest last
        span = max(last_ts - created - 600, 3600)
        stamps = sorted(last_ts - rnd.random() * span for _ in range(opens - 1)) + [last_ts]
        for i, ts in enumerate(stamps):
            dev = device if i == len(stamps) - 1 else rnd.choice(
                [device, "Desktop", "Mobile", device])
            os_name = rnd.choice(DEVICES_BY_REGION.get(dev, ["macOS"]))
            duration = int(rnd.gauss(170_000, 70_000))
            duration = max(28_000, min(duration, 520_000))
            live = i == len(stamps) - 1 and last_min < 5
            if live:
                duration = int(max(20, last_min * 60) * 1000)
            v = STORE.add_view(link["token"], ts=ts, device=dev,
                               browser="Chrome" if dev != "Mobile" else "Safari",
                               os_name=os_name, region=region, country=country, tz=tz,
                               duration_ms=duration, live=live)
            kind_ev = "first_open" if i == 0 else "open"
            STORE.events.append(event_for(link, v, kind_ev))

    # the most recent of everything becomes an unread alert
    STORE.events = deque(sorted(STORE.events, key=lambda e: e["ts"]), maxlen=400)


# --------------------------------------------------------------------------- #
#  pages served by the redirect
# --------------------------------------------------------------------------- #

REDIRECT_HTML = """<!DOCTYPE html>
<html lang="en"><head><meta charset="utf-8">
<meta name="viewport" content="width=device-width,initial-scale=1">
<title>Opening {title} — DocPulse</title>
<meta http-equiv="refresh" content="0;url={target}">
<style>
 *{{box-sizing:border-box}}
 html,body{{height:100%;margin:0}}
 body{{display:grid;place-items:center;background:#0B0D13;color:#fff;
   font:15px/1.5 -apple-system,BlinkMacSystemFont,"Segoe UI Inter",Inter,system-ui,sans-serif;
   -webkit-font-smoothing:antialiased}}
 .wrap{{text-align:center;transform:translateY(-6px)}}
 .mark{{width:56px;height:56px;border-radius:16px;background:linear-gradient(145deg,#4B4BF7,#7C5CFA);
   display:grid;place-items:center;margin:0 auto 22px;box-shadow:0 18px 44px -14px rgba(90,80,250,.75);
   animation:breathe 1.8s ease-in-out infinite}}
 .mark svg{{width:30px;height:30px}}
 .t{{font-size:15px;font-weight:600;letter-spacing:-.01em}}
 .s{{margin-top:7px;font-size:13px;color:#8B93A7}}
 .bar{{width:132px;height:3px;border-radius:3px;background:rgba(255,255,255,.12);margin:22px auto 0;overflow:hidden}}
 .bar i{{display:block;height:100%;width:40%;border-radius:3px;background:#8B7CFF;animation:run 1.1s ease-in-out infinite}}
 a{{color:#B9B2FF}}
 @keyframes breathe{{0%,100%{{transform:scale(1);opacity:.95}}50%{{transform:scale(1.06);opacity:1}}}}
 @keyframes run{{0%{{transform:translateX(-110%)}}100%{{transform:translateX(340%)}}}}
 .foot{{position:fixed;bottom:22px;left:0;right:0;text-align:center;font-size:11px;color:#5A6274;
   letter-spacing:.02em}}
</style></head>
<body><div class="wrap">
  <div class="mark"><svg viewBox="0 0 24 24" fill="none" stroke="#fff" stroke-width="2.1"
    stroke-linecap="round" stroke-linejoin="round"><path d="M3 13h3.2l2.1-6.4 3.4 11 2.4-7 1.6 2.4H21"/></svg></div>
  <div class="t">Opening “{title}”</div>
  <div class="s">One moment · {client}</div>
  <div class="bar"><i></i></div>
  <p class="s" style="margin-top:26px"><a href="{target}">Open the document</a></p>
</div>
<div class="foot">Sent with DocPulse</div>
<script>setTimeout(function(){{location.replace({js_target});}},900)</script>
</body></html>"""


# --------------------------------------------------------------------------- #
#  HTTP
# --------------------------------------------------------------------------- #


class Handler(BaseHTTPRequestHandler):
    server_version = "DocPulse/1.0"
    protocol_version = "HTTP/1.1"

    # -- plumbing -----------------------------------------------------------
    def log_message(self, fmt, *args):
        if not getattr(self.server, "quiet", False):
            print("  " + (fmt % args))

    def _json(self, obj, code=200):
        body = json.dumps(obj).encode()
        self.send_response(code)
        self.send_header("Content-Type", "application/json; charset=utf-8")
        self.send_header("Cache-Control", "no-store")
        self._cors()
        self.send_header("Content-Length", str(len(body)))
        self.end_headers()
        self.wfile.write(body)

    def public_base(self):
        """Origin this request arrived on, used to print `<base>/r/<token>`."""
        if PUBLIC_BASE:
            return PUBLIC_BASE
        host = self.headers.get("Host") or "127.0.0.1:8787"
        proto = (self.headers.get("X-Forwarded-Proto") or "").split(",")[0].strip() or "http"
        return f"{proto}://{host}"

    def _cors(self):
        self.send_header("Access-Control-Allow-Origin", "*")
        self.send_header("Access-Control-Allow-Headers", "Content-Type")
        self.send_header("Access-Control-Allow-Methods", "GET,POST,DELETE,OPTIONS")

    def _text(self, body, code=200, ctype="text/html; charset=utf-8", extra=None):
        if isinstance(body, str):
            body = body.encode()
        self.send_response(code)
        self.send_header("Content-Type", ctype)
        self.send_header("Cache-Control", "no-store")
        if extra:
            for k, v in extra.items():
                self.send_header(k, v)
        self.send_header("Content-Length", str(len(body)))
        self.end_headers()
        self.wfile.write(body)

    def _body(self):
        n = int(self.headers.get("Content-Length") or 0)
        if not n:
            return {}
        raw = self.rfile.read(n)
        try:
            return json.loads(raw.decode("utf-8") or "{}")
        except Exception:
            return {}

    # -- verbs --------------------------------------------------------------
    def do_OPTIONS(self):
        self.send_response(204)
        self._cors()
        self.send_header("Content-Length", "0")
        self.end_headers()

    def do_GET(self):
        parsed = urllib.parse.urlsplit(self.path)
        path = urllib.parse.unquote(parsed.path)
        query = urllib.parse.parse_qs(parsed.query)

        if path.startswith("/r/"):
            return self.tracked_open(path[3:], query)
        if path.startswith("/api/"):
            return self.api_get(path, query)
        return self.static(path)

    def do_POST(self):
        parsed = urllib.parse.urlsplit(self.path)
        path = urllib.parse.unquote(parsed.path)
        if path.startswith("/api/"):
            return self.api_post(path, parsed)
        self._json({"ok": False, "error": "not_found"}, 404)

    def do_DELETE(self):
        path = urllib.parse.urlsplit(self.path).path
        if path.startswith("/api/links/"):
            token = path.rsplit("/", 1)[-1]
            link = STORE.find(token)
            if not link:
                return self._json({"ok": False, "error": "not_found"}, 404)
            link["revoked"] = True
            return self._json({"ok": True, "token": token, "revoked": True})
        self._json({"ok": False, "error": "not_found"}, 404)

    # -- the tracked link ---------------------------------------------------
    def tracked_open(self, token, query):
        link = STORE.find(token)
        if not link or link["revoked"]:
            return self._text(
                "<!doctype html><meta charset=utf-8><title>Link inactive</title>"
                "<body style='font:15px/1.6 system-ui;margin:0;display:grid;place-items:center;"
                "height:100vh;background:#0B0D13;color:#fff;text-align:center'>"
                "<div><div style='font-size:19px;font-weight:650'>This link is no longer active</div>"
                "<p style='color:#8B93A7'>Ask the sender for a fresh link.</p></div></body>",
                404)

        ua = self.headers.get("User-Agent", "")
        view = STORE.add_view(token, ua=ua, referrer=self.headers.get("Referer"),
                              live=True)
        first = len(STORE.views_for(token)) == 1
        STORE.push(event_for(link, view, "first_open" if first else "open"))

        # `?local=1` (the popup's "see what your client sees" preview) and `demo:`
        # links land on the proposal document this server hosts, which is the only
        # page that can report its own timezone and reading time. Real links hand
        # off to Google or Notion, as they would in production.
        local = query.get("local") == ["1"] or link["docUrl"].startswith("demo:")
        if local:
            target = "/doc?token=%s&client=%s&title=%s" % (
                urllib.parse.quote(token),
                urllib.parse.quote(link["client"]), urllib.parse.quote(link["docTitle"]))
        else:
            target = link["docUrl"]
        target_with_v = target + ("&" if "?" in target else "?") + "v=" + view["id"]
        return self._text(REDIRECT_HTML.format(
            title=link["docTitle"].replace("<", "&lt;"),
            client=link["client"].replace("<", "&lt;"),
            target=target_with_v,
            js_target=json.dumps(target_with_v),
        ))

    # -- API reads ----------------------------------------------------------
    def api_get(self, path, query):
        if path == "/api/health":
            return self._json({"ok": True, "uptimeSec": int(now() - START),
                               "links": len(STORE.links), "views": len(STORE.views)})
        if path == "/api/links":
            with STORE.lock:
                links = list(STORE.links)
            deep = query.get("deep") == ["1"]
            return self._json({"ok": True, "plan": STORE.plan,
                               "links": [link_payload(l, deep=deep, base=self.public_base()) for l in links]})
        if path == "/api/stats":
            return self._json(stats_payload())
        if path == "/api/events":
            since = query.get("since", [""])[0]
            with STORE.lock:
                evs = list(STORE.events)
            if since:
                evs = [e for e in evs if e["ts"] > since]
            evs = sorted(evs, key=lambda e: e["ts"], reverse=True)[:40]
            return self._json({"ok": True, "events": evs})
        if path == "/api/stream":
            return self.stream()
        return self._json({"ok": False, "error": "not_found"}, 404)

    def stream(self):
        self.send_response(200)
        self.send_header("Content-Type", "text/event-stream")
        self.send_header("Cache-Control", "no-cache, no-transform")
        self.send_header("Connection", "keep-alive")
        self.send_header("X-Accel-Buffering", "no")
        self._cors()
        self.end_headers()
        q = STORE.subscribe()
        try:
            self.wfile.write(b": connected\n\n")
            self.wfile.flush()
            last = now()
            while True:
                try:
                    ev = q.get(timeout=1.0)
                    self.wfile.write(("data: " + json.dumps(ev) + "\n\n").encode())
                    self.wfile.flush()
                except queue.Empty:
                    if now() - last > 12:
                        self.wfile.write(b": ping\n\n")
                        self.wfile.flush()
                        last = now()
        except (BrokenPipeError, ConnectionResetError, OSError):
            pass
        finally:
            STORE.unsubscribe(q)

    # -- API writes ---------------------------------------------------------
    def api_post(self, path, parsed):
        body = self._body()

        if path == "/api/links":
            url = (body.get("docUrl") or "").strip()
            title = (body.get("docTitle") or "").strip()
            client = (body.get("client") or "").strip()
            if not url and not title:
                return self._json({"ok": False, "error": "need_document"}, 400)
            kind = body.get("docKind") or kind_for(url)
            if not url:
                url = "demo:" + slug(title)
            elif not re.match(r"^(https?://|demo:)", url):
                url = "https://" + url
            link = STORE.add_link(url, title or "Untitled document", client or "Untitled client",
                                  kind=kind, notify=body.get("notify"))
            payload = link_payload(link, base=self.public_base())
            STORE.push({
                "id": "e_" + link["token"], "type": "link_created", "ts": iso(now()),
                "token": link["token"], "client": link["client"], "docTitle": link["docTitle"],
                "region": None, "country": None, "device": None, "durationMs": 0,
            })
            return self._json({"ok": True, "link": payload}, 201)

        m = re.match(r"^/api/views/(v_[0-9a-f]+)$", path)
        if m:
            view = next((v for v in STORE.views if v["id"] == m.group(1)), None)
            if not view:
                return self._json({"ok": False, "error": "unknown_view"}, 404)
            tz = body.get("tz")
            if tz and not view["region"]:
                label, code = region_for(tz)
                view["region"] = label
                view["country"] = code
                view["tz"] = tz
            dur = int(body.get("durationMs") or 0)
            if dur > 0:
                view["durationMs"] = max(view["durationMs"], dur)
                link = STORE.find(view["token"])
                if link and dur > 20000 and body.get("milestone"):
                    STORE.push(event_for(link, view, "reading"))
            return self._json({"ok": True, "region": view["region"],
                               "durationMs": view["durationMs"]})

        if path == "/api/simulate":
            with STORE.lock:
                candidates = [l for l in STORE.links if not l["revoked"]]
            if not candidates:
                return self._json({"ok": False, "error": "no_links"}, 400)
            link = STORE.find(body.get("token")) or random.choice(candidates)
            pool = [r for r in TZ_REGION.values() if r != "Seoul, KR"]
            region = body.get("region") or random.choice(pool)
            tz = next((k for k, v in TZ_REGION.items() if v == region), None)
            dev = body.get("device") or random.choice(["Desktop", "Desktop", "Mobile"])
            view = STORE.add_view(link["token"], device=dev,
                                  browser="Chrome" if dev == "Desktop" else "Safari",
                                  os_name="macOS" if dev == "Desktop" else "iOS",
                                  region=region, country=region.rsplit(", ", 1)[-1],
                                  tz=tz, duration_ms=0, live=True)
            first = len(STORE.views_for(link["token"])) == 1
            ev = STORE.push(event_for(link, view, "first_open" if first else "open"))
            return self._json({"ok": True, "event": ev, "link": link_payload(link, base=self.public_base())})

        if path == "/api/reset":
            seed()
            return self._json({"ok": True, "links": len(STORE.links)})

        return self._json({"ok": False, "error": "not_found"}, 404)

    # -- static -------------------------------------------------------------
    def static(self, path):
        ext_root = os.path.normpath(os.path.join(WEB, "..", "extension"))
        if path.startswith("/extension/"):
            # the demo bench runs the real, unmodified popup from the extension folder
            full = os.path.normpath(os.path.join(ext_root, path[len("/extension/"):]))
            root = ext_root
        else:
            if path == "/demo":
                self.send_response(302)
                self.send_header("Location", "/demo/")
                self.send_header("Content-Length", "0")
                self.end_headers()
                return
            if path in ("/", "/index.html"):
                rel = "index.html"
            elif path in ("/app", "/app/"):
                rel = "app.html"
            elif path in ("/doc", "/doc/"):
                rel = "doc.html"
            elif path in ("/demo/", "/demo/bench.html"):
                rel = "demo/bench.html"
            elif path == "/favicon.ico":
                rel = "assets/favicon.png"
            else:
                rel = path.lstrip("/")
            full = os.path.normpath(os.path.join(WEB, rel))
            root = WEB
        if not full.startswith(root) or not os.path.isfile(full):
            return self._text("<!doctype html><meta charset=utf-8><title>Not found</title>"
                              "<body style='font:15px system-ui;padding:40px'>404 — "
                              + path.replace("<", "&lt;") + "</body>", 404)
        ctype = mimetypes.guess_type(full)[0] or "application/octet-stream"
        if ctype.startswith("text/") or ctype in ("application/javascript", "application/json"):
            ctype += "; charset=utf-8"
        with open(full, "rb") as f:
            data = f.read()
        self.send_response(200)
        self.send_header("Content-Type", ctype)
        self.send_header("Cache-Control", "no-store" if full.endswith(".html") else "max-age=60")
        self.send_header("Content-Length", str(len(data)))
        self.end_headers()
        self.wfile.write(data)


def main():
    global PORT
    ap = argparse.ArgumentParser(description="DocPulse demo server")
    ap.add_argument("--port", type=int, default=int(os.environ.get("PORT", 8787)))
    ap.add_argument("--fresh", action="store_true", help="reseed the demo data")
    ap.add_argument("--quiet", action="store_true")
    args = ap.parse_args()
    PORT = args.port

    seed()
    httpd = ThreadingHTTPServer((HOST, args.port), Handler)
    httpd.daemon_threads = True
    httpd.quiet = args.quiet
    print(f"DocPulse demo  ·  http://{HOST}:{args.port}  ·  {len(STORE.links)} proposals, "
          f"{len(STORE.views)} opens seeded")
    try:
        httpd.serve_forever()
    except KeyboardInterrupt:
        print("\nbye")


if __name__ == "__main__":
    main()
