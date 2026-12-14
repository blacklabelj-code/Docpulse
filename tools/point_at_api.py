#!/usr/bin/env python3
"""DocPulse — point the packaged extension at its hosted API.

    python3 tools/point_at_api.py https://docpulse-api.onrender.com
    python3 tools/point_at_api.py https://docpulse-api.onrender.com --rebuild
    python3 tools/point_at_api.py --reset          # back to the local demo API
    python3 tools/point_at_api.py --show           # what is configured now

Rewrites exactly three places, so the store build cannot drift:
  extension/popup.js       API_BASE default
  extension/background.js  const API
  extension/manifest.json  host_permissions (the local entries are replaced, so an
                           uploaded copy never asks to talk to 127.0.0.1)

--rebuild then re-runs tools/build_dist.py so dist/docpulse-store.zip matches.
"""
from __future__ import annotations

import argparse
import json
import pathlib
import re
import subprocess
import sys

ROOT = pathlib.Path(__file__).resolve().parent.parent
POPUP = ROOT / "extension" / "popup.js"
BG = ROOT / "extension" / "background.js"
MANIFEST = ROOT / "extension" / "manifest.json"

LOCAL = "http://127.0.0.1:8787"
LOCAL_HOSTS = ["http://127.0.0.1/*", "http://localhost/*", "https://api.docpulse.io/*"]

POPUP_RE = re.compile(r'(const API_BASE = Bridge \? \(Bridge\.apiBase \|\| ""\) : ")([^"]+)(";)')
BG_RE = re.compile(r'(const API = ")([^"]+)(";)')


def current() -> dict:
    popup = POPUP_RE.search(POPUP.read_text(encoding="utf-8"))
    bg = BG_RE.search(BG.read_text(encoding="utf-8"))
    manifest = json.loads(MANIFEST.read_text(encoding="utf-8"))
    return {
        "popup.js": popup.group(2) if popup else "(pattern not found)",
        "background.js": bg.group(2) if bg else "(pattern not found)",
        "host_permissions": manifest.get("host_permissions", []),
    }


def apply(api: str, hosts: list[str]) -> None:
    text = POPUP.read_text(encoding="utf-8")
    text, n1 = POPUP_RE.subn(lambda m: m.group(1) + api + m.group(3), text)
    POPUP.write_text(text, encoding="utf-8")

    text = BG.read_text(encoding="utf-8")
    text, n2 = BG_RE.subn(lambda m: m.group(1) + api + m.group(3), text)
    BG.write_text(text, encoding="utf-8")

    manifest = json.loads(MANIFEST.read_text(encoding="utf-8"))
    manifest["host_permissions"] = hosts
    MANIFEST.write_text(json.dumps(manifest, ensure_ascii=False, indent=2) + "\n", encoding="utf-8")
    if n1 != 1 or n2 != 1:
        raise SystemExit(f"expected one match per file, got popup={n1} background={n2}")


def main() -> int:
    ap = argparse.ArgumentParser()
    ap.add_argument("api", nargs="?", help="https://your-service.onrender.com")
    ap.add_argument("--rebuild", action="store_true", help="re-run tools/build_dist.py afterwards")
    ap.add_argument("--reset", action="store_true", help="restore the local demo API")
    ap.add_argument("--show", action="store_true", help="print the current configuration")
    args = ap.parse_args()

    if args.show or (not args.api and not args.reset):
        print(json.dumps(current(), ensure_ascii=False, indent=2))
        return 0

    if args.reset:
        apply(LOCAL, LOCAL_HOSTS)
        print(f"reset to the local demo API: {LOCAL}")
    else:
        api = args.api.rstrip("/")
        if not re.match(r"^https://[^\s/]+(\.[^\s/]+)+(/.*)?$", api):
            print("expected an https:// URL, e.g. https://docpulse-api.onrender.com")
            return 2
        origin = re.match(r"^(https://[^/]+)", api).group(1)
        apply(api, [origin + "/*"])
        print(f"API → {api}")
        print(f"host_permissions → {origin}/*")

    if args.rebuild:
        return subprocess.call([sys.executable, str(ROOT / "tools" / "build_dist.py")])
    print("run tools/build_dist.py to rebuild dist/docpulse-store.zip")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
