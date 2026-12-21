"""HyperX Alpha 2 LightsOut — desktop GUI (NiceGUI).

Runs in a native window (pywebview) by default; `--browser` opens it in the
default web browser instead, and `--demo` drives an in-memory fake puck so the
interface can be tried without touching the device.

Button edits are staged in the GUI and written to the puck in one flash commit
when you press Apply. Ring changes apply when you press their buttons (the
color preview is volatile and does not touch flash).
"""
from __future__ import annotations

import argparse
import asyncio
import faulthandler
import json
import logging
import multiprocessing
import os
import signal
import sys
import time
from pathlib import Path
from typing import Any, Callable

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))

from nicegui import app, run, ui  # noqa: E402

from hyperx_alpha2 import colors, control, editor, flash  # noqa: E402
from hyperx_alpha2.demo import DemoBackend  # noqa: E402

log = logging.getLogger("hyperx_alpha2.gui")

APP_NAME = "HyperX Alpha 2 LightsOut"
APP_ID = "hyperx-alpha2-lightsout"

# Physical 2x3 layout: indices 0,1,2 across the top row, 3,4,5 across the bottom.
BUTTON_GRID = [(0, 1, 2), (3, 4, 5)]
BUTTON_NAMES = [
    m.split(" (")[0].removesuffix(" button").replace("-", " ").capitalize()
    for m in flash.BUTTON_COLOR_PHYSICAL_MAP
]

# Full-brightness swatches; per-button brightness is set separately.
PALETTE = [
    "#ff0000", "#ff5a00", "#ffaa00", "#ffff00", "#80ff00", "#00ff40",
    "#00ffb0", "#00e5ff", "#0091ff", "#0020ff", "#5a00ff", "#a000ff",
    "#ff00e0", "#ff2a7f", "#ffd8a0", "#ffffff",
]


def _resource_root() -> Path:
    """Repo root in dev, or the PyInstaller bundle dir (_MEIPASS) when frozen."""
    base = getattr(sys, "_MEIPASS", None)
    return Path(base) if base else Path(__file__).resolve().parents[1]


ORIGINAL_PAGE = _resource_root() / "assets" / "button_colors_default.bin"
ICON = _resource_root() / "assets" / "icon_256.png"


def _config_dir() -> Path:
    if sys.platform == "win32":
        return Path(os.environ.get("APPDATA", Path.home())) / APP_ID
    if sys.platform == "darwin":
        return Path.home() / "Library" / "Application Support" / APP_ID
    return Path(os.environ.get("XDG_CONFIG_HOME", Path.home() / ".config")) / APP_ID


class Settings:
    """Small JSON file for what the puck can't tell us back (hues of dark buttons,
    last ring brightness/color)."""

    def __init__(self, path: Path | None) -> None:
        self.path = path
        self.data: dict[str, Any] = {}
        if path and path.exists():
            try:
                self.data = json.loads(path.read_text())
            except (OSError, ValueError):
                self.data = {}

    def get(self, key: str, default: Any = None) -> Any:
        return self.data.get(key, default)

    def update(self, **values: Any) -> None:
        self.data.update(values)
        if self.path is None:
            return
        try:
            self.path.parent.mkdir(parents=True, exist_ok=True)
            self.path.write_text(json.dumps(self.data, indent=2))
        except OSError:
            pass  # settings are a convenience; never block device control on them

    def remembered_buttons(self) -> list[editor.ButtonState | None]:
        out: list[editor.ButtonState | None] = []
        for entry in self.get("buttons", []):
            try:
                out.append(editor.ButtonState(base=colors.from_hex(entry["base"]),
                                              level=max(0, min(100, int(entry["level"])))))
            except (KeyError, TypeError, ValueError):
                out.append(None)
        return out

    def remember_buttons(self, states: list[editor.ButtonState]) -> None:
        self.update(buttons=[{"base": colors.to_hex(s.base), "level": s.level} for s in states])


class DeviceError(Exception):
    pass


class SharedState:
    """State that outlives a page: the device, the edits, and the device lock."""

    def __init__(self, backend: Any, *, demo: bool, settings: Settings) -> None:
        self.backend = backend
        self.demo = demo
        self.settings = settings
        self.model = editor.ButtonEditor()
        self.lock = asyncio.Lock()
        self.busy = False
        try:
            self.ring_color: colors.RGB = colors.from_hex(settings.get("ring_color", ""))
        except ValueError:
            self.ring_color = (0x00, 0x91, 0xFF)


class LightsOutApp:
    """One page's widgets and handlers.

    A new instance is built for every page load. Widget references must never be
    shared between pages: a page that is requested but never shown (a prefetch,
    a webview startup probe) would otherwise capture every later UI update.
    """

    def __init__(self, shared: SharedState) -> None:
        self.shared = shared
        self.backend = shared.backend
        self.demo = shared.demo
        self.settings = shared.settings
        self.model = shared.model
        self.lock = shared.lock
        self.connected = False
        self._syncing = False
        self.tiles: list[dict[str, Any]] = []

    @property
    def busy(self) -> bool:
        return self.shared.busy

    @busy.setter
    def busy(self, value: bool) -> None:
        self.shared.busy = value

    @property
    def ring_color(self) -> colors.RGB:
        return self.shared.ring_color

    @ring_color.setter
    def ring_color(self, value: colors.RGB) -> None:
        self.shared.ring_color = value

    # ------------------------------------------------------------------ device
    async def _device(self, busy_text: str, fn: Callable, *args: Any) -> Any:
        """Run a blocking device call on a worker thread, one at a time."""
        def call() -> Any:
            try:
                return fn(*args)
            except SystemExit as exc:  # device.open_vendor reports failures this way
                raise DeviceError(str(exc)) from None

        log.info("waiting for device lock: %s", busy_text)
        async with self.lock:
            self.busy = True
            self._set_status(busy_text, "busy")
            self._sync()
            started = time.monotonic()
            log.info("device call start: %s", busy_text)
            try:
                result = await run.io_bound(call)
                log.info("device call done: %s (%.2fs)", busy_text, time.monotonic() - started)
                return result
            except Exception as exc:
                log.exception("device call failed: %s", busy_text)
                self._set_status("Error", "error")
                ui.notify(f"{busy_text.rstrip('…')} failed: {exc}", type="negative",
                          multi_line=True, close_button=True, timeout=0)
                raise DeviceError(str(exc)) from exc
            finally:
                self.busy = False
                self._sync()

    # ----------------------------------------------------------------- actions
    async def refresh(self) -> None:
        if self.model.dirty() and not await self._confirm(
            "Discard unsaved button changes and reload from the puck?"
        ):
            return
        if not self.backend.is_connected():
            self.connected = False
            self._set_status("Puck not found — plug it in, then Reload", "error")
            self._sync()
            return
        self.connected = True
        try:
            rgbs = await self._device("Reading…", self.backend.read_button_colors)
        except DeviceError:
            return
        if rgbs is None:
            self._set_status("Connected (button colors unreadable)", "warn")
            return
        self.model.load(rgbs, self.settings.remembered_buttons())
        self._set_status("Connected", "ok")
        self._sync()

    async def apply_buttons(self) -> None:
        dirty = self.model.dirty()
        if not dirty:
            return
        try:
            await self._device("Writing buttons…", self.backend.set_button_colors,
                               self.model.target_rgbs())
        except DeviceError:
            return
        self.model.mark_saved()
        self.settings.remember_buttons(self.model.pending)
        self._set_status("Connected", "ok")
        ui.notify(f"Saved {len(dirty)} button{'s' if len(dirty) != 1 else ''} to the puck",
                  type="positive")
        self._sync()

    def load_factory(self) -> None:
        if not ORIGINAL_PAGE.exists():
            ui.notify(f"Factory backup not found: {ORIGINAL_PAGE}", type="negative")
            return
        records = flash.decode_button_color_records(ORIGINAL_PAGE.read_bytes())
        self.model.load_pending_rgbs([r.rgb for r in records])
        ui.notify("Factory colors staged — press Apply to write them", type="info")
        self._sync()

    async def set_ring_brightness(self, percent: int) -> None:
        level = round(percent * 255 / 100)
        try:
            await self._device("Setting ring brightness…", self.backend.set_brightness, level)
        except DeviceError:
            return
        self.settings.update(ring_brightness=percent)
        self._set_status(f"Ring brightness {percent}%", "ok")

    async def ring_off(self) -> None:
        self.ring_slider.value = 0  # triggers no device write; we do it explicitly
        await self.set_ring_brightness(0)

    async def preview_ring(self) -> None:
        if not self.ring_preview.value or self.ring_mode.value != "static":
            return
        try:
            await self._device("Previewing ring…", self.backend.set_ring_color_volatile,
                               self.ring_color)
        except DeviceError:
            return
        self._set_status("Ring preview (reverts in ~2 s)", "ok")

    async def save_ring_color(self) -> None:
        try:
            await self._device("Saving ring color…", self.backend.set_ring_color, self.ring_color)
        except DeviceError:
            return
        self.settings.update(ring_color=colors.to_hex(self.ring_color), ring_mode="static")
        ui.notify(f"Ring color {colors.to_hex(self.ring_color)} saved to the puck", type="positive")
        self._set_status("Connected", "ok")

    async def apply_rainbow(self) -> None:
        period = int(self.rainbow_period.value or 0)
        try:
            await self._device("Restoring rainbow…", self.backend.set_ring_rainbow, period)
        except DeviceError:
            return
        self.settings.update(ring_mode="rainbow")
        ui.notify("Ring set to the factory rainbow wave", type="positive")
        self._set_status("Connected", "ok")

    async def _confirm(self, question: str) -> bool:
        with ui.dialog() as dialog, ui.card():
            ui.label(question)
            with ui.row().classes("w-full justify-end"):
                ui.button("Cancel", on_click=lambda: dialog.submit(False)).props("flat")
                ui.button("Discard", on_click=lambda: dialog.submit(True)).props("color=negative")
        result = await dialog
        dialog.delete()
        return bool(result)

    # ------------------------------------------------------- edit handlers
    def _edit(self, fn: Callable, *args: Any, **kwargs: Any) -> None:
        if self._syncing:
            return
        fn(*args, **kwargs)
        self._sync()

    def on_tile_click(self, index: int, event: Any) -> None:
        args = event.args or {}
        add = bool(args.get("shiftKey") or args.get("ctrlKey") or args.get("metaKey"))
        self.model.select(index, add=add)
        self._sync()

    def on_picker(self, event: Any) -> None:
        value = event.args
        if isinstance(value, dict):
            value = value.get("value")
        try:
            rgb = colors.from_hex(str(value))
        except ValueError:
            return
        self._edit(self.model.set_base, rgb)

    def on_hex(self, text: str) -> None:
        try:
            rgb = colors.from_hex(text or "")
        except ValueError:
            return
        if rgb != self.model.pending[self.model.primary].base:
            self._edit(self.model.set_base, rgb)

    def on_ring_picker(self, event: Any) -> None:
        value = event.args.get("value") if isinstance(event.args, dict) else event.args
        try:
            self.ring_color = colors.from_hex(str(value))
        except ValueError:
            return
        self._sync_ring()

    async def on_ring_hex(self, text: str) -> None:
        try:
            rgb = colors.from_hex(text or "")
        except ValueError:
            return
        if rgb != self.ring_color:
            self.ring_color = rgb
            self._sync_ring()
            await self.preview_ring()

    async def on_ring_palette(self, hex_color: str) -> None:
        self.ring_color = colors.from_hex(hex_color)
        self._sync_ring()
        await self.preview_ring()

    # ------------------------------------------------------------- building
    def build(self) -> None:
        ui.colors(primary="#e11d48")
        ui.add_css("""
            .swatch { height: 64px; border-radius: 10px; border: 1px solid rgba(255,255,255,.15);
                      display: flex; align-items: center; justify-content: center;
                      font-weight: 600; letter-spacing: .05em; }
            .tile { transition: box-shadow .15s, outline-color .15s; outline: 2px solid transparent; }
            .tile.selected { outline-color: var(--q-primary); }
            .palette-chip { width: 26px; height: 26px; border-radius: 6px; cursor: pointer;
                            border: 1px solid rgba(255,255,255,.25); }
            .palette-chip:hover { transform: scale(1.12); }
            q-color, .q-color-picker { box-shadow: none; }
        """)
        ui.dark_mode(True)

        with ui.header().classes("items-center justify-between bg-zinc-900 px-6 py-3"):
            with ui.row().classes("items-center gap-3"):
                ui.icon("headset").classes("text-2xl")
                ui.label(APP_NAME).classes("text-lg font-semibold")
                if self.demo:
                    ui.badge("DEMO — no device", color="amber").props("text-color=black")
            with ui.row().classes("items-center gap-3"):
                self.status_spinner = ui.spinner(size="sm").classes("hidden")
                self.status_label = ui.label("…").classes("text-sm text-zinc-400")
                ui.button("Reload", icon="refresh", on_click=self.refresh).props("flat dense")

        with ui.row().classes("w-full p-4 gap-4 items-start no-wrap"):
            with ui.column().classes("grow gap-4 min-w-0"):
                self._build_buttons_card()
                self._build_ring_card()
            with ui.column().classes("w-[340px] shrink-0 gap-4"):
                self._build_editor_card()

        self._sync()
        self._sync_ring()
        ui.timer(0.1, self.refresh, once=True)

    def _build_buttons_card(self) -> None:
        with ui.card().classes("w-full"):
            with ui.row().classes("w-full items-center justify-between"):
                ui.label("Button LEDs").classes("text-base font-semibold")
                ui.label("Click to select · Shift/Ctrl-click to select several").classes(
                    "text-xs text-zinc-400")
            self.tiles = [dict() for _ in range(editor.BUTTON_COUNT)]
            with ui.grid(columns=3).classes("w-full gap-3"):
                for row in BUTTON_GRID:
                    for idx in row:
                        self._build_tile(idx)

            with ui.row().classes("w-full items-center gap-2 pt-2"):
                ui.button("Select all", icon="select_all",
                          on_click=lambda: self._edit(self.model.select_all)).props("flat dense")
                ui.button("All off", icon="power_settings_new",
                          on_click=lambda: self._edit(self.model.all_off)).props("flat dense")
                ui.button("Factory colors", icon="restart_alt",
                          on_click=self.load_factory).props("flat dense")
                ui.space()
                self.dirty_label = ui.label("").classes("text-sm text-amber-400")
                self.revert_btn = ui.button("Revert", icon="undo",
                                            on_click=lambda: self._edit(self.model.revert)).props("flat")
                self.apply_btn = ui.button("Apply to puck", icon="save", on_click=self.apply_buttons)

    def _build_tile(self, idx: int) -> None:
        refs: dict[str, Any] = {}
        card = ui.card().classes("tile cursor-pointer p-3 gap-2").on(
            "click", lambda e, i=idx: self.on_tile_click(i, e),
            args=["shiftKey", "ctrlKey", "metaKey"])
        with card:
            with ui.row().classes("w-full items-center justify-between no-wrap"):
                ui.label(BUTTON_NAMES[idx]).classes("text-sm font-medium")
                refs["dirty"] = ui.badge("unsaved", color="amber").props("text-color=black")
            refs["swatch"] = ui.element("div").classes("swatch w-full")
            with refs["swatch"]:
                refs["swatch_text"] = ui.label("")
            with ui.row().classes("w-full items-center no-wrap gap-1"):
                refs["switch"] = ui.switch(
                    on_change=lambda e, i=idx: self._edit(self.model.set_enabled, e.value, [i])
                ).props("dense").on("click.stop", lambda: None)
                ui.icon("brightness_6").classes("text-zinc-400")
                refs["slider"] = ui.slider(
                    min=0, max=100, step=1,
                    on_change=lambda e, i=idx: self._edit(self.model.set_level, int(e.value), [i]),
                ).props("dense label").classes("grow").on("click.stop", lambda: None)
            with ui.row().classes("w-full justify-end gap-0"):
                with ui.button(icon="content_copy").props("flat dense round size=sm").on(
                        "click.stop", lambda i=idx: self._copy(i)):
                    ui.tooltip("Copy color and brightness")
                refs["paste"] = ui.button(icon="content_paste").props(
                    "flat dense round size=sm").on("click.stop", lambda i=idx: self._paste([i]))
                with refs["paste"]:
                    ui.tooltip("Paste here")
        refs["card"] = card
        self.tiles[idx] = refs

    def _copy(self, index: int) -> None:
        self.model.copy(index)
        ui.notify(f"Copied {BUTTON_NAMES[index]}", type="info", timeout=1200)
        self._sync()

    def _paste(self, indices: list[int] | None) -> None:
        self._edit(self.model.paste, indices)

    def _build_editor_card(self) -> None:
        with ui.card().classes("w-full gap-3"):
            self.editor_title = ui.label("").classes("text-base font-semibold")
            self.picker = ui.element("q-color").props(
                'no-header-tabs no-footer default-view=spectrum format-model=hex '
                'style="max-width: 100%; width: 100%"'
            ).on("update:model-value", self.on_picker, throttle=0.08)
            with ui.row().classes("w-full items-center no-wrap gap-2"):
                self.hex_input = ui.input("Hex", on_change=lambda e: self.on_hex(e.value)).props(
                    "dense outlined").classes("w-32")
                self.paste_sel_btn = ui.button("Paste to selected", icon="content_paste",
                                               on_click=lambda: self._paste(None)).props("flat dense")
            with ui.row().classes("gap-1"):
                for hex_color in PALETTE:
                    ui.element("div").classes("palette-chip").style(
                        f"background-color: {hex_color}").on(
                        "click", lambda h=hex_color: self._edit(self.model.set_base, colors.from_hex(h)))
            with ui.row().classes("w-full items-center no-wrap gap-2"):
                ui.label("Brightness").classes("text-sm w-20")
                self.level_slider = ui.slider(
                    min=0, max=100, step=1,
                    on_change=lambda e: self._edit(self.model.set_level, int(e.value)),
                ).props("label").classes("grow")
            self.enabled_switch = ui.switch(
                "Lit", on_change=lambda e: self._edit(self.model.set_enabled, e.value))

    def _build_ring_card(self) -> None:
        with ui.card().classes("w-full gap-3"):
            ui.label("Dial ring").classes("text-base font-semibold")
            with ui.row().classes("w-full items-center no-wrap gap-2"):
                ui.label("Brightness").classes("text-sm w-20")
                self.ring_slider = ui.slider(
                    min=0, max=100, step=1, value=int(self.settings.get("ring_brightness", 100)),
                ).props("label label-always").classes("grow")
                self.ring_slider.on("change", lambda e: self.set_ring_brightness(int(e.args)))
                with ui.button(icon="power_settings_new", on_click=self.ring_off).props(
                        "flat dense round"):
                    ui.tooltip("Ring off (brightness 0)")
            ui.label("Global LED brightness; applied when you release the slider.").classes(
                "text-xs text-zinc-400 -mt-2")

            self.ring_mode = ui.toggle(
                {"static": "Static color", "rainbow": "Rainbow"},
                value=self.settings.get("ring_mode", "static"),
                on_change=lambda: self._sync_ring(),
            )

            with ui.row().classes("w-full gap-4 no-wrap items-start") as self.ring_static_box:
                self.ring_picker = ui.element("q-color").props(
                    'no-header-tabs no-footer default-view=spectrum format-model=hex'
                ).classes("w-[300px] shrink-0").on(
                    "update:model-value", self.on_ring_picker, throttle=0.08).on(
                    "change", lambda: self.preview_ring())
                ring_controls = ui.column().classes("grow gap-3")
            with ring_controls:
                with ui.row().classes("gap-1"):
                    for hex_color in PALETTE:
                        ui.element("div").classes("palette-chip").style(
                            f"background-color: {hex_color}").on(
                            "click", lambda h=hex_color: self.on_ring_palette(h))
                with ui.row().classes("w-full items-center no-wrap gap-2"):
                    self.ring_hex = ui.input("Hex", on_change=lambda e: self.on_ring_hex(e.value)).props(
                        "dense outlined").classes("w-32")
                    self.ring_preview = ui.checkbox("Live preview", value=True)
                self.ring_save_btn = ui.button("Save color to puck", icon="save",
                                               on_click=self.save_ring_color)
                ui.label("Saving writes the color to flash and keeps it across reboots; "
                         "the preview reverts after ~2 s.").classes("text-xs text-zinc-400")

            with ui.column().classes("w-[340px] gap-2") as self.ring_rainbow_box:
                self.rainbow_period = ui.number(
                    "Speed (step period, 0 = keep)", value=0, min=0, max=65535, step=5,
                    format="%d").props("dense outlined").classes("w-full")
                ui.label("Factory default is 50; lower is faster.").classes("text-xs text-zinc-400 -mt-2")
                self.rainbow_btn = ui.button("Apply rainbow", icon="looks",
                                             on_click=self.apply_rainbow)

    # --------------------------------------------------------------- syncing
    def _set_status(self, text: str, kind: str) -> None:
        if not hasattr(self, "status_label"):
            return
        colors_by_kind = {"ok": "text-green-400", "busy": "text-amber-300",
                          "warn": "text-amber-400", "error": "text-red-400"}
        self.status_label.text = text
        self.status_label.classes(replace=f"text-sm {colors_by_kind.get(kind, 'text-zinc-400')}")
        self.status_spinner.set_visibility(kind == "busy")

    def _sync(self) -> None:
        """Push model state into the widgets (without re-triggering edit handlers)."""
        if not self.tiles or not self.tiles[0]:
            return
        self._syncing = True
        try:
            m = self.model
            dirty = set(m.dirty())
            for idx, refs in enumerate(self.tiles):
                state = m.pending[idx]
                rgb = state.rgb
                lit = not colors.is_off(rgb)
                refs["swatch"].style(f"background-color: {colors.to_hex(rgb) if lit else '#111'}")
                text_dark = lit and (0.299 * rgb[0] + 0.587 * rgb[1] + 0.114 * rgb[2]) > 150
                refs["swatch_text"].text = f"{state.level}%" if lit else "OFF"
                refs["swatch_text"].classes(replace="text-black" if text_dark else "text-white")
                refs["switch"].value = state.enabled
                refs["slider"].value = state.level
                refs["slider"].set_enabled(state.enabled)
                refs["dirty"].set_visibility(idx in dirty)
                refs["paste"].set_enabled(m.clipboard is not None)
                if idx in m.selected:
                    refs["card"].classes(add="selected")
                else:
                    refs["card"].classes(remove="selected")

            primary = m.pending[m.primary]
            names = [BUTTON_NAMES[i] for i in sorted(m.selected)]
            self.editor_title.text = (
                f"Editing: {names[0]}" if len(names) == 1 else f"Editing {len(names)} buttons"
            )
            self.picker.props["model-value"] = colors.to_hex(primary.base)
            if not _is_hex(self.hex_input.value) or colors.from_hex(self.hex_input.value) != primary.base:
                self.hex_input.value = colors.to_hex(primary.base)
            self.level_slider.value = primary.level
            self.level_slider.set_enabled(primary.enabled)
            self.enabled_switch.value = primary.enabled
            self.paste_sel_btn.set_enabled(m.clipboard is not None)

            n = len(dirty)
            self.dirty_label.text = f"{n} unsaved change{'s' if n != 1 else ''}" if n else ""
            can_write = bool(n) and not self.busy
            self.apply_btn.set_enabled(can_write)
            self.revert_btn.set_enabled(bool(n) and not self.busy)
            self.ring_save_btn.set_enabled(not self.busy)
            self.rainbow_btn.set_enabled(not self.busy)
        finally:
            self._syncing = False

    def _sync_ring(self) -> None:
        if not hasattr(self, "ring_picker"):
            return
        hex_color = colors.to_hex(self.ring_color)
        self.ring_picker.props["model-value"] = hex_color
        if not _is_hex(self.ring_hex.value) or colors.from_hex(self.ring_hex.value) != self.ring_color:
            self.ring_hex.value = hex_color
        static = self.ring_mode.value == "static"
        self.ring_static_box.set_visibility(static)
        self.ring_rainbow_box.set_visibility(not static)


def _is_hex(text: str | None) -> bool:
    try:
        colors.from_hex(text or "")
        return True
    except ValueError:
        return False


def _free_port() -> int:
    """A port nothing is listening on right now (llama-server and others often use 8080)."""
    import socket

    with socket.socket(socket.AF_INET, socket.SOCK_STREAM) as s:
        s.bind(("127.0.0.1", 0))
        return s.getsockname()[1]


def main(argv: list[str] | None = None) -> None:
    multiprocessing.freeze_support()  # native mode spawns the window process
    logging.basicConfig(level=os.environ.get("HYPERX_LOG", "WARNING").upper(),
                        format="%(asctime)s %(levelname)s %(name)s: %(message)s")
    if hasattr(signal, "SIGUSR1"):  # `kill -USR1 <pid>` dumps every thread's stack
        faulthandler.register(signal.SIGUSR1, all_threads=True)
    parser = argparse.ArgumentParser(description=APP_NAME)
    parser.add_argument("--window", action="store_true",
                        help="open the colour-settings window (on Linux the app starts in the "
                             "system tray by default)")
    parser.add_argument("--demo", action="store_true",
                        help="use an in-memory fake puck (no device access, nothing written)")
    parser.add_argument("--browser", action="store_true",
                        help="open in the default web browser instead of a native window")
    parser.add_argument("--port", type=int, default=None,
                        help="local port for the UI server (default: any free port)")
    parser.add_argument("--no-open", action="store_true",
                        help="with --browser: serve the UI without opening a browser tab")
    args = parser.parse_args(argv)

    if sys.platform.startswith("linux") and not (args.window or args.browser or args.demo):
        from hyperx_alpha2 import tray

        lock = tray.acquire_single_instance()
        if lock is not None:
            raise SystemExit(tray.run())
        print("The tray is already running; opening the settings window.", file=sys.stderr)

    native = not args.browser
    if native:
        try:
            import webview  # noqa: F401
        except ImportError:
            print("pywebview is not installed; opening in the browser instead.", file=sys.stderr)
            native = False
    if native and sys.platform.startswith("linux") and "PYWEBVIEW_GUI" not in os.environ:
        # pywebview tries GTK first and prints a traceback when the system gi
        # bindings are missing; go straight to the pip-installed Qt backend then.
        try:
            import gi  # noqa: F401
        except ImportError:
            os.environ["PYWEBVIEW_GUI"] = "qt"

    app.on_connect(lambda client: log.info("client connected: %s", client.id))
    app.on_disconnect(lambda client: log.info("client disconnected: %s", client.id))

    backend = DemoBackend() if args.demo else control
    settings = Settings(None if args.demo else _config_dir() / "settings.json")
    shared = SharedState(backend, demo=args.demo, settings=settings)

    ui.run(
        root=lambda: LightsOutApp(shared).build(),
        title=APP_NAME,
        native=native,
        window_size=(1180, 860) if native else None,
        port=args.port or _free_port(),
        favicon=ICON if ICON.exists() else None,
        reload=False,
        show=not args.no_open,
        show_welcome_message=False,
        dark=True,
    )


if __name__ in {"__main__", "__mp_main__"}:
    main()
