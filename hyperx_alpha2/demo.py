"""In-memory stand-in for `control`, used by the GUI's --demo mode and tests.

Offers the same calls the GUI makes on `control`, but keeps all state in memory,
so the interface can be tried (or tested) without a puck and without writing
flash.
"""
from __future__ import annotations

import time
from typing import Sequence

from . import buttons, colors, protocol

RGB = colors.RGB

# Factory button colors as decoded from assets/button_colors_default.bin.
FACTORY_BUTTONS: list[RGB] = [
    (0x3C, 0x0A, 0x5A),
    (0x00, 0x1E, 0xC8),
    (0x18, 0xFF, 0xF0),
    (0xC8, 0x14, 0x00),
    (0xF7, 0xAD, 0x00),
    (0x3C, 0xDC, 0x14),
]


class DemoBackend:
    def __init__(self, latency_s: float = 0.15) -> None:
        self.latency_s = latency_s
        self.buttons: list[RGB] = list(FACTORY_BUTTONS)
        self.brightness = 255
        self.ring_mode = protocol.RingMode.RAINBOW
        self.ring_frame: list[RGB] | None = None
        self.ring_preview: list[RGB] | None = None
        self.button_writes = 0

    def _io(self) -> None:
        time.sleep(self.latency_s)

    def is_connected(self) -> bool:
        return True

    def read_button_colors(self) -> list[RGB] | None:
        self._io()
        return list(self.buttons)

    def set_button_colors(self, rgbs: Sequence[RGB]) -> None:
        self._io()
        staged = buttons.staging_bytes_for(list(rgbs))  # same validation as the real path
        self.buttons = [tuple(staged[i:i + 3]) for i in range(0, len(staged), 3)]  # type: ignore[misc]
        self.button_writes += 1

    def set_brightness(self, level: int) -> None:
        self._io()
        protocol.build_brightness(level)  # validate
        self.brightness = level

    def set_ring_color(self, color_or_leds) -> None:
        self._io()
        self.ring_frame = protocol.normalize_ring_colors(color_or_leds)
        self.ring_mode = protocol.RingMode.STORED

    def set_ring_color_volatile(self, color_or_leds) -> None:
        self._io()
        self.ring_preview = protocol.normalize_ring_colors(color_or_leds)

    def set_ring_rainbow(self, period: int = 0) -> None:
        self._io()
        protocol.build_set_ring_mode(protocol.RingMode.RAINBOW, period)  # validate
        self.ring_mode = protocol.RingMode.RAINBOW

    def read_stored_ring_color(self) -> list[RGB] | None:
        self._io()
        return list(self.ring_frame) if self.ring_frame else None
