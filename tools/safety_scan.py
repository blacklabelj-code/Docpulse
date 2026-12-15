#!/usr/bin/env python3
"""DocPulse — identity sweep over everything that ships.

    python3 tools/safety_scan.py

Same rule set as the other track: the operator's real name, business number,
trade names, cities and the signage/advertising vertical must not appear in the
zip, the store documents or the artwork metadata.
"""
from __future__ import annotations

import hashlib
import pathlib
import re
import sys
import zipfile

from PIL import Image

ROOT = pathlib.Path(__file__).resolve().parent.parent

FORBIDDEN = [
    (r"정순규", "real name"),
    (r"순규", "given name fragment"),
    (r"740-31-00892", "business registration number"),
    (r"간판", "signage trade"),
    (r"현수막", "banner / signage"),
    (r"홍부", "second trade name"),
    (r"청주", "city (workplace)"),
    (r"부산", "city (home)"),
    (r"광고", "advertising vertical"),
    (r"sign\s?maker", "signage trade (en)"),
    (r"signage", "signage trade (en)"),
]

TEXT_SUFFIXES = {".js", ".json", ".html", ".css", ".md", ".txt", ".svg", ".yaml", ".yml", ".py", ""}


def scan_text(label: str, text: str, hits) -> None:
    for pattern, why in FORBIDDEN:
        for m in re.finditer(pattern, text, flags=re.IGNORECASE):
            line = text.count("\n", 0, m.start()) + 1
            excerpt = text[max(0, m.start() - 40): m.end() + 40].replace("\n", " ")
            hits.append((label, f"line {line}", why, excerpt))


def main() -> int:
    hits: list[tuple[str, str, str, str]] = []

    zips = sorted((ROOT / "dist").glob("*.zip"))
    if not zips:
        print("no zip in dist/ — run tools/build_dist.py first")
        return 1
    for zip_path in zips:
        with zipfile.ZipFile(zip_path) as zf:
            names = zf.namelist()
            for name in names:
                data = zf.read(name)
                suffix = pathlib.Path(name).suffix.lower()
                if suffix in TEXT_SUFFIXES:
                    scan_text(f"{zip_path.name}:{name}", data.decode("utf-8", "replace"), hits)
                else:
                    for encoding in ("utf-8", "utf-16-le"):
                        scan_text(f"{zip_path.name}:{name}", data.decode(encoding, "ignore"), hits)
        print(f"scanned {zip_path.relative_to(ROOT)}  {len(names)} files")

    # what actually ships to the web host, plus the root documents a buyer reads
    shipped = []
    for folder in ("web", "extension"):
        shipped += [p for p in (ROOT / folder).rglob("*")
                    if p.is_file() and p.suffix.lower() in TEXT_SUFFIXES]
    # product-facing root documents only: internal planning notes (DOMAIN-OPTIONS.md)
    # and the scanner's own pattern list are not shipped to a buyer
    shipped += [p for p in (ROOT.glob("*.md")) if p.is_file() and p.name != "DOMAIN-OPTIONS.md"]
    shipped += [p for p in (ROOT.glob("render.yaml")) if p.is_file()]
    for path in shipped:
        scan_text(str(path.relative_to(ROOT)), path.read_text(encoding="utf-8", errors="replace"), hits)
    print(f"scanned {len(shipped)} shipped source files")

    docs = sorted((ROOT / "store").rglob("*.md")) + sorted((ROOT / "store").rglob("*.html"))
    for doc in docs:
        scan_text(str(doc.relative_to(ROOT)), doc.read_text(encoding="utf-8"), hits)
    print(f"scanned {len(docs)} store documents")

    images = sorted((ROOT / "store" / "assets").glob("*.png")) + sorted((ROOT / "previews").glob("*.png"))
    for image in images:
        with Image.open(image) as im:
            for key, value in im.info.items():
                if isinstance(value, (str, bytes)):
                    scan_text(f"{image.relative_to(ROOT)}[{key}]", str(value), hits)
    print(f"scanned metadata of {len(images)} images")

    print()
    for image in sorted((ROOT / "store" / "assets").glob("*.png")):
        with Image.open(image) as im:
            digest = hashlib.sha256(image.read_bytes()).hexdigest()[:12]
            print(f"  {image.relative_to(ROOT)}  {im.size[0]}×{im.size[1]}  sha256 {digest}…  (needs an eyeball)")

    print()
    if hits:
        print(f"{len(hits)} HIT(S)")
        for label, where, why, excerpt in hits:
            print(f"  {label} {where}  [{why}]  …{excerpt}…")
        return 1
    print("clean — 0 hits for name / business number / trade names / cities / signage & advertising")
    return 0


if __name__ == "__main__":
    sys.exit(main())
