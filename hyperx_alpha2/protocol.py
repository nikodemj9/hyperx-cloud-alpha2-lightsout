"""Byte-builder functions for the HyperX Cloud Alpha 2 puck vendor HID protocol.

All commands are 64-byte HID output reports on interface 2 (usage page 0xFF13).
The first byte is the Report ID; the remaining 63 bytes are command-specific.

Protocol reverse-engineered from USB captures of the official vendor app.
"""
from __future__ import annotations

from enum import IntEnum
from typing import Sequence

REPORT_LEN = 64
LIGHTING_REPORT_ID = 0x44

# Number of LEDs the first ring-set frame packet addresses (bytes 4..63 = 20 RGB slots).
# The puck actually has 21 ring LEDs total: LEDs 0..19 in packet 0, LED 20 in packet 1.
RING_LED_COUNT = 20
RING_TOTAL_LEDS = 21

RGB = tuple[int, int, int]


class RingMode(IntEnum):
    """Idle ring modes stored in settings flash (0x1F001)."""

    HOLD = 0      # Draw nothing; ring keeps whatever was last written
    RAINBOW = 3   # Factory default: rotating palette wave
    STORED = 6    # Play animation stored in flash at 0x17C00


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


def _validate_rgb(color: RGB) -> RGB:
    """Validate an RGB triplet has three integers in 0..255."""
    if len(color) != 3:
        raise ValueError(f"RGB must have 3 components, got {color!r}")
    r, g, b = color
    for v in (r, g, b):
        if not 0 <= v <= 255:
            raise ValueError(f"RGB component out of range: {color!r}")
    return (r, g, b)


def normalize_ring_colors(color_or_leds: RGB | Sequence[RGB]) -> list[RGB]:
    """Expand a single RGB or validate a 21-LED sequence into 21 RGB triplets."""
    if (
        isinstance(color_or_leds, tuple)
        and len(color_or_leds) == 3
        and all(isinstance(v, int) for v in color_or_leds)
    ):
        return [_validate_rgb(color_or_leds)] * RING_TOTAL_LEDS
    leds = list(color_or_leds)  # type: ignore[arg-type]
    if len(leds) != RING_TOTAL_LEDS:
        raise ValueError(f"expected 1 RGB or {RING_TOTAL_LEDS} LEDs, got {len(leds)}")
    return [_validate_rgb(c) for c in leds]


def build_ring_set_all(color: RGB, led_count: int = RING_LED_COUNT) -> bytes:
    """`44 02 00 00 [R G B]*N 00...` — set all ring LEDs to a single RGB color.

    With color=(0, 0, 0) this is the **all-off command** observed verbatim in
    NGenuity's baseline-idle init sweep. The exact zero payload is what we ship.
    """
    r, g, b = _validate_rgb(color)
    header = bytes([LIGHTING_REPORT_ID, 0x02, 0x00, 0x00])
    body = bytes([r, g, b]) * led_count
    return _pad(header + body)


def build_ring_set_single(color: RGB) -> bytes:
    """`44 02 01 00 [R G B] 00...` — set the 21st ring LED (packet 1).

    NGenuity sends this alongside the ring-set-all command on every color change.
    Kept here for golden-test coverage and volatile live-frame previews.
    """
    r, g, b = _validate_rgb(color)
    header = bytes([LIGHTING_REPORT_ID, 0x02, 0x01, 0x00])
    return _pad(header + bytes([r, g, b]))


def build_ring_flash_open(frame_count: int = 1, packet_count: int = 2) -> bytes:
    """`44 03 NF CL CH 01 00...` — open a raw flash-write session for ring frames."""
    if not 1 <= frame_count <= 0xFF:
        raise ValueError(f"frame_count out of range: {frame_count}")
    if not 1 <= packet_count <= 0xFFFF:
        raise ValueError(f"packet_count out of range: {packet_count}")
    lo = packet_count & 0xFF
    hi = (packet_count >> 8) & 0xFF
    return _pad(bytes([LIGHTING_REPORT_ID, 0x03, frame_count, lo, hi, 0x01]))


def build_ring_flash_packet(packet_index: int, leds: Sequence[RGB]) -> bytes:
    """`44 04 IL IH [R G B]*N 00...` — one 64-byte ring animation flash upload packet."""
    # Pages >= 0x1D0 would touch the settings sector at 0x1F000 (ring mode, and
    # button colors on page 0x1D4) and, further up, the firmware signature at 0x1FC00.
    if not 0 <= packet_index < 0x1D0:
        raise ValueError(f"packet_index out of safe range (0..0x1CF): {packet_index:#x}")
    if not 1 <= len(leds) <= RING_LED_COUNT:
        raise ValueError(f"packet takes 1..{RING_LED_COUNT} LEDs, got {len(leds)}")
    lo = packet_index & 0xFF
    hi = (packet_index >> 8) & 0xFF
    body = bytearray()
    for c in leds:
        r, g, b = _validate_rgb(c)
        body.extend((r, g, b))
    return _pad(bytes([LIGHTING_REPORT_ID, 0x04, lo, hi]) + bytes(body))


def build_read_stored_animation_header() -> bytes:
    """`44 05 00...` — read the stored ring animation header (reply `45 05 b1 b2`)."""
    return _pad(bytes([LIGHTING_REPORT_ID, 0x05]))


def build_set_ring_mode(mode: int | RingMode, period: int = 0) -> bytes:
    """`42 02 01 00 MM PL PH 00...` — set persistent idle ring mode and optional period.

    Always writes the settings flash sector (0x1F000). period=0 keeps the existing
    effect period.
    """
    mode_val = int(mode)
    if not 0 <= mode_val <= 0xFF:
        raise ValueError(f"mode out of range: {mode_val}")
    if not 0 <= period <= 0xFFFF:
        raise ValueError(f"period out of range: {period}")
    pl = period & 0xFF
    ph = (period >> 8) & 0xFF
    return _pad(bytes([0x42, 0x02, 0x01, 0x00, mode_val, pl, ph]))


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
