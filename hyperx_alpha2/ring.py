"""Persistent and volatile dial-ring LED control over the vendor HID interface.

The puck's built-in ring effect mode byte M is stored in settings flash
(0x1F001):
  - M=3 (RingMode.RAINBOW): factory default rotating palette wave.
  - M=6 (RingMode.STORED): plays the onboard animation stored at flash 0x17C00.

Writing a 1-frame (2-packet: 20 LEDs + 1 LED) animation to 0x17C00 and setting
M=6 persists the ring color across timeouts, reboots, and power cycles without
requiring any host keepalive process.
"""
from __future__ import annotations

from typing import Sequence

from . import device, flash, protocol

TIMEOUT_MS = 500
FLASH_TIMEOUT_MS = 1500


def build_store_packets(color_or_leds: protocol.RGB | Sequence[protocol.RGB]) -> list[bytes]:
    """Build the 3 HID reports that write a 1-frame (21-LED) ring color to flash."""
    leds = protocol.normalize_ring_colors(color_or_leds)
    return [
        protocol.build_ring_flash_open(frame_count=1, packet_count=2),
        protocol.build_ring_flash_packet(0, leds[: protocol.RING_LED_COUNT]),
        protocol.build_ring_flash_packet(1, leds[protocol.RING_LED_COUNT :]),
    ]


def stored_animation_packets(h) -> int | None:
    """Return the stored animation packet count via `44 05`, or None if unset."""
    answer = device.request(
        h,
        protocol.build_read_stored_animation_header(),
        expect_reply=True,
        timeout_ms=TIMEOUT_MS,
    )
    if answer is None or len(answer) < 4:
        raise RuntimeError("incomplete reply to stored animation header query (44 05)")
    if (answer[2], answer[3]) == (0xFF, 0xFF):
        return None
    # Big-endian, unlike the flash-open request: a stored 2-packet frame reads
    # back as `45 05 00 02` on real hardware.
    return (answer[2] << 8) | answer[3]


def store_frame(h, color_or_leds: protocol.RGB | Sequence[protocol.RGB]) -> None:
    """Write a single 21-LED ring frame to flash (0x17C00, erases 1 KB sector first)."""
    open_pkt, pkt0, pkt1 = build_store_packets(color_or_leds)
    device.request(h, open_pkt, expect_reply=False, timeout_ms=TIMEOUT_MS)

    for page_idx, pkt in enumerate((pkt0, pkt1)):
        page_lo, page_hi = page_idx & 0xFF, (page_idx >> 8) & 0xFF
        answer = device.request(
            h,
            pkt,
            expect_reply=True,
            reply_matches=lambda r, lo=page_lo, hi=page_hi: (
                len(r) >= 4 and r[2] == lo and r[3] == hi
            ),
            timeout_ms=FLASH_TIMEOUT_MS,
        )
        if answer is None or len(answer) < 5:
            raise RuntimeError(f"incomplete reply for ring flash packet {page_idx}")
        if answer[4] != 0:
            raise RuntimeError(
                f"ring flash packet {page_idx} refused (status={answer[4]:#04x}); "
                "firmware falls back to rainbow"
            )

    if stored_animation_packets(h) != 2:
        raise RuntimeError("stored ring frame header did not read back as 2 packets")


def set_mode(h, mode: int | protocol.RingMode, period: int = 0) -> None:
    """Set persistent idle ring mode (and optional period) in settings flash 0x1F000."""
    device.request(
        h,
        protocol.build_set_ring_mode(mode, period=period),
        expect_reply=False,
        timeout_ms=FLASH_TIMEOUT_MS,
    )


def set_static_color(h, color_or_leds: protocol.RGB | Sequence[protocol.RGB]) -> None:
    """Store a static ring color in flash and switch idle mode to M=6 (STORED)."""
    store_frame(h, color_or_leds)
    set_mode(h, protocol.RingMode.STORED)


def read_stored_frame(h) -> list[protocol.RGB] | None:
    """Read the stored 21-LED static ring frame from flash, or None if unset."""
    if stored_animation_packets(h) is None:
        return None
    p0 = flash.read_page(h, 0)
    p1 = flash.read_page(h, 1)
    if p0 is None or p1 is None:
        return None
    leds: list[protocol.RGB] = [
        (p0[i * 3], p0[i * 3 + 1], p0[i * 3 + 2])
        for i in range(protocol.RING_LED_COUNT)
    ]
    leds.append((p1[0], p1[1], p1[2]))
    return leds


def show_volatile_frame(h, color_or_leds: protocol.RGB | Sequence[protocol.RGB]) -> None:
    """Send a one-shot volatile live ring frame (reverts after ~2 s idle)."""
    leds = protocol.normalize_ring_colors(color_or_leds)
    p0_body = bytearray()
    for r, g, b in leds[: protocol.RING_LED_COUNT]:
        p0_body.extend((r, g, b))
    p0 = protocol._pad(bytes([protocol.LIGHTING_REPORT_ID, 0x02, 0x00, 0x00]) + bytes(p0_body))
    p1 = protocol.build_ring_set_single(leds[protocol.RING_LED_COUNT])
    for report in (protocol.build_lighting_handshake(), p0, p1):
        device.send_report(h, report)
