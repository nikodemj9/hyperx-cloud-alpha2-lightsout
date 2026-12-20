"""Render the app icon (headset with boom mic inside a rainbow dial ring).

Pure Pillow so it works without an SVG rasterizer. Run once when the icon changes:
    python tools/make_icon.py
Writes assets/icon_256.png (GUI window icon and .deb menu icon), assets/icon.ico
(Windows .exe) and assets/icon.svg (README header); the SVG matches the PNG.
The tray draws the same headset itself in hyperx_alpha2/tray.py.
"""
from __future__ import annotations

import colorsys
import math
from pathlib import Path

from PIL import Image, ImageDraw

ASSETS = Path(__file__).resolve().parents[1] / "assets"
SS = 4  # supersample for smooth edges
TOP, BOTTOM = (34, 38, 52), (16, 18, 28)
RING_R, RING_W = 96, 6
SCALE, CX, CY = 2.3, 128, 124  # headset: 64-unit drawing scaled and centered here
WHITE = (245, 246, 250)


def _hue(i: int, n: int) -> tuple[int, int, int]:
    return tuple(int(v * 255) for v in colorsys.hsv_to_rgb(i / n, 0.85, 1))  # type: ignore[return-value]


def render() -> Image.Image:
    z = 256 * SS
    grad = Image.linear_gradient("L").resize((z, z))
    tile = Image.composite(Image.new("RGBA", (z, z), BOTTOM), Image.new("RGBA", (z, z), TOP), grad)
    mask = Image.new("L", (z, z), 0)
    ImageDraw.Draw(mask).rounded_rectangle([0, 0, z - 1, z - 1], radius=56 * SS, fill=255)
    img = Image.new("RGBA", (z, z), (0, 0, 0, 0))
    img.paste(tile, (0, 0), mask)
    d = ImageDraw.Draw(img)

    c = 128 * SS
    r = RING_R * SS
    d.ellipse([c - r, c - r, c + r, c + r], outline=(255, 255, 255, 40), width=3 * SS)
    n = 120
    for i in range(n):  # hue sweeps clockwise from 12 o'clock
        a0 = i * 360 / n - 90
        d.arc([c - r, c - r, c + r, c + r], a0, a0 + 360 / n + 1, fill=_hue(i, n), width=RING_W * SS)

    k = SCALE * SS

    def P(x, y):
        return (CX * SS + (x - 32) * k, CY * SS + (y - 32) * k)

    def box(a, b, c2, e):
        (x0, y0), (x1, y1) = P(a, b), P(c2, e)
        return [x0, y0, x1, y1]

    def w(v):
        return int(v * k)

    d.arc(box(11, 6, 53, 48), 180, 360, fill=WHITE, width=w(5))  # headband
    for x in (11, 53):
        d.line([P(x, 27), P(x, 34)], fill=WHITE, width=w(5))
    for cup in ((6, 30, 19, 50), (45, 30, 58, 50)):
        d.rounded_rectangle(box(*cup), radius=w(5), fill=WHITE)
    d.arc(box(10, 36, 40, 62), 90, 180, fill=WHITE, width=w(3))  # boom
    d.line([P(25, 60), P(36, 60)], fill=WHITE, width=w(3))
    d.rounded_rectangle(box(35, 55, 45, 63), radius=w(4), fill=WHITE)
    return img.resize((256, 256), Image.LANCZOS)


def svg() -> str:
    n = 72
    segs = []
    for i in range(n):
        a0 = math.radians(i * 360 / n - 90)
        a1 = math.radians((i + 1) * 360 / n - 90 + 1.2)
        x0, y0 = 128 + RING_R * math.cos(a0), 128 + RING_R * math.sin(a0)
        x1, y1 = 128 + RING_R * math.cos(a1), 128 + RING_R * math.sin(a1)
        hexc = "#%02x%02x%02x" % _hue(i, n)
        segs.append(f'    <path d="M{x0:.2f} {y0:.2f} A{RING_R} {RING_R} 0 0 1 {x1:.2f} {y1:.2f}" stroke="{hexc}"/>')
    tx, ty = CX - 32 * SCALE, CY - 32 * SCALE
    return f"""<svg xmlns="http://www.w3.org/2000/svg" width="256" height="256" viewBox="0 0 256 256">
  <defs>
    <linearGradient id="bg" x1="0" y1="0" x2="0" y2="1">
      <stop offset="0" stop-color="rgb{TOP}"/>
      <stop offset="1" stop-color="rgb{BOTTOM}"/>
    </linearGradient>
  </defs>
  <rect width="256" height="256" rx="56" fill="url(#bg)"/>
  <circle cx="128" cy="128" r="{RING_R}" fill="none" stroke="#fff" stroke-opacity="0.16" stroke-width="3"/>
  <!-- rainbow dial ring, like the puck's -->
  <g fill="none" stroke-width="{RING_W}">
{chr(10).join(segs)}
  </g>
  <!-- headset with boom mic -->
  <g transform="translate({tx:.1f} {ty:.1f}) scale({SCALE})" fill="#f5f6fa" stroke="none">
    <path d="M11 27A21 21 0 0 1 53 27" fill="none" stroke="#f5f6fa" stroke-width="5"/>
    <path d="M11 27V34M53 27V34" fill="none" stroke="#f5f6fa" stroke-width="5"/>
    <rect x="6" y="30" width="13" height="20" rx="5"/>
    <rect x="45" y="30" width="13" height="20" rx="5"/>
    <path d="M25 62A15 13 0 0 1 10 49" fill="none" stroke="#f5f6fa" stroke-width="3"/>
    <path d="M25 60H36" fill="none" stroke="#f5f6fa" stroke-width="3"/>
    <rect x="35" y="55" width="10" height="8" rx="4"/>
  </g>
</svg>
"""


if __name__ == "__main__":
    ASSETS.mkdir(exist_ok=True)
    icon = render()
    icon.save(ASSETS / "icon_256.png")
    icon.save(ASSETS / "icon.ico", sizes=[(16, 16), (32, 32), (48, 48), (128, 128), (256, 256)])
    (ASSETS / "icon.svg").write_text(svg())
    print("wrote icon_256.png, icon.ico and icon.svg")
