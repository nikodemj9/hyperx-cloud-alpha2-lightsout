"""System tray icon showing the headset's mic mute state and battery (Linux, needs PyQt6)."""
from __future__ import annotations

import json
import os
import sys
import threading
from pathlib import Path

from . import control, events, ringfx

APP_ID = "hyperx-alpha2-lightsout"


def _cache_path() -> Path:
    base = Path(os.environ.get("XDG_CONFIG_HOME", Path.home() / ".config"))
    return base / "hyperx-alpha2-lightsout" / "tray-state.json"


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


POLL_S = 30  # how often to ask the headset for its battery and mute state
LOW_BATTERY = 15  # percent; notify once when the battery falls to this level


def run(*, notify: bool = False, charge_ring: bool = False, dark_when_off: bool = False) -> int:
    try:
        from PyQt6.QtCore import QObject, QPointF, QRectF, Qt, pyqtSignal
        from PyQt6.QtGui import QAction, QColor, QIcon, QPainter, QPen, QPixmap
        from PyQt6.QtWidgets import QApplication, QMenu, QSystemTrayIcon
    except ImportError as e:  # pragma: no cover
        raise SystemExit(f"The tray needs PyQt6 (pip install PyQt6): {e}") from e

    def make_icon(state: bool | None) -> QIcon:
        """Mic glyph: grey = unknown, white = live, red with a slash = muted."""
        size = 64
        pm = QPixmap(size, size)
        pm.fill(Qt.GlobalColor.transparent)
        p = QPainter(pm)
        p.setRenderHint(QPainter.RenderHint.Antialiasing)
        color = QColor("#e5484d") if state else QColor("#9aa0a6" if state is None else "#f5f5f5")
        pen = QPen(color, 5, Qt.PenStyle.SolidLine, Qt.PenCapStyle.RoundCap)
        p.setPen(pen)
        p.setBrush(color)
        p.drawRoundedRect(QRectF(23, 8, 18, 30), 9, 9)  # capsule
        p.setBrush(Qt.BrushStyle.NoBrush)
        p.drawArc(QRectF(15, 20, 34, 28), 180 * 16, 180 * 16)  # cradle
        p.drawLine(QPointF(32, 48), QPointF(32, 57))
        p.drawLine(QPointF(23, 57), QPointF(41, 57))
        if state:
            p.setPen(QPen(QColor("#e5484d"), 6, Qt.PenStyle.SolidLine, Qt.PenCapStyle.RoundCap))
            p.drawLine(QPointF(10, 10), QPointF(54, 54))
        p.end()
        return QIcon(pm)

    class Bridge(QObject):
        event = pyqtSignal(object)
        serial = pyqtSignal(str)

    app = QApplication(sys.argv[:1])
    app.setQuitOnLastWindowClosed(False)
    if not QSystemTrayIcon.isSystemTrayAvailable():
        raise SystemExit(
            "No system tray available. On GNOME install/enable the AppIndicator extension "
            "(Ubuntu: gnome-shell-extension-appindicator)."
        )

    icons = {None: make_icon(None), True: make_icon(True), False: make_icon(False)}
    tray = QSystemTrayIcon(icons[None])
    menu = QMenu()
    mic_action = QAction("")
    battery_action = QAction("")
    device_action = QAction("")
    device_action.setVisible(False)
    for a in (mic_action, battery_action, device_action):
        a.setEnabled(False)
    toggle_action = QAction("Mute mic")
    quit_action = QAction("Quit")
    quit_action.triggered.connect(app.quit)
    menu.addAction(mic_action)
    menu.addAction(battery_action)
    menu.addAction(device_action)
    menu.addSeparator()
    menu.addAction(toggle_action)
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
    }

    poke = threading.Event()  # set to poll right away (e.g. the headset just connected)

    def render() -> None:
        muted = state["muted"]
        battery = state["battery"]
        if state["connected"] is False:
            mic = "Headset off"
            muted = None
        elif muted is None:
            mic = "Mic: unknown"
        else:
            mic = "Mic: MUTED" if muted else "Mic: live"
        if battery is None:
            bat = "Battery: unknown"
        else:
            bat = f"Battery: {battery}%" + (" (charging)" if state["charging"] else "")
            if not state["battery_live"] or state["connected"] is False:
                bat += " (last seen)"
        tray.setIcon(icons[muted])
        mic_action.setText(mic)
        toggle_action.setText("Unmute mic" if muted else "Mute mic")
        toggle_action.setEnabled(state["connected"] is not False)
        battery_action.setText(bat)
        tray.setToolTip(f"HyperX Alpha 2\n{mic}\n{bat}")
        update_ring()
        if state["serial"]:
            device_action.setText(f"Device: {state['serial']}")
            device_action.setVisible(True)

    fx = ringfx.RingFx() if (charge_ring or dark_when_off) else None

    def update_ring() -> None:
        if fx is None:
            return
        effect = None
        if dark_when_off and state["connected"] is False:
            effect = ringfx.DARK
        elif charge_ring and state["connected"] is not False and state["battery_live"] and state["charging"]:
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

    watcher = events.Watcher(bridge.event.emit)
    watcher.start()

    stop_poll = threading.Event()

    def poll_headset() -> None:
        # The puck pushes mute on button presses and battery on changes, but never
        # on request, so ask for both at startup, after a connect, and every POLL_S s.
        # Failures (headset off, puck unplugged) are skipped.
        while not stop_poll.is_set():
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
        if fx is not None:
            fx.stop()
        watcher.stop()
