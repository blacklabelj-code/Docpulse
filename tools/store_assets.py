#!/usr/bin/env python3
"""DocPulse — generate the Chrome Web Store artwork.

    PLAYWRIGHT_BROWSERS_PATH=... python3 tools/store_assets.py

Writes exactly-sized files:

    store/assets/screenshot-1-1280x800.png   one click → tracked link
    store/assets/screenshot-2-1280x800.png   the dashboard: who, when, where
    store/assets/screenshot-3-1280x800.png   what the client sees
    store/assets/promo-small-440x280.png     small promo tile

Rendered as real HTML at 2x and downscaled, so type stays crisp at 1280×800.
"""
from __future__ import annotations

import http.server
import pathlib
import socketserver
import threading
from functools import partial

from PIL import Image
from playwright.sync_api import sync_playwright

ROOT = pathlib.Path(__file__).resolve().parent.parent
OUT = ROOT / "store" / "assets"
BUILD = ROOT / "store" / "_build"

P_POPUP = "previews/01-popup.png"
P_DASH = "previews/03-dashboard.png"
P_CLIENT = "previews/07-client-view.png"
ICON = "extension/icons/icon512.png"

PURPLE = "#5b4bff"

HTML = f"""<!DOCTYPE html><html lang="en"><head><meta charset="utf-8"><style>
*{{box-sizing:border-box;margin:0;padding:0}}
body{{font-family:-apple-system,BlinkMacSystemFont,'Segoe UI',Roboto,'Helvetica Neue',Arial,sans-serif;
  -webkit-font-smoothing:antialiased;color:#12102b}}
.slide{{position:relative;overflow:hidden}}
img{{display:block}}
.kick{{display:inline-flex;align-items:center;gap:9px;font-size:13.5px;font-weight:700;letter-spacing:.06em;
  text-transform:uppercase;border-radius:999px;padding:7px 14px}}
.dot{{width:7px;height:7px;border-radius:50%;background:{PURPLE}}}

/* 1 — popup on dark */
#s1{{width:1280px;height:800px;background:
  radial-gradient(760px 560px at 16% 8%, #3a2ea8 0%, rgba(58,46,168,0) 62%),
  linear-gradient(150deg,#12102b 0%,#161236 52%,#0f0d24 100%);color:#fff}}
#s1 .glow{{position:absolute;right:-120px;top:-140px;width:620px;height:620px;border-radius:50%;
  background:radial-gradient(circle,#5b4bff55 0%,rgba(91,75,255,0) 70%)}}
#s1 .col{{position:absolute;left:74px;top:96px;width:540px}}
#s1 .kick{{background:rgba(255,255,255,.1);border:1px solid rgba(255,255,255,.18);color:#d7d1ff}}
#s1 h2{{margin-top:24px;font-size:43px;line-height:1.19;letter-spacing:-.035em;font-weight:800}}
#s1 p{{margin-top:20px;font-size:17px;line-height:1.55;color:#b8b3d4;font-weight:450;max-width:470px}}
#s1 ul{{margin-top:26px;list-style:none;display:grid;gap:12px}}
#s1 li{{display:flex;gap:11px;font-size:15.5px;color:#cfcbe8;font-weight:500}}
#s1 li b{{color:#fff;font-weight:700}}
#s1 .tick{{flex:0 0 auto;width:21px;height:21px;border-radius:50%;background:rgba(91,75,255,.28);
  border:1px solid rgba(150,135,255,.6);display:grid;place-items:center;font-size:11px;color:#cfc6ff}}
#s1 .shot{{position:absolute;right:96px;top:38px;height:724px;border-radius:14px;
  box-shadow:0 44px 90px -30px rgba(0,0,0,.85),0 0 0 1px rgba(255,255,255,.12)}}

/* 2 — dashboard */
#s2{{width:1280px;height:800px;background:#f5f6fb}}
#s2 .col{{position:absolute;left:64px;top:84px;width:352px}}
#s2 .kick{{background:#ecebff;color:{PURPLE}}}
#s2 h2{{margin-top:20px;font-size:36px;line-height:1.22;letter-spacing:-.03em;font-weight:800;color:#12102b}}
#s2 p{{margin-top:16px;font-size:15.5px;line-height:1.6;color:#565174;font-weight:450}}
#s2 .stats{{margin-top:34px;display:grid;gap:15px}}
#s2 .stat{{display:flex;align-items:baseline;gap:9px;font-size:14.5px;color:#565174;line-height:1.4}}
#s2 .stat b{{font-size:21px;font-weight:800;color:#12102b;letter-spacing:-.02em;flex:0 0 auto}}
#s2 .shot{{position:absolute;right:-26px;top:64px;width:886px;border-radius:14px;
  box-shadow:0 30px 64px -28px rgba(20,16,60,.45),0 0 0 1px rgba(20,16,60,.07)}}

/* 3 — client view */
#s3{{width:1280px;height:800px;background:
  radial-gradient(700px 520px at 90% 0%, #efeaff 0%, rgba(239,234,255,0) 60%),
  linear-gradient(160deg,#fbfaff 0%,#f4f2ff 100%)}}
#s3 .col{{position:absolute;left:72px;top:104px;width:452px}}
#s3 .kick{{background:#fff;border:1px solid #e4e1ff;color:{PURPLE}}}
#s3 h2{{margin-top:22px;font-size:36px;line-height:1.2;letter-spacing:-.032em;font-weight:800}}
#s3 p{{margin-top:18px;font-size:15.5px;line-height:1.62;color:#565174}}
#s3 .badge{{margin-top:30px;display:flex;align-items:flex-start;gap:9px;background:#fff;border:1px solid #e6e3f7;
  border-radius:12px;padding:12px 15px;font-size:13px;line-height:1.5;color:#3b3557;font-weight:600;box-shadow:0 10px 24px -20px rgba(20,16,60,.6);max-width:452px}}
#s3 .shot{{position:absolute;right:48px;top:52px;height:696px;border-radius:12px;
  box-shadow:0 34px 70px -30px rgba(20,16,60,.45),0 0 0 1px rgba(20,16,60,.08)}}

/* promo tile */
#tile{{width:440px;height:280px;background:
  radial-gradient(420px 300px at 84% 4%, #5b4bff 0%, rgba(91,75,255,0) 66%),
  linear-gradient(150deg,#141032 0%,#191545 58%,#120f2c 100%);color:#fff;padding:26px 28px}}
#tile .top{{display:flex;align-items:center;gap:10px;font-size:15px;font-weight:750;letter-spacing:-.01em}}
#tile .top img{{width:34px;height:34px;border-radius:9px}}
#tile h3{{margin-top:20px;font-size:29px;line-height:1.2;letter-spacing:-.03em;font-weight:800}}
#tile p{{margin-top:9px;font-size:14.5px;font-weight:550;color:#b9b2e0;line-height:1.4}}
#tile .row{{position:absolute;left:28px;bottom:22px;display:flex;gap:7px;font-size:11.5px;font-weight:650;color:#ddd7ff}}
#tile .row span{{padding:4px 9px;border-radius:999px;background:rgba(255,255,255,.1);border:1px solid rgba(255,255,255,.16)}}
</style></head><body>

<section class="slide" id="s1">
  <div class="glow"></div>
  <div class="col">
    <span class="kick"><span class="dot"></span>One click</span>
    <h2>Turn a document<br>into a tracked link</h2>
    <p>Open a Google Doc, Notion page or PDF, click the icon, and paste the link into your reply. The popup reads only the tab's URL and title — never the document.</p>
    <ul>
      <li><span class="tick">✓</span><span><b>No OAuth, no client login.</b> Nothing for the client to install.</span></li>
      <li><span class="tick">✓</span><span><b>Named link in one click</b> — <code style="color:#cfc6ff">getdocpulse.com/r/acme-corp-96cb</code></span></li>
      <li><span class="tick">✓</span><span><b>Live alert</b> the moment it is opened.</span></li>
    </ul>
  </div>
  <img class="shot" src="/{P_POPUP}" alt="">
</section>

<section class="slide" id="s2">
  <div class="col">
    <span class="kick"><span class="dot"></span>Dashboard</span>
    <h2>See who opened it,<br>when and from where</h2>
    <p>Every open is a row: client, device, city, read time, and how long after sending. Opens stream in live while you watch.</p>
    <div class="stats">
      <div class="stat"><b>81</b> opens across 24 tracked proposals</div>
      <div class="stat"><b>75%</b> of proposals opened at least once</div>
      <div class="stat"><b>1d 17h</b> median time to first open</div>
      <div class="stat"><b>2m 52s</b> average read time per open</div>
    </div>
  </div>
  <img class="shot" src="/{P_DASH}" alt="">
</section>

<section class="slide" id="s3">
  <div class="col">
    <span class="kick"><span class="dot"></span>What the client sees</span>
    <h2>Your proposal,<br>not your tracking</h2>
    <p>A clean read-only page with your studio's name at the top and one small badge. No login wall, no “request access”, no extra branding on Pro.</p>
    <span class="badge">One small badge only — everything else on the page is your proposal.</span>
  </div>
  <img class="shot" src="/{P_CLIENT}" alt="">
</section>

<section class="slide" id="tile">
  <div class="top"><img src="/{ICON}" alt="">DocPulse</div>
  <h3>Know when your<br>proposal is opened</h3>
  <p>Tracked links · live alerts · read time</p>
  <div class="row"><span>Chrome</span><span>No client login</span></div>
</section>

</body></html>"""


def serve(directory: pathlib.Path):
    handler = partial(http.server.SimpleHTTPRequestHandler, directory=str(directory))
    handler.log_message = lambda *a, **k: None
    httpd = socketserver.TCPServer(("127.0.0.1", 0), handler)
    threading.Thread(target=httpd.serve_forever, daemon=True).start()
    return httpd, f"http://127.0.0.1:{httpd.server_address[1]}"


TARGETS = [
    ("s1", "screenshot-1-1280x800.png", (1280, 800)),
    ("s2", "screenshot-2-1280x800.png", (1280, 800)),
    ("s3", "screenshot-3-1280x800.png", (1280, 800)),
    ("tile", "promo-small-440x280.png", (440, 280)),
]


def main() -> int:
    OUT.mkdir(parents=True, exist_ok=True)
    BUILD.mkdir(parents=True, exist_ok=True)
    (BUILD / "slides.html").write_text(HTML, encoding="utf-8")

    httpd, base = serve(ROOT)
    try:
        with sync_playwright() as p:
            browser = p.chromium.launch(args=["--no-sandbox"])
            page = browser.new_page(viewport={"width": 1400, "height": 900}, device_scale_factor=2)
            page.goto(f"{base}/store/_build/slides.html", wait_until="networkidle")
            page.wait_for_timeout(700)
            for slider_id, name, size in TARGETS:
                raw = BUILD / (name + ".raw.png")
                page.locator("#" + slider_id).screenshot(path=str(raw))
                with Image.open(raw) as im:
                    im = im.convert("RGB").resize(size, Image.LANCZOS)
                    im.save(OUT / name, optimize=True)
                raw.unlink()
                print(f"{name:30s} {size[0]}×{size[1]}")
            browser.close()
    finally:
        httpd.shutdown()

    for _, name, size in TARGETS:
        with Image.open(OUT / name) as im:
            if im.size != size:
                print("wrong size:", name, im.size)
                return 1
    print("all artwork at exact size")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
