"""Color helpers shared by the GUI: hex conversion and per-button brightness.

The puck has no per-button brightness setting; a button only stores one RGB
triplet. The GUI splits that triplet into a *base* color (scaled so its brightest
channel is 255) and a *level* (0..100 %), and composes them back when writing.
That is the HSV "value" channel, so changing brightness never shifts the hue.
"""
from __future__ import annotations

import re

RGB = tuple[int, int, int]

# Pure (0,0,0) is skipped by the button firmware gate, so "off" is stored as this.
OFF_TRIPLET: RGB = (1, 1, 1)
WHITE: RGB = (255, 255, 255)

_HEX_RE = re.compile(r"#?([0-9a-fA-F]{6})")


def to_hex(rgb: RGB) -> str:
    return "#%02x%02x%02x" % tuple(rgb)


def from_hex(text: str) -> RGB:
    """Parse `#RRGGBB` / `RRGGBB` (also Quasar's `rgb(r,g,b)` form)."""
    text = text.strip()
    m = _HEX_RE.fullmatch(text)
    if m:
        raw = int(m.group(1), 16)
        return ((raw >> 16) & 0xFF, (raw >> 8) & 0xFF, raw & 0xFF)
    m = re.fullmatch(r"rgba?\((\d+),\s*(\d+),\s*(\d+)(?:,\s*[\d.]+)?\)", text)
    if m:
        rgb = tuple(int(v) for v in m.groups())
        if all(0 <= v <= 255 for v in rgb):
            return rgb  # type: ignore[return-value]
    raise ValueError(f"not a color: {text!r}")


def is_off(rgb: RGB) -> bool:
    """True for a dark button: black or the near-black off triplet."""
    return max(rgb) <= max(OFF_TRIPLET)


def split(rgb: RGB) -> tuple[RGB, int]:
    """Split a stored color into (base color at full brightness, level 0..100).

    A dark button has no recoverable hue, so it comes back as white at level 0.
    """
    if is_off(rgb):
        return WHITE, 0
    peak = max(rgb)
    base = tuple(min(255, round(c * 255 / peak)) for c in rgb)
    level = max(1, round(peak * 100 / 255))
    return base, level  # type: ignore[return-value]


def compose(base: RGB, level: int, enabled: bool = True) -> RGB:
    """The triplet to store for a base color shown at `level` percent."""
    if not 0 <= level <= 100:
        raise ValueError(f"level must be 0..100, got {level}")
    if not enabled or level == 0:
        return OFF_TRIPLET
    rgb = tuple(round(c * level / 100) for c in base)
    if is_off(rgb):  # too dim to show any hue: store the off triplet
        return OFF_TRIPLET
    return rgb  # type: ignore[return-value]
