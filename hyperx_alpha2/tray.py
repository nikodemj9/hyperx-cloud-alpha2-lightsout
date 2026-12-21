"""System tray icon showing the headset's mic mute state and battery (Linux and Windows, needs PyQt6)."""
from __future__ import annotations

import json
import os
import subprocess
import sys
import tempfile
import threading
import time
from pathlib import Path

from . import control, events, notifwatch, paths, ringfx

APP_ID = "hyperx-alpha2-lightsout"


def _cache_path() -> Path:
    return paths.config_dir() / "tray-state.json"


def load_cached_battery(path: Path | None = None) -> int | None:
    """Last battery percent seen, or None. The puck only pushes it when it changes."""
    try:
        value = json.loads((path or _cache_path()).read_text())["battery"]
    except (OSError, ValueError, KeyError, TypeError):
        return None
    return value if isinstance(value, int) and 0 <= value <= 100 else None


def save_cached_battery(percent: int, path: Path | None = None) -> None:
    path = path or _cache_path()
    try:
        path.parent.mkdir(parents=True, exist_ok=True)
        path.write_text(json.dumps({"battery": percent}))
    except OSError:
        pass  # a cache; never fail the tray over it


PREF_DEFAULTS = {"charge_ring": True, "dark_when_off": True, "notify_blink": True}
NOTIFY_MIN_GAP_S = 3.0  # don't re-flash for a burst of notifications


def _prefs_path() -> Path:
    return _cache_path().with_name("tray-prefs.json")


def load_prefs(path: Path | None = None) -> dict[str, bool]:
    """Saved tray options (both ring indicators default to on)."""
    prefs = dict(PREF_DEFAULTS)
    try:
        data = json.loads((path or _prefs_path()).read_text())
    except (OSError, ValueError):
        return prefs
    if isinstance(data, dict):
        for key in prefs:
            if isinstance(data.get(key), bool):
                prefs[key] = data[key]
    return prefs


def save_prefs(prefs: dict[str, bool], path: Path | None = None) -> None:
    path = path or _prefs_path()
    try:
        path.parent.mkdir(parents=True, exist_ok=True)
        path.write_text(json.dumps(prefs))
    except OSError:
        pass


def gui_command() -> list[str] | None:
    """Command that opens the colour-settings window, or None if it can't be found."""
    if getattr(sys, "frozen", False):  # packaged app: the same binary, window mode
        return [sys.executable, "--window"]
    script = Path(__file__).resolve().parents[1] / "gui" / "app.py"
    if not script.exists():
        return None
    return [sys.executable, str(script), "--window"]


POLL_S = 30  # how often to ask the headset for its battery and mute state
LOW_BATTERY = 15  # percent; notify once when the battery falls to this level


def acquire_single_instance():
    """Lock so only one tray runs per login. Returns the lock file (keep it open), or
    None if another tray already holds it."""
    base = Path(os.environ.get("XDG_RUNTIME_DIR") or tempfile.gettempdir())
    # Append, not "w": on Windows, truncating a file another process has locked fails.
    f = open(base / "hyperx-alpha2-tray.lock", "a")
    try:
        if sys.platform == "win32":
            import msvcrt

            msvcrt.locking(f.fileno(), msvcrt.LK_NBLCK, 1)
        else:
            import fcntl

            fcntl.flock(f, fcntl.LOCK_EX | fcntl.LOCK_NB)
    except OSError:
        f.close()
        return None
    return f


def run(
    *,
    notify: bool = False,
    charge_ring: bool | None = None,
    dark_when_off: bool | None = None,
    open_gui: list[str] | None = None,
) -> int:
    """Run the tray. `charge_ring` / `dark_when_off` override the saved options for
    this run when given (True/False); `open_gui` is the command for the menu's
    "Color settings…" item (default: `gui_command()`)."""
    prefs = load_prefs()
    if charge_ring is not None:
        prefs["charge_ring"] = charge_ring
    if dark_when_off is not None:
        prefs["dark_when_off"] = dark_when_off
    gui_cmd = open_gui if open_gui is not None else gui_command()

    try:
        from PyQt6.QtCore import QObject, QPointF, QRectF, Qt, QTimer, pyqtSignal
        from PyQt6.QtGui import QAction, QColor, QIcon, QPainter, QPen, QPixmap
        from PyQt6.QtWidgets import QApplication, QMenu, QSystemTrayIcon
    except ImportError as e:  # pragma: no cover
        raise SystemExit(f"The tray needs PyQt6 (pip install PyQt6): {e}") from e

    def make_icon(kind: str) -> QIcon:
        """Headset with a boom mic. kind: live (white), muted (red, slashed),
        unknown (grey, headset state not read yet) or off (dim, with a "-" badge)."""
        size = 64
        pm = QPixmap(size, size)
        pm.fill(Qt.GlobalColor.transparent)
        p = QPainter(pm)
        p.setRenderHint(QPainter.RenderHint.Antialiasing)
        color = QColor({"live": "#f5f5f5", "muted": "#e5484d", "unknown": "#9aa0a6", "off": "#787c82"}[kind])
        cap = Qt.PenCapStyle.RoundCap
        p.setPen(QPen(color, 5, Qt.PenStyle.SolidLine, cap))
        p.setBrush(Qt.BrushStyle.NoBrush)
        p.drawArc(QRectF(11, 6, 42, 42), 0, 180 * 16)  # headband
        p.drawLine(QPointF(11, 27), QPointF(11, 34))
        p.drawLine(QPointF(53, 27), QPointF(53, 34))
        p.setPen(Qt.PenStyle.NoPen)
        p.setBrush(color)
        p.drawRoundedRect(QRectF(6, 30, 13, 20), 5, 5)  # earcups
        p.drawRoundedRect(QRectF(45, 30, 13, 20), 5, 5)
        p.setPen(QPen(color, 3, Qt.PenStyle.SolidLine, cap))
        p.setBrush(Qt.BrushStyle.NoBrush)
        p.drawArc(QRectF(10, 36, 30, 26), 180 * 16, 90 * 16)  # boom
        p.drawLine(QPointF(25, 60), QPointF(36, 60))
        p.setPen(Qt.PenStyle.NoPen)
        p.setBrush(color)
        p.drawRoundedRect(QRectF(35, 55, 10, 8), 4, 4)  # mic capsule
        if kind == "muted":
            p.setPen(QPen(color, 5, Qt.PenStyle.SolidLine, cap))
            p.drawLine(QPointF(8, 8), QPointF(56, 58))
        elif kind == "off":
            p.setPen(Qt.PenStyle.NoPen)
            p.setBrush(QColor("#3c3f44"))
            p.drawEllipse(QRectF(38, 36, 26, 26))
            p.setPen(QPen(QColor("#ffffff"), 4, Qt.PenStyle.SolidLine, Qt.PenCapStyle.FlatCap))
            p.drawLine(QPointF(44, 49), QPointF(58, 49))
        p.end()
        return QIcon(pm)

    class Bridge(QObject):
        event = pyqtSignal(object)
        serial = pyqtSignal(str)

    app = QApplication(sys.argv[:1])
    app.setApplicationName("HyperX Alpha 2")  # so our own toasts can be told apart
    app.setQuitOnLastWindowClosed(False)
    if not QSystemTrayIcon.isSystemTrayAvailable():
        raise SystemExit(
            "No system tray available. On GNOME install/enable the AppIndicator extension "
            "(Ubuntu: gnome-shell-extension-appindicator)."
        )

    icons = {k: make_icon(k) for k in ("live", "muted", "unknown", "off")}
    tray = QSystemTrayIcon(icons["unknown"])
    menu = QMenu()
    mic_action = QAction("")
    battery_action = QAction("")
    device_action = QAction("")
    device_action.setVisible(False)
    for a in (mic_action, battery_action, device_action):
        a.setEnabled(False)
    toggle_action = QAction("Mute mic")
    gui_action = QAction("Color settings…")
    gui_action.setEnabled(gui_cmd is not None)
    charge_action = QAction("Charging indicator on ring")
    charge_action.setCheckable(True)
    charge_action.setChecked(prefs["charge_ring"])
    dark_action = QAction("Dark ring when headset is off")
    dark_action.setCheckable(True)
    dark_action.setChecked(prefs["dark_when_off"])
    blink_action = QAction("Blink ring on new notification")
    blink_action.setCheckable(True)
    blink_action.setChecked(prefs["notify_blink"])
    if not notifwatch.available():
        blink_action.setEnabled(False)
        blink_action.setToolTip(
            "Needs dbus-monitor (Ubuntu: sudo apt install dbus-bin)"
            if sys.platform.startswith("linux")
            else "Not available on Windows yet"
        )
    quit_action = QAction("Quit")
    quit_action.triggered.connect(app.quit)
    menu.addAction(mic_action)
    menu.addAction(battery_action)
    menu.addAction(device_action)
    menu.addSeparator()
    menu.addAction(toggle_action)
    menu.addSeparator()
    menu.addAction(gui_action)
    menu.addAction(charge_action)
    menu.addAction(dark_action)
    if sys.platform.startswith("linux"):  # notification blink needs dbus-monitor (Linux only)
        menu.addAction(blink_action)
    menu.addSeparator()
    menu.addAction(quit_action)
    tray.setContextMenu(menu)

    state: dict[str, object] = {
        "muted": None,      # bool | None  (unknown until the first mute press)
        "battery": load_cached_battery(),  # int | None (cached until a live report arrives)
        "battery_live": False,  # True once the puck has reported it this session
        "charging": False,
        "connected": None,  # bool | None
        "low_notified": False,
        "serial": None,     # str | None, device id from the puck
        "gui": None,        # subprocess.Popen while the settings window is open
    }

    poke = threading.Event()  # set to poll right away (e.g. the headset just connected)

    def render() -> None:
        muted = state["muted"]
        battery = state["battery"]
        if state["connected"] is False:
            mic = "Headset off"
            muted = None
            kind = "off"
        elif muted is None:
            mic = "Mic: unknown"
            kind = "unknown"
        else:
            kind = "muted" if muted else "live"
            mic = "Mic: MUTED" if muted else "Mic: live"
        if battery is None:
            bat = "Battery: unknown"
        else:
            bat = f"Battery: {battery}%" + (" (charging)" if state["charging"] else "")
            if not state["battery_live"] or state["connected"] is False:
                bat += " (last seen)"
        tray.setIcon(icons[kind])
        mic_action.setText(mic)
        toggle_action.setText("Unmute mic" if muted else "Mute mic")
        toggle_action.setEnabled(state["connected"] is not False)
        battery_action.setText(bat)
        tray.setToolTip(f"HyperX Alpha 2\n{mic}\n{bat}")
        update_ring()
        if state["serial"]:
            device_action.setText(f"Device: {state['serial']}")
            device_action.setVisible(True)

    fx = ringfx.RingFx()

    def update_ring() -> None:
        effect = None
        if state["gui"] is not None:
            pass  # the settings window owns the puck; stay off it
        elif prefs["dark_when_off"] and state["connected"] is False:
            effect = ringfx.DARK
        elif (
            prefs["charge_ring"]
            and state["connected"] is not False
            and state["battery_live"]
            and state["charging"]
        ):
            effect = ringfx.choose(int(state["battery"]), True)
        fx.set(effect)

    def toast(text: str) -> None:
        if notify:
            tray.showMessage("HyperX Alpha 2", text, QSystemTrayIcon.MessageIcon.NoIcon, 2000)

    def on_event(ev: events.Event) -> None:
        muted = events.mute_state(ev)
        connected = events.connected_state(ev)
        charging = events.charging_state(ev)
        percent = events.battery_percent(ev)
        if muted is not None:
            if state["muted"] is not None and state["muted"] is not muted:
                toast("Mic: MUTED" if muted else "Mic: live")
            state["muted"] = muted
        if connected is not None:
            state["connected"] = connected
            state["battery_live"] = False  # re-confirmed by the next battery report
            state["muted"] = None  # unknown until the poller re-reads it
            if connected:
                poke.set()  # re-read mute and battery right away
        if charging is not None:
            state["charging"] = charging
            if charging:
                state["low_notified"] = False
        if percent is not None:
            state["battery"] = percent
            state["battery_live"] = True
            save_cached_battery(percent)
            if state["connected"] is None:
                state["connected"] = True
            if percent <= LOW_BATTERY and not state["charging"] and not state["low_notified"]:
                state["low_notified"] = True
                toast(f"Battery low: {percent}%")
            elif percent > LOW_BATTERY:
                state["low_notified"] = False
        render()

    bridge = Bridge()
    bridge.event.connect(on_event)  # queued: emitted from the watcher thread

    def on_serial(text: str) -> None:
        state["serial"] = text
        render()

    bridge.serial.connect(on_serial)
    render()
    tray.show()

    def toggle_mic() -> None:
        # Device I/O off the UI thread. The puck sends no FB 0D event for a mute set
        # from the PC, so show the state read back from the headset.
        def work() -> None:
            try:
                muted = control.toggle_mic_muted()
            except (TimeoutError, OSError, RuntimeError, SystemExit):
                return  # headset off or puck busy; the next poll shows the real state
            bridge.event.emit(events.Event(events.CODE_MUTE, int(muted)))

        threading.Thread(target=work, name="hyperx-toggle", daemon=True).start()

    toggle_action.triggered.connect(toggle_mic)

    def on_pref(key: str, value: bool) -> None:
        prefs[key] = value
        save_prefs(prefs)
        update_ring()

    charge_action.toggled.connect(lambda v: on_pref("charge_ring", v))
    dark_action.toggled.connect(lambda v: on_pref("dark_when_off", v))
    blink_action.toggled.connect(lambda v: on_pref("notify_blink", v))

    last_blink = [0.0]

    def on_notification(n: notifwatch.Notification) -> None:
        # Runs on the watcher thread. Skip updates to an existing notification
        # (volume pop-ups and the like), our own toasts, and Do Not Disturb.
        if not prefs["notify_blink"] or n.replaces_id or "hyperx" in n.app.lower():
            return
        if state["gui"] is not None:
            return  # the settings window owns the puck
        now = time.monotonic()
        if now - last_blink[0] < NOTIFY_MIN_GAP_S or notifwatch.dnd_active():
            return
        last_blink[0] = now
        fx.pulse()

    notif_watcher = notifwatch.Watcher(on_notification)
    if notifwatch.available():
        notif_watcher.start()

    gui_timer = QTimer()
    gui_timer.setInterval(1000)

    def check_gui() -> None:
        proc = state["gui"]
        if proc is not None and proc.poll() is not None:
            state["gui"] = None
            gui_timer.stop()
            gui_action.setEnabled(True)
            poke.set()  # refresh mute and battery now that the puck is free
            update_ring()

    gui_timer.timeout.connect(check_gui)

    def open_settings() -> None:
        if gui_cmd is None or state["gui"] is not None:
            return
        try:
            state["gui"] = subprocess.Popen(gui_cmd)
        except OSError as e:
            toast(f"Could not open settings: {e}")
            return
        gui_action.setEnabled(False)
        update_ring()  # stops ring frames while the window talks to the puck
        gui_timer.start()

    gui_action.triggered.connect(open_settings)
    # Double-clicking the tray icon opens the same settings window.
    tray.activated.connect(
        lambda reason: open_settings()
        if reason == QSystemTrayIcon.ActivationReason.DoubleClick
        else None
    )

    watcher = events.Watcher(bridge.event.emit)
    watcher.start()

    stop_poll = threading.Event()

    def poll_headset() -> None:
        # The puck pushes mute on button presses and battery on changes, but never
        # on request, so ask for both at startup, after a connect, and every POLL_S s.
        # Failures (headset off, puck unplugged) are skipped.
        while not stop_poll.is_set():
            if state["gui"] is not None:  # leave the puck alone while the window is open
                poke.wait(2)
                poke.clear()
                continue
            if state["serial"] is None:
                try:
                    bridge.serial.emit(control.read_info().serial)
                except (TimeoutError, OSError, RuntimeError, SystemExit, ValueError):
                    pass
            # Cheap link check first: it catches a headset that went off or came back
            # without a push event. Only changes are emitted (a "connected" event
            # re-polls, so emitting every time would loop).
            try:
                link = control.read_connected()
            except (TimeoutError, OSError, RuntimeError, SystemExit, ValueError):
                link = None
            if link is not None and state["connected"] is not link:
                bridge.event.emit(events.Event(events.CODE_CONNECTED, int(link)))
            if link is False:
                poke.wait(POLL_S)
                poke.clear()
                continue
            try:
                b = control.read_battery()
            except (TimeoutError, OSError, RuntimeError, SystemExit):
                pass
            else:
                bridge.event.emit(events.Event(events.CODE_BATTERY, 0, b.percent))
                # Charging comes from the pushed FB 09 events (checked on a real
                # headset). The reply's charging bit has never been seen set, so it
                # may only turn charging on here, never off.
                if b.charging:
                    bridge.event.emit(events.Event(events.CODE_CHARGING, 1))
            try:
                muted = control.read_mic_muted()
            except (TimeoutError, OSError, RuntimeError, SystemExit, ValueError):
                pass
            else:
                bridge.event.emit(events.Event(events.CODE_MUTE, int(muted)))
            poke.wait(POLL_S)
            poke.clear()

    poller = threading.Thread(target=poll_headset, name="hyperx-poll", daemon=True)
    poller.start()
    try:
        return app.exec()
    finally:
        stop_poll.set()
        poke.set()
        notif_watcher.stop()
        fx.stop()
        proc = state["gui"]
        if proc is not None and proc.poll() is None:
            proc.terminate()
        watcher.stop()
