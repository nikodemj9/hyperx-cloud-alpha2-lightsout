"""HyperX Alpha 2 LightsOut — portable desktop GUI (v0).

Wraps the confirmed-working controls: ring on/off, ring brightness, and per-button
colors. Pure Tkinter (stdlib) so PyInstaller can bundle it on Win/macOS/Linux with
no extra GUI deps. All device I/O runs on a worker thread; the UI thread only
renders and queues actions.
"""
from __future__ import annotations

import queue
import sys
import threading
import tkinter as tk
from pathlib import Path
from tkinter import colorchooser, messagebox, ttk

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))

from hyperx_alpha2 import buttons, control, flash

# Physical 2x3 layout: indices 0,1,2 across the top row, 3,4,5 across the bottom.
BUTTON_GRID = [(0, 1, 2), (3, 4, 5)]
OFF_RGB = buttons.OFF_TRIPLET


def _resource_root() -> Path:
    """Repo root in dev, or the PyInstaller bundle dir (_MEIPASS) when frozen."""
    base = getattr(sys, "_MEIPASS", None)
    return Path(base) if base else Path(__file__).resolve().parents[1]


ORIGINAL_PAGE = _resource_root() / "assets" / "button_colors_default.bin"


def _hex(rgb: tuple[int, int, int]) -> str:
    return "#%02x%02x%02x" % rgb


class App:
    def __init__(self, root: tk.Tk) -> None:
        self.root = root
        self.jobs: queue.Queue = queue.Queue()
        self.swatches: dict[int, tk.Label] = {}
        self.colors: list[tuple[int, int, int]] = [(0, 0, 0)] * buttons.BUTTON_COUNT

        root.title("HyperX Alpha 2 LightsOut")
        root.resizable(False, False)
        self._set_icon()
        self._build_ui()
        self.root.after(50, self._drain_jobs)
        self.refresh()

    def _set_icon(self) -> None:
        png = _resource_root() / "assets" / "icon_256.png"
        if not png.exists():
            return
        try:
            self._icon = tk.PhotoImage(file=str(png))  # keep a ref so it isn't GC'd
            self.root.iconphoto(True, self._icon)
        except tk.TclError:
            pass

    # ---- UI construction ----
    def _build_ui(self) -> None:
        pad = {"padx": 10, "pady": 6}
        outer = ttk.Frame(self.root, padding=12)
        outer.grid(sticky="nsew")

        self.status = ttk.Label(outer, text="…", foreground="gray")
        self.status.grid(row=0, column=0, columnspan=2, sticky="w", **pad)

        # Ring controls
        ring = ttk.LabelFrame(outer, text="Dial ring", padding=10)
        ring.grid(row=1, column=0, columnspan=2, sticky="ew", **pad)
        self.bright = tk.IntVar(value=100)
        ttk.Label(ring, text="Brightness").grid(row=0, column=0, sticky="w")
        ttk.Scale(ring, from_=0, to=100, variable=self.bright, length=220,
                  command=lambda _v: self.bright_label.config(text=f"{self.bright.get()}%")
                  ).grid(row=0, column=1, padx=8)
        self.bright_label = ttk.Label(ring, text="100%", width=5)
        self.bright_label.grid(row=0, column=2)
        ttk.Button(ring, text="Apply", command=self.apply_brightness).grid(row=0, column=3, padx=4)
        ttk.Button(ring, text="Ring off", command=lambda: self.set_brightness(0)).grid(row=0, column=4, padx=4)

        # Button color grid
        btns = ttk.LabelFrame(outer, text="Button LEDs", padding=10)
        btns.grid(row=2, column=0, columnspan=2, sticky="ew", **pad)
        for r, row_idx in enumerate(BUTTON_GRID):
            for c, idx in enumerate(row_idx):
                cell = ttk.Frame(btns)
                cell.grid(row=r, column=c, padx=6, pady=6)
                sw = tk.Label(cell, width=8, height=3, relief="ridge", bg="#000000",
                              cursor="hand2")
                sw.grid(row=0, column=0)
                sw.bind("<Button-1>", lambda _e, i=idx: self.pick_color(i))
                self.swatches[idx] = sw
                name = flash.BUTTON_COLOR_PHYSICAL_MAP[idx].split(" (")[0]
                ttk.Label(cell, text=name, font=("", 8)).grid(row=1, column=0)

        actions = ttk.Frame(btns)
        actions.grid(row=2, column=0, columnspan=3, pady=(8, 0))
        ttk.Button(actions, text="All off", command=self.all_off).grid(row=0, column=0, padx=4)
        ttk.Button(actions, text="Restore original", command=self.restore).grid(row=0, column=1, padx=4)
        ttk.Button(actions, text="Refresh", command=self.refresh).grid(row=0, column=2, padx=4)

        ttk.Label(outer, text="Button writes persist to flash. Black maps to near-black (firmware gate).",
                  foreground="gray", font=("", 8)).grid(row=3, column=0, columnspan=2, sticky="w", **pad)

    # ---- worker-thread plumbing ----
    def _run(self, fn, on_done=None, busy: str = "Working…") -> None:
        """Run a device call off the UI thread; post the result back via the queue."""
        self._set_status(busy, "orange")

        def worker():
            try:
                result = fn()
                self.jobs.put((on_done, result, None))
            except Exception as exc:  # surface device/permission errors to the user
                self.jobs.put((None, None, exc))

        threading.Thread(target=worker, daemon=True).start()

    def _drain_jobs(self) -> None:
        try:
            while True:
                on_done, result, exc = self.jobs.get_nowait()
                if exc is not None:
                    self._set_status("Error", "red")
                    messagebox.showerror("Device error", str(exc))
                elif on_done is not None:
                    on_done(result)
        except queue.Empty:
            pass
        self.root.after(80, self._drain_jobs)

    def _set_status(self, text: str, color: str) -> None:
        self.status.config(text=text, foreground=color)

    # ---- actions ----
    def refresh(self) -> None:
        def done(colors):
            if colors is None:
                self._set_status("Connected (button colors unreadable)", "orange")
                return
            self.colors = colors
            for idx, rgb in enumerate(colors):
                self.swatches[idx].config(bg=_hex(rgb))
            self._set_status("Connected", "green")

        if not control.is_connected():
            self._set_status("Puck not found — plug it in, then Refresh", "red")
            return
        self._run(control.read_button_colors, done, busy="Reading…")

    def apply_brightness(self) -> None:
        self.set_brightness(self.bright.get())

    def set_brightness(self, percent: int) -> None:
        level = round(percent * 255 / 100)
        self.bright.set(percent)
        self.bright_label.config(text=f"{percent}%")
        self._run(lambda: control.set_brightness(level),
                  lambda _r: self._set_status(f"Ring brightness {percent}%", "green"),
                  busy="Setting brightness…")

    def pick_color(self, index: int) -> None:
        current = _hex(self.colors[index])
        rgb, _hexstr = colorchooser.askcolor(color=current, title="Pick button color")
        if rgb is None:
            return
        rgb = tuple(int(c) for c in rgb)
        if rgb == (0, 0, 0):
            rgb = OFF_RGB  # pure black is filtered by the firmware gate
        self._run(lambda: control.set_button_color(index, rgb), lambda _r: self.refresh(),
                  busy=f"Writing button {index}…")

    def all_off(self) -> None:
        self._run(control.buttons_off, lambda _r: self.refresh(), busy="Turning buttons off…")

    def restore(self) -> None:
        if not ORIGINAL_PAGE.exists():
            messagebox.showerror("Restore", f"Backup not found:\n{ORIGINAL_PAGE}")
            return
        page = ORIGINAL_PAGE.read_bytes()
        self._run(lambda: control.restore_buttons_from_page(page), lambda _r: self.refresh(),
                  busy="Restoring colors…")


WM_CLASS = "hyperx-alpha2-lightsout"  # must match StartupWMClass in the .desktop


def main() -> None:
    # className sets the X11 WM_CLASS so the desktop's StartupWMClass can bind the
    # running window to its launcher icon (matters on GNOME/Wayland via XWayland).
    root = tk.Tk(className=WM_CLASS)
    App(root)
    root.mainloop()


if __name__ == "__main__":
    main()
