#!/usr/bin/env python3
"""DocPulse — build the Chrome Web Store upload zip.

    python3 tools/build_dist.py

Packs ONLY `extension/` into `dist/docpulse-store.zip`. The web app, previews and
tooling stay out. The built zip is re-opened and checked: manifest parses, the
service worker and every referenced file are inside, icons are the right size.

Before uploading, point the API at the hosted deployment:

    python3 tools/point_at_api.py https://docpulse-api.onrender.com --rebuild

(`tools/point_at_api.py` rewrites `const API` in popup.js/background.js and the
matching host_permissions entry, then rebuilds this zip.)
"""
from __future__ import annotations

import hashlib
import io
import json
import pathlib
import zipfile

from PIL import Image

ROOT = pathlib.Path(__file__).resolve().parent.parent
EXT = ROOT / "extension"
DIST = ROOT / "dist"
ZIP = DIST / "docpulse-store.zip"
STAMP = (2026, 12, 15, 0, 0, 0)


def build() -> pathlib.Path:
    DIST.mkdir(exist_ok=True)
    files = sorted(p for p in EXT.rglob("*") if p.is_file())
    with zipfile.ZipFile(ZIP, "w", zipfile.ZIP_DEFLATED, compresslevel=9) as zf:
        for path in files:
            rel = path.relative_to(EXT).as_posix()
            info = zipfile.ZipInfo(rel, date_time=STAMP)
            info.compress_type = zipfile.ZIP_DEFLATED
            info.external_attr = 0o644 << 16
            zf.writestr(info, path.read_bytes())
    return ZIP


def verify() -> list[str]:
    problems: list[str] = []
    with zipfile.ZipFile(ZIP) as zf:
        bad = zf.testzip()
        if bad:
            problems.append(f"corrupt entry: {bad}")
        names = zf.namelist()
        data = {n: zf.read(n) for n in names}

    manifest = json.loads(data["manifest.json"].decode("utf-8"))
    if manifest.get("manifest_version") != 3:
        problems.append("manifest is not MV3")
    if len(manifest.get("name", "")) > 75:
        problems.append("name longer than 75 chars")
    if not 0 < len(manifest.get("description", "")) <= 132:
        problems.append(f"description must be 1–132 chars ({len(manifest.get('description', ''))})")
    if set(manifest.get("permissions", [])) - {"activeTab", "storage"}:
        problems.append(f"unexpected permissions: {manifest['permissions']}")

    sw = (manifest.get("background") or {}).get("service_worker")
    if not sw or sw not in data:
        problems.append("service worker missing from zip")
    for rel in ("popup.html", "popup.js", "popup.css"):
        if rel not in data:
            problems.append(f"missing from zip: {rel}")
    for size, rel in (manifest.get("icons") or {}).items():
        referenced = (manifest.get("action") or {}).get("default_icon", {}).get(size)
        for r in {rel, referenced}:
            if r and r not in data:
                problems.append(f"icon missing from zip: {r}")
                continue
        with Image.open(io.BytesIO(data[rel])) as im:
            if im.size != (int(size), int(size)):
                problems.append(f"{rel} is {im.size}, expected {size}×{size}")

    hosts = manifest.get("host_permissions") or []
    local = [h for h in hosts if "127.0.0.1" in h or "localhost" in h]
    if local:
        print("  note: zip still allows the local API:", ", ".join(local))
        print("        run tools/point_at_api.py <https://…> --rebuild before uploading")

    for name in names:
        if name.startswith(("web/", "previews/", "tools/", "dist/", "store/")):
            problems.append(f"non-extension file packed: {name}")
        if name.endswith((".py", ".md", ".yaml", ".txt")) and name != "requirements.txt":
            problems.append(f"documentation file packed: {name}")
    return problems


def main() -> int:
    build()
    problems = verify()
    with zipfile.ZipFile(ZIP) as zf:
        names = zf.namelist()
    digest = hashlib.sha256(ZIP.read_bytes()).hexdigest()
    print(f"{ZIP.relative_to(ROOT)}  {ZIP.stat().st_size / 1024:.0f} KB  {len(names)} files  sha256 {digest[:16]}…")
    for name in names:
        print("  ", name)
    if problems:
        print("\nPROBLEMS")
        for p in problems:
            print("  -", p)
        return 1
    print("\nzip ok — single MV3 extension with a service worker")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
