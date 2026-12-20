"""Live ring effects: a breathing or solid colour that follows the charge state.

Live ring frames are volatile: the puck drops back to its stored ring mode about
2 s after the last frame. NGenuity streams a frame (`44 01` handshake + two `44 02`
packets) about every 40 ms, so a breathing effect is a thread that keeps sending
frames while it is wanted and goes quiet when it is not. Nothing here writes flash.
"""
from __future__ import annotations

import math
import threading
import time
from dataclasses import dataclass
from typing import Callable

from . import device, ring

RGB = tuple[int, int, int]

RED: RGB = (255, 0, 0)
YELLOW: RGB = (255, 170, 0)
GREEN: RGB = (0, 255, 0)

BREATH_PERIOD_S = 3.5
BREATH_FRAME_S = 0.04  # ~25 frames/s, like NGenuity
SOLID_FRAME_S = 1.0  # well inside the ~2 s the puck keeps a live frame
LOW_PERCENT = 20
MID_PERCENT = 50
FULL_PERCENT = 100


@dataclass(frozen=True)
class Effect:
    color: RGB
    breathing: bool


NOTIFY_COLOR: RGB = (0, 145, 255)


@dataclass(frozen=True)
class Pulse:
    """`times` flashes of `color`, each `on_s` lit then `off_s` dark, from `start`."""

    color: RGB
    start: float
    times: int = 3
    on_s: float = 0.25
    off_s: float = 0.25


def pulse_color(pulse: Pulse, t: float) -> RGB | None:
    """Frame colour at time t into the pulse, or None once it is over."""
    cycle = pulse.on_s + pulse.off_s
    if t < 0 or t >= pulse.times * cycle:
        return None
    return pulse.color if (t % cycle) < pulse.on_s else (0, 0, 0)


DARK = Effect((0, 0, 0), breathing=False)  # ring off while the headset is away


def choose(percent: int, charging: bool) -> Effect | None:
    """Ring effect for a charge state, or None when the ring should be left alone.

    While charging: breathing red below 20%, breathing yellow up to 50%, breathing
    green above that, and solid green once the battery reads 100%.
    """
    if not charging:
        return None
    if percent >= FULL_PERCENT:
        return Effect(GREEN, breathing=False)
    if percent < LOW_PERCENT:
        return Effect(RED, breathing=True)
    if percent <= MID_PERCENT:
        return Effect(YELLOW, breathing=True)
    return Effect(GREEN, breathing=True)


def breath_level(t: float, period: float = BREATH_PERIOD_S, floor: float = 0.05) -> float:
    """Brightness 0..1 at time t: a slow sine, squared so the dim end looks even."""
    wave = 0.5 - 0.5 * math.cos(2 * math.pi * t / period)
    return floor + (1 - floor) * wave * wave


def scale(color: RGB, level: float) -> RGB:
    return tuple(max(0, min(255, round(c * level))) for c in color)  # type: ignore[return-value]


def frame_color(effect: Effect, t: float) -> RGB:
    return scale(effect.color, breath_level(t)) if effect.breathing else effect.color


class RingFx:
    """Background thread that streams the wanted effect; `set(None)` stops it."""

    def __init__(
        self,
        open_fn: Callable[[], object] = device.open_vendor,
        send: Callable[[object, RGB], None] = ring.show_volatile_frame,
        clock: Callable[[], float] = time.monotonic,
    ) -> None:
        self._open, self._send, self._clock = open_fn, send, clock
        self._effect: Effect | None = None
        self._pulse: Pulse | None = None
        self._changed = threading.Event()
        self._stop = threading.Event()
        self._thread = threading.Thread(target=self._run, name="hyperx-ringfx", daemon=True)
        self._handle = None
        self._thread.start()

    def set(self, effect: Effect | None) -> None:
        if effect != self._effect:
            self._effect = effect
            self._changed.set()

    def pulse(self, color: RGB = NOTIFY_COLOR, times: int = 3) -> None:
        """Flash the ring over whatever effect is active, then fall back to it."""
        self._pulse = Pulse(color, self._clock(), times)
        self._changed.set()

    def stop(self) -> None:
        self._stop.set()
        self._changed.set()
        self._thread.join(timeout=2)

    def _close(self) -> None:
        if self._handle is not None:
            try:
                self._handle.close()  # type: ignore[attr-defined]
            except OSError:
                pass
            self._handle = None

    def _run(self) -> None:
        t0 = self._clock()
        while not self._stop.is_set():
            effect = self._effect
            pulse = self._pulse
            if pulse is not None:
                color = pulse_color(pulse, self._clock() - pulse.start)
                if color is None:
                    self._pulse = None
                    continue
                try:
                    if self._handle is None:
                        self._handle = self._open()
                    self._send(self._handle, color)
                except (OSError, RuntimeError, TimeoutError, SystemExit):
                    self._close()
                    self._pulse = None
                    continue
                if self._changed.wait(BREATH_FRAME_S):
                    self._changed.clear()
                continue
            if effect is None:
                self._close()
                self._changed.wait()
                self._changed.clear()
                t0 = self._clock()
                continue
            try:
                if self._handle is None:
                    self._handle = self._open()
                self._send(self._handle, frame_color(effect, self._clock() - t0))
            except (OSError, RuntimeError, TimeoutError, SystemExit):
                self._close()  # puck unplugged or busy: retry shortly
                self._stop.wait(2)
                continue
            if self._changed.wait(BREATH_FRAME_S if effect.breathing else SOLID_FRAME_S):
                self._changed.clear()
        self._close()
