"""High-level facade over the puck protocol — one call per user-facing action.

The GUI (and any other front end) talks to this module, not to `device`/`protocol`
/`buttons` directly. Every method opens the vendor interface, does its work, and
closes — so callers never hold a device handle. Button writes persist to flash.
"""
from __future__ import annotations

from typing import Sequence

from . import battery, buttons, connection, device, info, mic, protocol, ring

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


def set_ring_color(color_or_leds: RGB | Sequence[RGB]) -> None:
    """Store a permanent static ring color in flash and activate stored mode (M=6)."""
    h = device.open_vendor()
    try:
        ring.set_static_color(h, color_or_leds)
    finally:
        h.close()


def set_ring_rainbow(period: int = 0) -> None:
    """Restore the factory rainbow wave ring mode (M=3). Writes flash."""
    h = device.open_vendor()
    try:
        ring.set_mode(h, protocol.RingMode.RAINBOW, period=period)
    finally:
        h.close()


def set_ring_color_volatile(color_or_leds: RGB | Sequence[RGB]) -> None:
    """Send a volatile live ring frame (reverts after ~2 s idle)."""
    h = device.open_vendor()
    try:
        ring.show_volatile_frame(h, color_or_leds)
    finally:
        h.close()


def read_stored_ring_color() -> list[RGB] | None:
    """Return the stored 21-LED static ring frame from flash, or None if unset."""
    h = device.open_vendor()
    try:
        return ring.read_stored_frame(h)
    finally:
        h.close()


def read_battery() -> battery.Battery:
    """Headset battery percent and charging flag. TimeoutError if the headset is off."""
    h = device.open_vendor()
    try:
        return battery.read(h)
    finally:
        h.close()


def read_info() -> info.Info:
    """Device identifier string and raw reply. TimeoutError if the puck doesn't answer."""
    h = device.open_vendor()
    try:
        return info.read(h)
    finally:
        h.close()


def read_connected() -> bool:
    """True if the puck reports the headset as connected."""
    h = device.open_vendor()
    try:
        return connection.read(h)
    finally:
        h.close()


def read_mic_muted() -> bool:
    """True if the headset mic is muted. TimeoutError if the headset is off."""
    h = device.open_vendor()
    try:
        return mic.read(h)
    finally:
        h.close()


def set_mic_muted(muted: bool) -> bool:
    """Mute/unmute the headset mic and return the state read back from the headset."""
    h = device.open_vendor()
    try:
        mic.set_muted(h, muted)
        return mic.read(h)
    finally:
        h.close()


def toggle_mic_muted() -> bool:
    """Flip the mic mute state; returns the new state as read back from the headset."""
    h = device.open_vendor()
    try:
        mic.set_muted(h, not mic.read(h))
        return mic.read(h)
    finally:
        h.close()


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


def set_button_colors(colors: Sequence[RGB]) -> None:
    """Set all six buttons in one flash write (index order 0..5)."""
    seq = buttons.build_sequence(buttons.staging_bytes_for(list(colors)))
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
