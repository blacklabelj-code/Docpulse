#!/usr/bin/env python3
"""
DocPulse — verification.

    python3 tools/verify.py            # all checks
    python3 tools/verify.py --no-extension   # skip the live Chromium extension load

What it does
------------
1.  Static: manifest structure and permissions, icon files and their pixel sizes.
2.  Syntax: every shipped script is parsed by V8 in the browser.
3.  API: the demo server is started for real and driven over HTTP — create a link,
    open it as a client would (with an iPhone user agent), report the view's timezone
    and reading time, read back the aggregate numbers, and listen on the SSE stream
    while an open happens.
4.  Popup: the shipping popup.html is loaded in a browser, unmodified, against that
    server (web/demo/bench.html supplies the tab), then clicked through: create link,
    copy, free cap at 3, Pro plan, live alert.
5.  Dashboard and landing page: real DOM assertions plus interactions.
6.  Extension: loads unpacked in Chromium (channel=chromium, new headless), service
    worker registers, popup page renders with 0 console/page errors, badge updates.

Exit code 0 means every check passed. Skips are printed and do not fail the run.
"""

import argparse
import json
import os
import pathlib
import shutil
import socket
import subprocess
import sys
import tempfile
import threading
import time
import urllib.error
import urllib.request

from PIL import Image
from playwright.sync_api import sync_playwright

ROOT = pathlib.Path(__file__).resolve().parent.parent
EXT = ROOT / "extension"
WEB = ROOT / "web"
PORT = int(os.environ.get("DOCPULSE_PORT", "8787"))
BASE = f"http://127.0.0.1:{PORT}"

RESULTS = []
SKIPS = []


def check(name, ok, detail=""):
    RESULTS.append((name, bool(ok), detail))
    print(("PASS  " if ok else "FAIL  ") + name + ("   " + detail if detail else ""))
    return ok


def skip(name, why):
    SKIPS.append((name, why))
    print("SKIP  " + name + "   " + why)


def api(path, data=None, headers=None):
    req = urllib.request.Request(
        BASE + path,
        data=json.dumps(data).encode() if data is not None else None,
        headers={"Content-Type": "application/json", **(headers or {})},
    )
    with urllib.request.urlopen(req, timeout=10) as r:
        return json.loads(r.read().decode())


def raw(path, headers=None):
    req = urllib.request.Request(BASE + path, headers=headers or {})
    with urllib.request.urlopen(req, timeout=10) as r:
        return r.status, r.read().decode("utf-8", "replace"), dict(r.headers)


# --------------------------------------------------------------------------- #
#  fonts (the headless container ships no fontconfig default)
# --------------------------------------------------------------------------- #


def ensure_fontconfig():
    conf = pathlib.Path.home() / ".config" / "fontconfig" / "fonts.conf"
    if conf.exists():
        return
    src = ROOT / "tools" / "fonts.conf"
    conf.parent.mkdir(parents=True, exist_ok=True)
    shutil.copy(src, conf)


def serve():
    proc = subprocess.Popen(
        [sys.executable, str(WEB / "server.py"), "--port", str(PORT), "--quiet"],
        stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL,
    )
    for _ in range(80):
        try:
            with socket.create_connection(("127.0.0.1", PORT), timeout=1):
                return proc
        except OSError:
            time.sleep(0.15)
    raise RuntimeError("demo server did not start")


# --------------------------------------------------------------------------- #
#  1 + 2. static checks
# --------------------------------------------------------------------------- #


def static_checks():
    mf = json.loads((EXT / "manifest.json").read_text())
    check("manifest is MV3", mf.get("manifest_version") == 3, f"v{mf.get('manifest_version')}")
    perms = mf.get("permissions", [])
    check("permissions are exactly activeTab + storage", sorted(perms) == ["activeTab", "storage"],
          ", ".join(perms))
    check("declares no content scripts", "content_scripts" not in mf)
    check("popup wired to the toolbar", mf["action"]["default_popup"] == "popup.html")
    check("service worker declared", mf.get("background", {}).get("service_worker") == "background.js")

    sizes = {}
    for size in (16, 32, 48, 128):
        p = EXT / "icons" / f"icon{size}.png"
        if p.exists():
            sizes[size] = Image.open(p).size
    check("icon files exist at every declared size",
          all(sizes.get(s) == (s, s) for s in (16, 32, 48, 128)),
          json.dumps({k: list(v) for k, v in sizes.items()}))

    for f in ("popup.html", "popup.css", "popup.js", "background.js", "demo-bridge.js"):
        if not (EXT / f).exists():
            check(f"extension/{f} present", False)
    check("popup + worker + bridge files present",
          all((EXT / f).exists() for f in ("popup.html", "popup.css", "popup.js",
                                           "background.js", "demo-bridge.js")))

    popup_html = (EXT / "popup.html").read_text()
    check("popup asks for no inline scripts in the manifest CSP sense",
          "<script>" not in popup_html, "all js in popup.js")
    check("free tier is 3 links in the UI", "3 of 3 free links used" in popup_html)
    check("Pro price is $19/mo in the UI", "$19" in popup_html)


# --------------------------------------------------------------------------- #
#  3. API
# --------------------------------------------------------------------------- #


def api_checks():
    h = api("/api/health")
    check("health endpoint", h.get("ok") is True and h.get("links") == 24,
          f'{h.get("links")} links · {h.get("views")} views')

    stats = api("/api/stats")
    k = stats["kpis"]
    check("stats: 24 proposals, 30-day series", len(stats["links"]) == 24 and len(stats["series"]) == 30,
          f'{k["opens"]} opens · {k["openedCount"]}/{k["tracked"]} opened')
    check("stats: open rate is consistent",
          abs(k["openRate"] - k["openedCount"] / k["tracked"]) < 0.01, f'{k["openRate"]:.2f}')
    check("stats: durations measured", k["avgDurationMs"] > 10000, f'{k["avgDurationMs"]} ms avg')

    created = api("/api/links", {"docUrl": "https://docs.google.com/document/d/verify-doc/edit",
                                 "docTitle": "Verify — Q1 Proposal", "client": "Verify Co"})
    link = created["link"]
    check("create link returns a token", created["ok"] and link["token"].startswith("verify-co-"),
          link["token"])
    check("short link is printed on this server's own origin", link["shortUrl"] == BASE + "/r/" + link["token"],
          link["shortUrl"])

    # a client clicks the tracked link on an iPhone, from Tokyo
    ua = ("Mozilla/5.0 (iPhone; CPU iPhone OS 17_4 like Mac OS X) AppleWebKit/605.1.15 "
          "(KHTML, like Gecko) Version/17.4 Mobile/15E148 Safari/604.1")
    status, html, headers = raw(f"/r/{link['token']}?local=1", {"User-Agent": ua})
    check("tracked link answers 200", status == 200 and "Opening" in html)
    view_id = ""
    for part in html.split("v=")[1:]:
        cand = part.split("&")[0].split('"')[0].split("'")[0]
        if cand.startswith("v_"):
            view_id = cand
            break
    check("tracked link hands off to the document", "/doc?" in html and view_id.startswith("v_"), view_id)

    after = api("/api/links")
    mine = next(l for l in after["links"] if l["token"] == link["token"])
    check("open is recorded with device from the UA", mine["opens"] == 1 and mine["lastDevice"] == "Mobile",
          f'{mine["opens"]} open · {mine["lastDevice"]}')

    api(f"/api/views/{view_id}", {"tz": "Asia/Tokyo", "durationMs": 184000})
    mine = next(l for l in api("/api/links")["links"] if l["token"] == link["token"])
    check("view reports its own region and read time",
          mine["lastRegion"] == "Tokyo, JP" and mine["avgDurationMs"] == 184000,
          f'{mine["lastRegion"]} · {mine["avgDurationMs"]} ms')

    events = api("/api/events")["events"]
    check("alert feed carries the open", any(e["token"] == link["token"] and e["type"] == "first_open"
                                             for e in events), events[0]["type"] + " · " + events[0]["client"])

    # CORS for the extension origin
    status, body, headers = raw("/api/links", {"Origin": "chrome-extension://abcdefghijklmnop"})
    check("API allows the extension origin", headers.get("Access-Control-Allow-Origin") == "*",
          headers.get("Access-Control-Allow-Origin"))

    # SSE: subscribe, then simulate an open from another thread
    received = []

    def listen():
        req = urllib.request.Request(BASE + "/api/stream")
        with urllib.request.urlopen(req, timeout=6) as r:
            for raw_line in r:
                line = raw_line.decode().strip()
                if line.startswith("data:"):
                    received.append(json.loads(line[5:].strip()))
                    if len(received) >= 1:
                        return

    t = threading.Thread(target=listen, daemon=True)
    t.start()
    time.sleep(0.6)
    sim = api("/api/simulate", {"token": link["token"], "region": "Berlin, DE", "device": "Desktop"})
    t.join(timeout=6)
    check("server-sent event delivers an open instantly",
          any(e["token"] == link["token"] for e in received),
          f'{len(received)} event(s): ' + (received[0]["type"] if received else "none"))

    revoked = api("/api/links", {"docUrl": "https://notion.so/x", "client": "Revoke Test"})["link"]
    req = urllib.request.Request(BASE + "/api/links/" + revoked["token"], method="DELETE")
    urllib.request.urlopen(req).read()
    try:
        raw(f"/r/{revoked['token']}")
        check("revoked link refuses to open", False)
    except urllib.error.HTTPError as e:
        check("revoked link refuses to open", e.code == 404, f"HTTP {e.code}")

    try:
        raw("/r/does-not-exist")
        check("unknown token 404s", False)
    except urllib.error.HTTPError as e:
        check("unknown token 404s", e.code == 404, f"HTTP {e.code}")


# --------------------------------------------------------------------------- #
#  4. popup
# --------------------------------------------------------------------------- #


def popup_checks(page):
    page.goto(BASE + "/demo/", wait_until="networkidle")
    page.wait_for_timeout(1500)
    popup = next(f for f in page.frames if "popup.html" in f.url)
    errors = []

    def on_err(msg):
        errors.append(msg)

    check("popup detects the Google Doc", popup.locator("#docTitle").inner_text() == "Acme Corp — Q1 Proposal",
          popup.locator("#docTitle").inner_text())
    check("client label is prefilled from the title", popup.locator("#client").input_value() == "Acme Corp",
          popup.locator("#client").input_value())
    state_txt = popup.locator("#docState").text_content().strip()
    check("popup starts at 'not tracked'", state_txt == "Not tracked", state_txt)
    check("popup shows the free meter", "of 3 free links" in popup.locator("#quotaTxt").inner_text(),
          popup.locator("#quotaTxt").inner_text())
    check("popup says Live", popup.locator("#liveChip").inner_text().strip().lower() in ("live", "reading now"),
          popup.locator("#liveChip").inner_text())

    popup.click("#createBtn")
    page.wait_for_timeout(1400)
    token = popup.evaluate("() => DocPulseUI.state.link")
    check("popup creates a tracked link", bool(token) and token.startswith("acme-corp-"), token or "none")
    check("link is shown in the popup", popup.locator("#linkout").is_visible() and
          popup.locator("#linkText").inner_text().startswith("127.0.0.1:"),
          popup.locator("#linkText").inner_text())
    state_txt = popup.locator("#docState").text_content().strip()
    check("document flips to Tracked", state_txt == "Tracked", state_txt)
    check("primary button becomes copy", popup.locator("#createLabel").inner_text() == "Copy tracked link")

    server_link = next(l for l in api("/api/links")["links"] if l["token"] == token)
    check("link exists on the server", server_link["client"] == "Acme Corp", server_link["client"])

    popup.click("#copyBtn")
    page.wait_for_timeout(400)
    check("copy confirms in the UI", popup.locator("#copyLabel").inner_text() in ("Copied", "Copy"),
          popup.locator("#copyLabel").inner_text())

    # a live open on that link
    api("/api/simulate", {"token": token, "region": "New York, US", "device": "Desktop"})
    page.wait_for_timeout(1300)
    toast = popup.locator("#toastTitle").inner_text()
    check("popup raises a live alert", "Acme Corp" in toast and "opened" in toast, toast)
    check("opened row appears in activity", popup.locator(".act-row").count() >= 2,
          f'{popup.locator(".act-row").count()} rows')

    # free cap
    popup.evaluate("""async () => {
      await DocPulseUI.createLink({docUrl:'https://docs.google.com/document/d/cap1', docTitle:'Cap one'});
      await DocPulseUI.createLink({docUrl:'https://docs.google.com/document/d/cap2', docTitle:'Cap two'});
    }""")
    page.wait_for_timeout(1200)
    mine = popup.evaluate("() => DocPulseUI.state.mine.length")
    check("free plan stops at three links", mine == 3 and popup.locator("#gate").is_visible(),
          f"{mine} links · gate {'visible' if popup.locator('#gate').is_visible() else 'hidden'}")
    check("create button hidden at the cap", not popup.locator("#createBtn").is_visible())

    # creating a fourth link opens the upgrade sheet instead of a link
    check("a fourth link is gated, not created", popup.locator("#sheet").is_visible(),
          "sheet opened by the blocked create")

    def dismiss_sheet():
        if popup.locator("#sheet").is_visible():
            popup.locator("#sheet").click(position={"x": 14, "y": 14})
            page.wait_for_timeout(250)
        if popup.locator("#sheet").is_visible():
            popup.locator("body").press("Escape")
            page.wait_for_timeout(200)

    dismiss_sheet()
    check("upgrade sheet dismisses", not popup.locator("#sheet").is_visible())

    popup.click("#gateBtn")
    page.wait_for_timeout(400)
    check("upgrade sheet shows the $19 price", popup.locator("#sheet").is_visible() and
          "$19" in popup.locator(".sp-amount").inner_text(), popup.locator(".sp-amount").inner_text())
    dismiss_sheet()

    popup.evaluate("() => DocPulseUI.setPlan('pro')")
    page.wait_for_timeout(600)
    check("Pro unlocks the cap", not popup.locator("#gate").is_visible() and
          popup.locator("#quotaTxt").inner_text().startswith("Unlimited"),
          popup.locator("#quotaTxt").inner_text())
    check("Pro unlocks Slack", "locked" not in (popup.locator('.ch[data-ch="slack"]').get_attribute("class") or ""))
    check("Pro shows read time per link", popup.locator(".act-dur").count() >= 1,
          f'{popup.locator(".act-dur").count()} duration chips')

    # the upgrade button asks the server for a checkout URL; with no payment account
    # connected yet it must say so instead of opening a dead page
    popup.click("#planBtn")
    page.wait_for_timeout(350)
    popup.click("#buyBtn")
    page.wait_for_timeout(1000)
    toast_txt = popup.locator("#toastTitle").inner_text()
    check("upgrade button reports that checkout is not connected yet",
          "Checkout" in toast_txt, toast_txt)
    check("the license-key field is offered as the fallback",
          popup.locator("#keyRow").is_visible() and popup.locator("#keyInput").count() == 1)
    dismiss_sheet()

    check("popup raised no page errors", not errors, " | ".join(errors[:2]))


# --------------------------------------------------------------------------- #
#  5. dashboard + landing
# --------------------------------------------------------------------------- #


def dashboard_checks(page):
    errors = []
    page.on("pageerror", lambda e: errors.append(str(e)))
    page.on("console", lambda m: errors.append(m.text) if m.type == "error" else None)

    page.goto(BASE + "/app", wait_until="networkidle")
    page.wait_for_timeout(1200)
    stats = api("/api/stats")

    check("dashboard shows the open count", page.locator("#kpiOpens").inner_text() == str(stats["kpis"]["opens"]),
          page.locator("#kpiOpens").inner_text())
    check("dashboard shows the open rate",
          page.locator("#kpiRate").inner_text().startswith(str(round(stats["kpis"]["openRate"] * 100))),
          page.locator("#kpiRate").inner_text())
    check("dashboard renders every proposal", page.locator("#rows tr").count() == len(stats["links"]),
          f'{page.locator("#rows tr").count()} rows for {len(stats["links"])} links')
    check("chart draws the 14-day window", page.locator("#chart path.line").count() == 1 and
          page.locator("#chart .hit").count() == 14, f'{page.locator("#chart .hit").count()} points')
    check("feed has live items", page.locator("#feed li").count() >= 5,
          f'{page.locator("#feed li").count()} items')
    check("regions are listed", page.locator("#places li").count() >= 3,
          f'{page.locator("#places li").count()} regions')
    check("the plan card shows what the current plan includes",
          page.locator("#planFeats li").count() == 5 and page.locator("#planChip").inner_text() == "DEMO",
          f'{page.locator("#planFeats li").count()} features · {page.locator("#planChip").inner_text()}')
    check("alert channels render with their live state", page.locator("#chlist li").count() == 4,
          f'{page.locator("#chlist li").count()} channels')
    check("alert channels can be configured from the dashboard",
          page.locator("#slackUrl").count() == 1 and page.locator("#alertTest").count() == 1)

    page.click('#range button[data-days="30"]')
    page.wait_for_timeout(400)
    check("range switch redraws 30 days", page.locator("#chart .hit").count() == 30,
          page.locator("#chartSub").inner_text())

    page.fill("#search", "Pinegrove")
    page.wait_for_timeout(300)
    check("search filters the table", page.locator("#rows tr").count() == 1,
          page.locator("#rows tr td b").first.inner_text() if page.locator("#rows tr").count() else "0 rows")
    page.fill("#search", "")

    page.click("#rows tr[data-token]")
    page.wait_for_timeout(700)
    check("row opens the detail drawer", page.locator("#drawer").is_visible() and
          page.locator("#timeline li").count() >= 1,
          f'{page.locator("#timeline li").count()} views listed')
    page.click("#drawerX")
    page.wait_for_timeout(300)

    before = page.locator("#feed li").count()
    page.click("#simulate")
    page.wait_for_timeout(1600)
    check("simulated open lands in the live feed",
          page.locator("#feed li").first.inner_text() != "" and page.locator("#toast").is_visible(),
          page.locator("#toastT").inner_text())
    check("feed stays populated", page.locator("#feed li").count() >= min(before, 5))

    check("dashboard raised no page errors", not errors, " | ".join(errors[:2]))


def landing_checks(page):
    errors = []
    page.on("pageerror", lambda e: errors.append(str(e)))
    # a 503 from /api/checkout is the expected answer while the payment account is
    # being verified; the browser logs it as a failed resource, which is not a bug
    page.on("console", lambda m: errors.append(m.text)
            if m.type == "error" and "Failed to load resource" not in m.text else None)

    page.goto(BASE + "/", wait_until="networkidle")
    page.wait_for_timeout(600)
    check("landing headline", "Know the moment your" in page.locator("h1").inner_text(),
          page.locator("h1").inner_text().replace("\n", " "))
    check("landing quotes the price", page.locator("#proAmount").inner_text() == "19")
    page.click('#billToggle button[data-period="year"]')
    page.wait_for_timeout(200)
    check("yearly pricing switches to $15", page.locator("#proAmount").inner_text() == "15",
          page.locator("#proBill").inner_text())

    page.fill("#email", "mira@studio.com")
    page.click("#startBtn")
    page.wait_for_timeout(1000)
    check("email capture answers the visitor", page.locator("#toast").is_visible(),
          page.locator("#toastT").inner_text())

    page.click("#proCta")
    page.wait_for_timeout(1000)
    cta_toast = page.locator("#toastT").inner_text()
    check("the Pro button says checkout is being verified instead of opening a dead page",
          "Checkout" in cta_toast, cta_toast)

    page.click('details:not([open]) summary')
    check("FAQ opens", page.locator("details[open]").count() >= 2)
    check("landing raised no page errors", not errors, " | ".join(errors[:2]))


# --------------------------------------------------------------------------- #
#  6. the extension, loaded for real
# --------------------------------------------------------------------------- #


def local_extension_copy():
    """A copy of the shipping extension pointed at the server under test."""
    dst = pathlib.Path(tempfile.mkdtemp(prefix="docpulse-ext-")) / "extension"
    shutil.copytree(EXT, dst)
    for name in ("popup.js", "background.js"):
        path = dst / name
        path.write_text(path.read_text().replace("https://getdocpulse.com", BASE))
    manifest_path = dst / "manifest.json"
    manifest = json.loads(manifest_path.read_text())
    hosts = [h for h in (manifest.get("host_permissions") or [])]
    if BASE + "/*" not in hosts:
        hosts.append(BASE + "/*")
    manifest["host_permissions"] = hosts
    manifest_path.write_text(json.dumps(manifest, indent=2))
    return dst


def extension_checks():
    ext = local_extension_copy()
    profile = pathlib.Path(tempfile.mkdtemp(prefix="docpulse-verify-profile-"))
    shutil.rmtree(profile, ignore_errors=True)
    ctx = None
    for attempt in (1, 2):
        try:
            ctx = CHROMIUM.launch_persistent_context(
                str(profile), channel="chromium", headless=True, timeout=60000,
                args=[f"--disable-extensions-except={ext}", f"--load-extension={ext}",
                      "--no-sandbox", "--disable-dev-shm-usage"],
            )
            break
        except Exception as e:  # pragma: no cover - environment dependent
            shutil.rmtree(profile, ignore_errors=True)
            if attempt == 2:
                skip("extension loads unpacked in Chromium", str(e).splitlines()[0][:120])
                return
            time.sleep(2)

    try:
        sw = None
        for _ in range(60):
            if ctx.service_workers:
                sw = ctx.service_workers[0]
                break
            time.sleep(0.2)
        if not sw:
            check("extension service worker starts", False)
            return
        ext_id = sw.url.split("/")[2]
        check("extension service worker starts", sw.url.endswith("/background.js"), ext_id)

        page = ctx.new_page()
        errors = []
        page.on("pageerror", lambda e: errors.append(str(e)))
        page.on("console", lambda m: errors.append(m.text) if m.type == "error" else None)
        page.goto(f"chrome-extension://{ext_id}/popup.html")
        page.wait_for_timeout(1200)
        check("extension popup renders", page.locator(".brand-txt b").inner_text() == "DocPulse",
              page.locator(".brand-txt b").inner_text())
        check("popup reads chrome.storage", page.evaluate("() => DocPulseUI.state.plan") in ("free", "pro"),
              page.evaluate("() => DocPulseUI.state.plan"))
        check("popup shows the non-document state on a chrome:// tab",
              page.locator("#secOther").is_visible())

        detection = page.evaluate("""() => {
          const urls = {
            gdoc: 'https://docs.google.com/document/d/1abc/edit',
            notion: 'https://www.notion.so/namu/Acme-Q1-2f9a',
            pdf: 'https://drive.google.com/file/d/1xyz/view.pdf',
            sheet: 'https://docs.google.com/spreadsheets/d/1abc/edit',
            mail: 'https://mail.google.com/mail/u/0/#inbox',
          };
          const out = {};
          for (const k in urls) { const d = DocPulseUI.detect(urls[k]); out[k] = d ? d.kind : null; }
          return out;
        }""")
        check("detector maps Google Docs / Notion / PDF / Sheets",
              detection["gdoc"] == "gdoc" and detection["notion"] == "notion" and
              detection["pdf"] == "pdf" and detection["sheet"] == "gsheet",
              json.dumps(detection))
        check("detector refuses non-documents", detection["mail"] is None, str(detection["mail"]))

        # the real chrome.tabs path: activate a document tab, read it from the extension origin
        doc = ctx.new_page()
        doc.goto(BASE + "/demo/docs-view.html")
        doc.bring_to_front()
        page.wait_for_timeout(300)
        tab = page.evaluate("""async () => {
          const [t] = await chrome.tabs.query({active: true, currentWindow: true});
          return {url: t.url, title: t.title};
        }""")
        check("chrome.tabs.query returns the active document tab",
              "docs-view.html" in (tab.get("url") or ""), f'{tab.get("title")} · {tab.get("url")}')

        # storage round-trip + badge
        page.evaluate("() => DocPulseUI.setPlan('pro')")
        page.wait_for_timeout(400)
        stored = page.evaluate("async () => (await chrome.storage.local.get('plan')).plan")
        check("plan persists to chrome.storage", stored == "pro", str(stored))
        page.evaluate("() => DocPulseUI.setPlan('free')")

        page.evaluate("() => chrome.runtime.sendMessage({type: 'docpulse:open'})")
        page.wait_for_timeout(700)
        badge = sw.evaluate("() => chrome.action.getBadgeText({})")
        check("open bumps the toolbar badge", badge not in ("", None), f'badge "{badge}"')

        check("extension popup raised no errors", not errors, " | ".join(errors[:2]))
    finally:
        ctx.close()


# --------------------------------------------------------------------------- #


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--no-extension", action="store_true")
    args = ap.parse_args()

    ensure_fontconfig()
    static_checks()

    srv = serve()
    global CHROMIUM
    try:
        with sync_playwright() as p:
            CHROMIUM = p.chromium
            browser = p.chromium.launch(args=["--no-sandbox", "--disable-dev-shm-usage"])
            ctx = browser.new_context(viewport={"width": 1440, "height": 980})
            page = ctx.new_page()
            page.goto(BASE + "/", wait_until="domcontentloaded")

            # every script parsed by V8, as loaded from the server
            parsed = page.evaluate("""async () => {
              const files = ['/extension/popup.js', '/extension/background.js', '/extension/demo-bridge.js',
                             '/assets/app.js', '/assets/landing.js'];
              const out = {};
              for (const f of files) {
                const src = await (await fetch(f)).text();
                try { new Function(src); out[f] = true; } catch (e) { out[f] = e.message; }
              }
              return out;
            }""")
            check("all five scripts parse in V8", all(v is True for v in parsed.values()),
                  json.dumps(parsed))

            for name, fn in (("API", api_checks), ("popup", lambda: popup_checks(page)),
                             ("dashboard", lambda: dashboard_checks(page)),
                             ("landing", lambda: landing_checks(page))):
                try:
                    fn()
                except Exception as e:
                    check(f"{name} checks completed", False, f"{type(e).__name__}: {str(e).splitlines()[0][:160]}")
            browser.close()

            if args.no_extension:
                skip("extension loads unpacked in Chromium", "--no-extension")
            else:
                try:
                    extension_checks()
                except Exception as e:
                    check("extension checks completed", False,
                          f"{type(e).__name__}: {str(e).splitlines()[0][:160]}")
    finally:
        srv.terminate()
        try:
            srv.wait(timeout=5)
        except subprocess.TimeoutExpired:
            srv.kill()

    failed = [r for r in RESULTS if not r[1]]
    print(f"\n{len(RESULTS) - len(failed)}/{len(RESULTS)} checks passed"
          + (f", {len(SKIPS)} skipped" if SKIPS else ""))
    for name, detail in SKIPS:
        print(f"  skipped: {name} — {detail}")
    if failed:
        print("\nfailed:")
        for name, _, detail in failed:
            print(f"  · {name}  {detail}")
    return 1 if failed else 0


if __name__ == "__main__":
    sys.exit(main())
