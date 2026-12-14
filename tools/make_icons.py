#!/usr/bin/env python3
"""
DocPulse — draw the icon set (no external assets).

    python3 tools/make_icons.py

A rounded tile in the brand gradient with the pulse trace that gives the product
its name. Drawn at 4x and downsampled so 16px stays legible.
"""
import pathlib

from PIL import Image, ImageDraw

ROOT = pathlib.Path(__file__).resolve().parent.parent
OUT = ROOT / "extension" / "icons"
WEB = ROOT / "web" / "assets"

BRAND_TOP = (75, 75, 247)      # #4B4BF7
BRAND_BOTTOM = (124, 92, 250)  # #7C5CFA
S = 4                          # supersample


def gradient(size):
    img = Image.new("RGB", (size, size))
    px = img.load()
    for y in range(size):
        for x in range(size):
            t = (x / size * 0.35) + (y / size * 0.65)
            px[x, y] = tuple(
                round(BRAND_TOP[i] + (BRAND_BOTTOM[i] - BRAND_TOP[i]) * t) for i in range(3)
            )
    return img


def tile(size=S * 512):
    base = gradient(size).convert("RGBA")
    mask = Image.new("L", (size, size), 0)
    d = ImageDraw.Draw(mask)
    pad = round(size * 0.035)
    d.rounded_rectangle([pad, pad, size - pad, size - pad], radius=round(size * 0.235), fill=255)
    base.putalpha(mask)

    # soft top-light so the tile reads as a physical chip, not a flat swatch
    gloss = Image.new("L", (size, size), 0)
    gd = ImageDraw.Draw(gloss)
    gd.ellipse([-size * 0.3, -size * 0.75, size * 1.3, size * 0.45], fill=46)
    white = Image.new("RGBA", (size, size), (255, 255, 255, 0))
    white.putalpha(gloss.point(lambda v: int(v * 0.55)))
    base = Image.alpha_composite(base, Image.composite(white, Image.new("RGBA", (size, size), (0, 0, 0, 0)), mask))

    # the pulse
    draw = ImageDraw.Draw(base)
    w = round(size * 0.072)
    pts = [(0.145, 0.545), (0.285, 0.545), (0.375, 0.315), (0.505, 0.775),
           (0.615, 0.415), (0.695, 0.545), (0.855, 0.545)]
    pts = [(x * size, y * size) for x, y in pts]
    draw.line(pts, fill=(255, 255, 255, 255), width=w, joint="curve")
    for p in (pts[0], pts[-1]):
        r = w / 2
        draw.ellipse([p[0] - r, p[1] - r, p[0] + r, p[1] + r], fill=(255, 255, 255, 255))

    # a live dot, only where there is room for it to read
    if size >= 96:
        r = size * 0.052
        cx, cy = size * 0.845, size * 0.245
        draw.ellipse([cx - r, cy - r, cx + r, cy + r], fill=(52, 231, 176, 255))

    return base


def main():
    OUT.mkdir(parents=True, exist_ok=True)
    WEB.mkdir(parents=True, exist_ok=True)
    master = tile()
    for px in (512, 128, 48, 32, 16):
        img = master.resize((px, px), Image.LANCZOS)
        img.save(OUT / f"icon{px}.png")
    master.resize((32, 32), Image.LANCZOS).save(WEB / "favicon.png")
    master.resize((180, 180), Image.LANCZOS).save(WEB / "apple-touch-icon.png")
    master.resize((64, 64), Image.LANCZOS).save(WEB / "icon-mark.png")

    (OUT / "icon.svg").write_text(
        """<svg xmlns="http://www.w3.org/2000/svg" viewBox="0 0 512 512">
  <defs>
    <linearGradient id="g" x1="0" y1="0" x2="1" y2="1">
      <stop offset="0" stop-color="#4B4BF7"/><stop offset="1" stop-color="#7C5CFA"/>
    </linearGradient>
  </defs>
  <rect x="18" y="18" width="476" height="476" rx="120" fill="url(#g)"/>
  <path d="M74 279h72l46-118 66 235 56-184 41 67h82" fill="none" stroke="#fff"
        stroke-width="37" stroke-linecap="round" stroke-linejoin="round"/>
  <circle cx="433" cy="125" r="27" fill="#34E7B0"/>
</svg>
""",
        encoding="utf-8",
    )
    print("wrote icons:", ", ".join(p.name for p in sorted(OUT.glob("*.png"))))


if __name__ == "__main__":
    main()
