"""Render the light-switch app icon to PNG (matches assets/icon.svg).

Pure Pillow so it works without an SVG rasterizer. Run once when the icon changes:
    python tools/make_icon.py
Writes assets/icon_256.png (used for the GUI window icon and the .deb menu icon).
"""
from __future__ import annotations

from pathlib import Path

from PIL import Image, ImageDraw

ASSETS = Path(__file__).resolve().parents[1] / "assets"
OUT = ASSETS / "icon_256.png"
OUT_ICO = ASSETS / "icon.ico"  # for the Windows .exe
SS = 4  # supersample for smooth edges


def _rounded(draw, box, radius, **kw):
    draw.rounded_rectangle([c * SS for c in box], radius=radius * SS, **kw)


def render() -> Image.Image:
    size = 256 * SS
    img = Image.new("RGBA", (size, size), (0, 0, 0, 0))
    d = ImageDraw.Draw(img)

    _rounded(d, (0, 0, 256, 256), 48, fill="#1f2430")
    # warm glow
    glow = Image.new("RGBA", (size, size), (0, 0, 0, 0))
    gd = ImageDraw.Draw(glow)
    gd.ellipse([(128 - 78) * SS, (92 - 78) * SS, (128 + 78) * SS, (92 + 78) * SS],
               fill=(255, 210, 74, 46))
    img.alpha_composite(glow)
    d = ImageDraw.Draw(img)

    _rounded(d, (76, 44, 180, 212), 16, fill="#e8eaf0", outline="#c2c6d2", width=3 * SS)
    for cy in (58, 198):
        d.ellipse([(128 - 4.5) * SS, (cy - 4.5) * SS, (128 + 4.5) * SS, (cy + 4.5) * SS],
                  fill="#b6bac6")
    _rounded(d, (98, 76, 158, 180), 11, fill="#cdd2dd")
    _rounded(d, (102, 80, 154, 128), 9, fill="#ffd24a")   # lit (ON)
    _rounded(d, (102, 128, 154, 176), 9, fill="#f4f6fa")  # off
    d.line([128 * SS, 94 * SS, 128 * SS, 114 * SS], fill="#7a5a00", width=6 * SS)
    d.ellipse([(128 - 10) * SS, (152 - 10) * SS, (128 + 10) * SS, (152 + 10) * SS],
              outline="#9aa0ad", width=6 * SS)

    return img.resize((256, 256), Image.LANCZOS)


if __name__ == "__main__":
    ASSETS.mkdir(exist_ok=True)
    icon = render()
    icon.save(OUT)
    icon.save(OUT_ICO, sizes=[(16, 16), (32, 32), (48, 48), (128, 128), (256, 256)])
    print(f"wrote {OUT} and {OUT_ICO}")
