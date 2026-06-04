"""High-level facade over the puck protocol — one call per user-facing action.

The GUI (and any other front end) talks to this module, not to `device`/`protocol`
/`buttons` directly. Every method opens the vendor interface, does its work, and
closes — so callers never hold a device handle. Button writes persist to flash.
"""
from __future__ import annotations

from . import buttons, device, protocol

RGB = tuple[int, int, int]


def is_connected() -> bool:
    """True if the puck's vendor interface is present."""
    try:
        device.find_vendor_interface()
        return True
    except SystemExit:
        return False


def set_brightness(level: int) -> None:
    """Set persistent ring brightness 0..255 (0 = ring off). One frame, sticks."""
    device.send_sequence([protocol.build_brightness(level)])


def ring_off() -> None:
    set_brightness(0)


def read_button_colors() -> list[RGB] | None:
    """The 6 live button colors as RGB, or None if the puck didn't answer."""
    h = device.open_vendor()
    try:
        return buttons.read_colors(h)
    finally:
        h.close()


def set_button_color(index: int, rgb: RGB) -> None:
    """Set one button (0..5); others keep their color. Writes flash."""
    seq = buttons.build_sequence(buttons.staging_bytes_set_one(index, rgb))
    _commit(seq)


def set_all_buttons(rgb: RGB) -> None:
    """Set every button to one color. Writes flash."""
    seq = buttons.build_sequence(buttons.staging_bytes_set_all(rgb))
    _commit(seq)


def buttons_off() -> None:
    """Darken every button to near-black (1,1,1). Writes flash, reversible."""
    seq = buttons.build_sequence(buttons.staging_bytes_off(near_black=True))
    _commit(seq)


def restore_buttons_from_page(page: bytes) -> None:
    """Restore button colors from a saved 64-byte page-0x1D4 image. Writes flash."""
    seq = buttons.build_sequence(buttons.staging_bytes_from_page(page))
    _commit(seq)


def _commit(seq: list[bytes]) -> None:
    h = device.open_vendor()
    try:
        buttons.write_sequence(h, seq)
    finally:
        h.close()
