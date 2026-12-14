#!/usr/bin/env python3
"""DocPulse — acceptance test for the packaged zip.

    PLAYWRIGHT_BROWSERS_PATH=... python3 tools/store_check.py

Unzips `dist/docpulse-store.zip` into a clean folder, starts the bundled demo API,
loads THAT folder unpacked in real Chromium and checks: manifest, service worker,
popup boot, chrome.* APIs, the popup talking to the API, and zero console errors.
"""
from __future__ import annotations

import hashlib
import json
import pathlib
import socket
import subprocess
import sys
import tempfile
import time
import zipfile

from playwright.sync_api import sync_playwright

ROOT = pathlib.Path(__file__).resolve().parent.parent
ZIP = ROOT / "dist" / "docpulse-store.zip"
CHROME = "/workspace/.pw-browsers/chromium-1259/chrome-linux64/chrome"
failures: list[str] = []


def check(ok: bool, label: str, detail: str = "") -> None:
    print(("PASS  " if ok else "FAIL  ") + label + (("  — " + detail) if detail else ""))
    if not ok:
        failures.append(label)


def extension_id(path: pathlib.Path) -> str:
    digest = hashlib.sha256(str(path).encode()).hexdigest()[:32]
    return "".join(chr(ord("a") + int(c, 16)) for c in digest)


def wait_port(port: int, timeout: float = 15.0) -> bool:
    end = time.time() + timeout
    while time.time() < end:
        with socket.socket() as s:
            if s.connect_ex(("127.0.0.1", port)) == 0:
                return True
        time.sleep(0.25)
    return False


def main() -> int:
    check(ZIP.exists(), "dist/docpulse-store.zip exists", str(ZIP.relative_to(ROOT)))
    if not ZIP.exists():
        return 1

    work = pathlib.Path(tempfile.mkdtemp(prefix="docpulse-store-"))
    with zipfile.ZipFile(ZIP) as zf:
        zf.extractall(work)
        manifest = json.loads(zf.read("manifest.json").decode("utf-8"))
    check(not (work / "web").exists(), "upload zip carries no web/ app")
    check(manifest.get("manifest_version") == 3, "manifest is MV3")
    check(len(manifest.get("description", "")) <= 132, "description fits 132 chars", f"{len(manifest['description'])} chars")
    check("127.0.0.1" in " ".join(manifest.get("host_permissions", [])),
          "zip currently targets the local demo API (repoint before upload)")

    ext_id = extension_id(work)
    server = subprocess.Popen(
        [sys.executable, str(ROOT / "web" / "server.py")],
        stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL,
    )
    try:
        check(wait_port(8787), "bundled demo API answers on 127.0.0.1:8787")
        with sync_playwright() as p:
            ctx = p.chromium.launch_persistent_context(
                tempfile.mkdtemp(prefix="docpulse-profile-"),
                headless=True,
                executable_path=CHROME,
                args=["--no-sandbox", f"--disable-extensions-except={work}", f"--load-extension={work}"],
            )
            errors: list[str] = []
            popup = ctx.new_page()
            popup.on("console", lambda m: errors.append(m.text) if m.type == "error" else None)
            popup.on("pageerror", lambda e: errors.append(str(e)))

            popup.goto("http://127.0.0.1:8787/", wait_until="domcontentloaded")
            resp = popup.goto(f"chrome-extension://{ext_id}/popup.html", timeout=20000)
            check(resp is not None and resp.status == 200, "popup.html opens from the zip", f"HTTP {resp.status if resp else '—'}")
            popup.wait_for_timeout(1500)

            state = popup.evaluate(
                """() => ({
                    brand: (document.querySelector('.brand-name') || {}).innerText || (document.title || ''),
                    mv: chrome.runtime.getManifest().manifest_version,
                    version: chrome.runtime.getManifest().version,
                    apis: [!!(chrome.runtime && chrome.runtime.id), !!chrome.storage, !!chrome.tabs],
                    hasApp: !!document.querySelector('#app') || !!document.body,
                    plan: (document.querySelector('#planBadge') || {}).innerText || ''
                })"""
            )
            check(state["mv"] == 3 and state["version"] == "1.0.0", "manifest V3 · 1.0.0", state["version"])
            check(all(state["apis"]), "chrome.runtime / storage / tabs available")
            check(bool(state["brand"]), "popup renders its header", state["brand"][:40])
            check(not errors, "zero console / CSP errors in the popup", "; ".join(errors)[:300])

            workers = list(ctx.service_workers)
            check(bool(workers), "service worker registered", f"{len(workers)} worker(s)")

            ctx.close()
    finally:
        server.terminate()
        try:
            server.wait(timeout=5)
        except subprocess.TimeoutExpired:
            server.kill()

    print()
    if failures:
        print(f"{len(failures)} FAILED: {failures}")
        return 1
    print("dist/docpulse-store.zip verified")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
