"""Byte-builder functions for the HyperX Cloud Alpha 2 puck vendor HID protocol.

All commands are 64-byte HID output reports on interface 2 (usage page 0xFF13).
The first byte is the Report ID; the remaining 63 bytes are command-specific.

Protocol reverse-engineered from USB captures of the official vendor app.
"""
from __future__ import annotations

REPORT_LEN = 64
LIGHTING_REPORT_ID = 0x44

# Number of LEDs the ring-set frame addresses. Confirmed from captured red/green/blue
# frames: NGenuity packs 20 triplets (bytes 4..63 = 60 bytes / 3 = 20 RGB slots).
# Whether all 20 are physical LEDs or some are slack doesn't matter — we mirror
# NGenuity's framing.
RING_LED_COUNT = 20

RGB = tuple[int, int, int]


def _pad(payload: bytes) -> bytes:
    """Pad/truncate to exactly REPORT_LEN bytes."""
    if len(payload) > REPORT_LEN:
        raise ValueError(f"payload {len(payload)}B exceeds report size {REPORT_LEN}B")
    return payload + b"\x00" * (REPORT_LEN - len(payload))


def build_lighting_handshake() -> bytes:
    """`44 01 02 00 00...` — the lighting-session open command NGenuity sends first.

    Not strictly required (the FW updater skips it), but harmless and matches the
    captured byte sequence verbatim.
    """
    return _pad(bytes([LIGHTING_REPORT_ID, 0x01, 0x02, 0x00]))


def build_ring_set_all(color: RGB, led_count: int = RING_LED_COUNT) -> bytes:
    """`44 02 00 00 [R G B]*N 00...` — set all ring LEDs to a single RGB color.

    With color=(0, 0, 0) this is the **all-off command** observed verbatim in
    NGenuity's baseline-idle init sweep. The exact zero payload is what we ship.
    """
    r, g, b = color
    for v in (r, g, b):
        if not 0 <= v <= 255:
            raise ValueError(f"RGB component out of range: {color}")
    header = bytes([LIGHTING_REPORT_ID, 0x02, 0x00, 0x00])
    body = bytes([r, g, b]) * led_count
    return _pad(header + body)


def build_ring_set_single(color: RGB) -> bytes:
    """`44 02 01 00 [R G B] 00...` — set the first ring LED only.

    NGenuity sends this alongside the ring-set-all command on every color change.
    Kept here for golden-test coverage and future per-LED experiments.
    """
    r, g, b = color
    header = bytes([LIGHTING_REPORT_ID, 0x02, 0x01, 0x00])
    return _pad(header + bytes([r, g, b]))


def build_buttons_unknown_init() -> bytes:
    """`44 03 01 01 00 02 00 00...` — the once-only init NGenuity sends for what
    we suspect is the buttons zone (zone=01, idx=01, mode=0x02).

    UNTESTED hypothesis. Provided so the Phase 3 dry-run can fire it and watch
    whether the 4 button LEDs respond.
    """
    return _pad(bytes([LIGHTING_REPORT_ID, 0x03, 0x01, 0x01, 0x00, 0x02, 0x00, 0x00]))


def build_brightness(level: int) -> bytes:
    """`40 01 00 00 [level] 00 ...` — set LED brightness.

    Captured from the vendor app at brightness=0 (the slider's bottom). The
    command is **persistent** in firmware: write it once and the ring stays dark
    even after the host app is closed. No streaming required.

    level=0 → off, level=255 → max brightness.
    """
    if not 0 <= level <= 255:
        raise ValueError("brightness must be 0..255")
    return _pad(bytes([0x40, 0x01, 0x00, 0x00, level]))


def build_full_init() -> list[bytes]:
    """The six one-shot init commands NGenuity sends at startup, in capture order.

    Captured from the vendor app's startup. One of these is almost certainly the
    "host claims lighting control, stop firmware animation" command — we send
    all six so we don't have to guess which.
    """
    return [
        _pad(bytes([0x10, 0x01, 0x00, 0x00])),                     # frame 43
        _pad(bytes([0x52, 0x01, 0x00, 0x00])),                     # frame 49
        _pad(bytes([0x40, 0x01, 0x00, 0x00, 0xFF, 0x00, 0x00])),   # frame 125 — brightness max
        _pad(bytes([0x20, 0x05, 0x00, 0x00])),                     # frame 161
        _pad(bytes([0x22, 0x07, 0x00, 0x00])),                     # frame 165
        _pad(bytes([0x42, 0x02, 0x02, 0x00, 0x06, 0x00, 0x00])),   # frame 177
    ]
