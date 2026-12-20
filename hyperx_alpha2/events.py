"""Headset events reported by the puck on its vendor interface (read-only).

The puck sends unsolicited 64-byte input reports `FB <code> <value> 00...` on
interface 2. Decoded from captures (see `hyperx-alpha2 listen`):

- `FB 0D 01` / `FB 0D 00` — mic muted / live (sent on every mute button press)
- `FB 19 NN`              — volume dial position (observed range 0x0C..0x12)
- `FB 0A 01` / `FB 0A 00` — headset connected / powered off
- `FB 09 01` / `FB 09 00` — charger plugged in / unplugged
- `FB 13 00 PP`           — battery percent PP (0..100), pushed when it changes

Other codes (`0E`, `10`, `17`, `18`, `1A`, `1D`) arrive in a burst when the headset
connects and are not decoded yet. The burst contains no mute or battery value, and
the puck only reports those when they change, so a watcher starts with "unknown".
"""
from __future__ import annotations

import threading
import time
from dataclasses import dataclass
from typing import Callable

from . import device

EVENT_REPORT_ID = 0xFB
CODE_MUTE = 0x0D
CODE_VOLUME = 0x19
CODE_CONNECTED = 0x0A
CODE_CHARGING = 0x09
CODE_BATTERY = 0x13
EVENT_INTERFACE = device.VENDOR_INTERFACE


@dataclass(frozen=True)
class Event:
    code: int
    value: int  # report byte 2
    extra: int = 0  # report byte 3


def parse_event(report: bytes) -> Event | None:
    """Return the Event in a raw input report, or None if it isn't an `FB` event."""
    if len(report) < 3 or report[0] != EVENT_REPORT_ID:
        return None
    return Event(code=report[1], value=report[2], extra=report[3] if len(report) > 3 else 0)


def mute_state(event: Event) -> bool | None:
    """True if muted, False if live, None if the event isn't a mute event."""
    if event.code != CODE_MUTE or event.value not in (0, 1):
        return None
    return event.value == 1


def _flag(event: Event, code: int) -> bool | None:
    if event.code != code or event.value not in (0, 1):
        return None
    return event.value == 1


def connected_state(event: Event) -> bool | None:
    """True if the headset connected, False if it powered off, None if not such an event."""
    return _flag(event, CODE_CONNECTED)


def charging_state(event: Event) -> bool | None:
    """True if the charger was plugged in, False if unplugged, None if not such an event."""
    return _flag(event, CODE_CHARGING)


def battery_percent(event: Event) -> int | None:
    """Battery percent (0..100) from a battery event, else None."""
    if event.code != CODE_BATTERY or not 0 <= event.extra <= 100:
        return None
    return event.extra


class Watcher:
    """Background thread that reports headset events and survives unplugging."""

    def __init__(
        self,
        on_event: Callable[[Event], None],
        *,
        retry_s: float = 2.0,
    ) -> None:
        self._on_event = on_event
        self._retry_s = retry_s
        self._stop = threading.Event()
        self._thread = threading.Thread(target=self._run, name="hyperx-events", daemon=True)

    def start(self) -> None:
        self._thread.start()

    def stop(self) -> None:
        self._stop.set()
        self._thread.join(timeout=2)

    def _handle(self, iface: int, data: bytes) -> None:
        event = parse_event(data)
        if event is not None:
            self._on_event(event)

    def _run(self) -> None:
        while not self._stop.is_set():
            try:
                device.listen_all(
                    self._handle, stop=self._stop.is_set, interfaces=[EVENT_INTERFACE]
                )
            except (OSError, SystemExit):
                pass  # unplugged or not there yet; retry
            self._stop.wait(self._retry_s)
