"""GUI-independent editing model for the six button LEDs.

Holds what the puck has (`saved`) and what the user is editing (`pending`), so
the GUI can show unsaved changes and write all six buttons in one flash commit.
"""
from __future__ import annotations

from dataclasses import dataclass, replace
from typing import Iterable, Sequence

from . import colors

RGB = colors.RGB
BUTTON_COUNT = 6


@dataclass(frozen=True)
class ButtonState:
    base: RGB = colors.WHITE   # hue/saturation at full brightness
    level: int = 100           # brightness 0..100 %
    enabled: bool = True
    # Exact triplet read from the puck; kept until the state is edited so an
    # untouched button is written back unchanged (level is rounded to 1 %).
    raw: RGB | None = None

    @property
    def rgb(self) -> RGB:
        """The triplet the puck stores for this state."""
        if not self.enabled:
            return colors.OFF_TRIPLET
        if self.raw is not None:
            return self.raw
        return colors.compose(self.base, self.level)

    @classmethod
    def from_rgb(cls, rgb: RGB, remembered: "ButtonState | None" = None) -> "ButtonState":
        """Decode a stored triplet. A dark button keeps the hue and brightness of
        `remembered` (what it showed before it was switched off), if given."""
        if colors.is_off(rgb):
            if remembered is None:
                return cls(enabled=False)
            return cls(base=remembered.base, level=remembered.level, enabled=False)
        base, level = colors.split(rgb)
        return cls(base=base, level=level, enabled=True, raw=tuple(rgb))


class ButtonEditor:
    def __init__(self) -> None:
        self.saved: list[ButtonState] = [ButtonState()] * BUTTON_COUNT
        self.pending: list[ButtonState] = list(self.saved)
        self.selected: set[int] = {0}
        self.clipboard: ButtonState | None = None

    # ---- loading ----
    def load(self, rgbs: Sequence[RGB], remembered: Sequence[ButtonState | None] = ()) -> None:
        """Replace saved and pending state with colors read from the puck."""
        if len(rgbs) != BUTTON_COUNT:
            raise ValueError(f"expected {BUTTON_COUNT} colors, got {len(rgbs)}")
        known = list(remembered) + [None] * BUTTON_COUNT
        self.saved = [ButtonState.from_rgb(rgb, known[i]) for i, rgb in enumerate(rgbs)]
        self.pending = list(self.saved)

    def mark_saved(self) -> None:
        self.saved = list(self.pending)

    def revert(self) -> None:
        self.pending = list(self.saved)

    # ---- selection ----
    def select(self, index: int, *, add: bool = False) -> None:
        self._check(index)
        if not add:
            self.selected = {index}
        elif index in self.selected and len(self.selected) > 1:
            self.selected.discard(index)
        else:
            self.selected.add(index)

    def select_all(self) -> None:
        self.selected = set(range(BUTTON_COUNT))

    @property
    def primary(self) -> int:
        """The selected button whose values the editor panel shows."""
        return min(self.selected)

    # ---- edits (apply to the given indices, default: the selection) ----
    def set_base(self, rgb: RGB, indices: Iterable[int] | None = None) -> None:
        self._update(indices, base=tuple(rgb), enabled=True)

    def set_level(self, level: int, indices: Iterable[int] | None = None) -> None:
        if not 0 <= level <= 100:
            raise ValueError(f"level must be 0..100, got {level}")
        self._update(indices, level=int(level))

    def set_enabled(self, enabled: bool, indices: Iterable[int] | None = None) -> None:
        # Switching on/off keeps the exact color, so off-then-on is a no-op.
        self._update(indices, keep_raw=True, enabled=bool(enabled))

    def all_off(self) -> None:
        self._update(range(BUTTON_COUNT), keep_raw=True, enabled=False)

    def load_pending_rgbs(self, rgbs: Sequence[RGB]) -> None:
        """Stage a full set of colors (e.g. the factory backup) without saving."""
        if len(rgbs) != BUTTON_COUNT:
            raise ValueError(f"expected {BUTTON_COUNT} colors, got {len(rgbs)}")
        self.pending = [ButtonState.from_rgb(rgb, self.pending[i]) for i, rgb in enumerate(rgbs)]

    # ---- copy / paste ----
    def copy(self, index: int) -> None:
        self._check(index)
        self.clipboard = self.pending[index]

    def paste(self, indices: Iterable[int] | None = None) -> None:
        if self.clipboard is None:
            return
        for i in self._targets(indices):
            self.pending[i] = self.clipboard

    # ---- results ----
    def dirty(self) -> list[int]:
        """Buttons whose stored triplet would change on Apply."""
        return [i for i in range(BUTTON_COUNT) if self.pending[i].rgb != self.saved[i].rgb]

    def target_rgbs(self) -> list[RGB]:
        return [s.rgb for s in self.pending]


    # ---- helpers ----
    def _targets(self, indices: Iterable[int] | None) -> list[int]:
        targets = sorted(self.selected if indices is None else set(indices))
        for i in targets:
            self._check(i)
        return targets

    def _update(self, indices: Iterable[int] | None, *, keep_raw: bool = False, **changes) -> None:
        for i in self._targets(indices):
            if not keep_raw:
                changes["raw"] = None
            self.pending[i] = replace(self.pending[i], **changes)

    @staticmethod
    def _check(index: int) -> None:
        if not 0 <= index < BUTTON_COUNT:
            raise ValueError(f"button index must be 0..{BUTTON_COUNT - 1}, got {index}")
