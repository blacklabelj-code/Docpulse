#!/usr/bin/env python3
"""
DocPulse — regenerate the previews.

    python3 tools/preview.py

Starts the demo server, drives the real UI, and writes previews/01..08.png at 2x.
Nothing here is a mock-up: every screenshot is the shipping page with live data.
"""

import json
import os
import pathlib
import shutil
import socket
import subprocess
import sys
import time
import urllib.request

from playwright.sync_api import sync_playwright

ROOT = pathlib.Path(__file__).resolve().parent.parent
OUT = ROOT / "previews"
PORT = int(os.environ.get("DOCPULSE_PORT", "8787"))
BASE = f"http://127.0.0.1:{PORT}"


def ensure_fontconfig():
    conf = pathlib.Path.home() / ".config" / "fontconfig" / "fonts.conf"
    if not conf.exists():
        conf.parent.mkdir(parents=True, exist_ok=True)
        shutil.copy(ROOT / "tools" / "fonts.conf", conf)


def serve():
    proc = subprocess.Popen([sys.executable, str(ROOT / "web/server.py"), "--port", str(PORT), "--quiet"],
                            stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL)
    for _ in range(80):
        try:
            with socket.create_connection(("127.0.0.1", PORT), timeout=1):
                return proc
        except OSError:
            time.sleep(0.15)
    raise RuntimeError("demo server did not start")


def api(path, data=None):
    req = urllib.request.Request(BASE + path, data=json.dumps(data).encode() if data is not None else None,
                                 headers={"Content-Type": "application/json"})
    with urllib.request.urlopen(req, timeout=10) as r:
        return json.loads(r.read().decode())


def main():
    OUT.mkdir(exist_ok=True)
    ensure_fontconfig()
    srv = serve()
    try:
        with sync_playwright() as p:
            browser = p.chromium.launch(args=["--no-sandbox", "--disable-dev-shm-usage"])
            ctx = browser.new_context(viewport={"width": 1500, "height": 1010}, device_scale_factor=2)

            # ---------------------------------------------------- popup, in context
            page = ctx.new_page()
            page.goto(BASE + "/demo/", wait_until="networkidle")
            page.wait_for_timeout(1600)
            popup = next(f for f in page.frames if "popup.html" in f.url)

            popup.click("#createBtn")
            page.wait_for_timeout(1300)
            token = popup.evaluate("() => DocPulseUI.state.link")
            api("/api/simulate", {"token": token, "region": "New York, US", "device": "Desktop"})
            page.wait_for_timeout(1500)

            page.locator("#popupHost").screenshot(path=str(OUT / "01-popup.png"))
            page.screenshot(path=str(OUT / "02-in-context.png"), full_page=True)

            # a second open so the row shows a real count, then Pro view
            api("/api/simulate", {"token": token, "region": "Berlin, DE", "device": "Mobile"})
            page.wait_for_timeout(6000)   # let the queued alerts drain before capturing
            popup.evaluate("() => DocPulseUI.setPlan('pro')")
            page.wait_for_timeout(11500)   # the alert queue holds two toasts; let both clear
            page.locator("#popupHost").screenshot(path=str(OUT / "08-popup-pro.png"))

            # ------------------------------------------------ dashboard (fresh seed)
            # the popup flow above created links; reset so the dashboard shows the
            # seeded book of business rather than the artefacts of this run
            api("/api/reset", {})
            time.sleep(0.4)

            dash = ctx.new_page()
            dash.set_viewport_size({"width": 1440, "height": 1080})
            dash.goto(BASE + "/app", wait_until="networkidle")
            dash.wait_for_timeout(1500)
            dash.screenshot(path=str(OUT / "03-dashboard.png"))

            dash.click("#rows tr[data-token]")
            dash.wait_for_timeout(900)
            dash.screenshot(path=str(OUT / "04-proposal-detail.png"))
            dash.click("#drawerX")
            dash.wait_for_timeout(300)

            # ------------------------------------------------------------ landing
            land = ctx.new_page()
            land.set_viewport_size({"width": 1440, "height": 900})
            land.goto(BASE + "/", wait_until="networkidle")
            land.wait_for_timeout(900)
            land.screenshot(path=str(OUT / "05-landing.png"))

            land.evaluate("""
              () => { const y = document.querySelector('#pricing').offsetTop - 62; window.scrollTo(0, y); }
            """)
            land.wait_for_timeout(700)
            land.screenshot(path=str(OUT / "06-pricing.png"))

            # ------------------------------------------- the client's tracked page
            link = api("/api/links", {"docUrl": "https://docs.google.com/document/d/1AcmeQ1BrandRefresh2027/edit",
                                      "docTitle": "Acme Corp — Q1 Brand Refresh",
                                      "client": "Acme Corp"})["link"]
            client = ctx.new_page()
            client.set_viewport_size({"width": 1280, "height": 940})
            client.goto(f"{BASE}/r/{link['token']}?local=1", wait_until="networkidle")
            client.wait_for_timeout(1400)
            client.screenshot(path=str(OUT / "07-client-view.png"), full_page=True)

            browser.close()
    finally:
        srv.terminate()
        try:
            srv.wait(timeout=5)
        except subprocess.TimeoutExpired:
            srv.kill()

    print("wrote", ", ".join(sorted(p.name for p in OUT.glob("*.png"))))


if __name__ == "__main__":
    main()
