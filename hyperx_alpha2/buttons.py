"""App-mode button-LED control — shared core for the CLI tool and the GUI.

The mechanism (no ISP bootloader needed) was reverse-engineered from the vendor
firmware. The official app's button-color path runs entirely in app mode over
iface 2 as a three-report sequence:

  1. 0x44 03 01 01 00 02 00 00   open a staging session (report[5]==2 required)
  2. 0x44 04 00 00 <18 bytes>    stage 6 x (R,G,B)
  3. 0x42 02 02 00 06            commit -> live buffer + flash persist (FUN_0000a628)

The commit does ERASE+PROGRAM, so it is REVERSIBLE via a saved page image.

THE GATE: the commit only updates a button whose staged triplet DIFFERS from a
3-byte reference at SRAM 0x200008c4, which is 0 at boot. So pure (0,0,0) is
compared-equal and SKIPPED. Use (1,1,1) for a visually-off button.
"""
from __future__ import annotations

import time

from . import device, flash

BUTTON_COUNT = 6
OFF_TRIPLET = (1, 1, 1)  # near-black; passes the firmware memcmp gate

# The three reports (color bytes filled in per-command).
MSG_OPEN = bytes([0x44, 0x03, 0x01, 0x01, 0x00, 0x02, 0x00, 0x00])
MSG_STAGE_PREFIX = bytes([0x44, 0x04, 0x00, 0x00])      # + 18 color bytes
MSG_COMMIT = bytes([0x42, 0x02, 0x02, 0x00, 0x06])

RGB = tuple[int, int, int]


def _pad(payload: bytes) -> bytes:
    if len(payload) > 64:
        raise ValueError("payload exceeds 64 bytes")
    return payload + b"\x00" * (64 - len(payload))


def staging_bytes_off(near_black: bool = True) -> bytes:
    """18 bytes = 6 x (R,G,B). near_black=(1,1,1) passes the gate; (0,0,0) may not."""
    triplet = bytes(OFF_TRIPLET) if near_black else bytes([0, 0, 0])
    return triplet * BUTTON_COUNT


def staging_bytes_from_page(page: bytes) -> bytes:
    """Build the 6 x (R,G,B) staging payload that reproduces a flash page's records.

    Flash record byte order is (B, R, G, _); staging order is (R, G, B).
    """
    out = bytearray()
    for offset in flash.button_color_record_offsets():
        raw = page[offset:offset + flash.BUTTON_COLOR_RECORD_SIZE]
        out += bytes([raw[1], raw[2], raw[0]])
    return bytes(out)


def staging_bytes_set_one(index: int, rgb: RGB) -> bytes:
    """Stage zeros for every button (gate skips them -> unchanged) and rgb for one."""
    if not 0 <= index < BUTTON_COUNT:
        raise ValueError(f"button index must be 0..{BUTTON_COUNT - 1}")
    staging = bytearray(b"\x00" * (BUTTON_COUNT * 3))
    staging[index * 3: index * 3 + 3] = bytes(_validated(rgb))
    return bytes(staging)


def staging_bytes_set_all(rgb: RGB) -> bytes:
    return bytes(_validated(rgb)) * BUTTON_COUNT


def staging_bytes_for(colors: list[RGB]) -> bytes:
    """Stage all six buttons at once. Pure black becomes OFF_TRIPLET (gate)."""
    if len(colors) != BUTTON_COUNT:
        raise ValueError(f"expected {BUTTON_COUNT} colors, got {len(colors)}")
    out = bytearray()
    for rgb in colors:
        rgb = tuple(_validated(rgb))
        out += bytes(OFF_TRIPLET if rgb == (0, 0, 0) else rgb)
    return bytes(out)


def _validated(rgb: RGB) -> RGB:
    if len(rgb) != 3 or not all(0 <= c <= 255 for c in rgb):
        raise ValueError(f"RGB must be three values 0..255, got {rgb!r}")
    return rgb


def build_sequence(color_bytes: bytes) -> list[bytes]:
    if len(color_bytes) != BUTTON_COUNT * 3:
        raise ValueError(f"expected {BUTTON_COUNT * 3} color bytes, got {len(color_bytes)}")
    return [
        _pad(MSG_OPEN),
        _pad(MSG_STAGE_PREFIX + color_bytes),
        _pad(MSG_COMMIT),
    ]


def read_colors(h) -> list[RGB] | None:
    """Read the 6 live button colors (decoded RGB), or None if no flash response."""
    page = flash.read_page(h, flash.BUTTON_COLOR_PAGE)
    if page is None:
        return None
    full = b"\x00" * 4 + page
    return [rec.rgb for rec in flash.decode_button_color_records(full)]


def write_sequence(h, reports: list[bytes]) -> None:
    """Send a built button sequence (30 ms spacing matches the captured cadence)."""
    for r in reports:
        device.send_report(h, r, sleep_after_ms=30)
    time.sleep(0.3)
