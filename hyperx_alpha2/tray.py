"""System tray icon showing the headset's mic mute state (Linux, needs PyQt6)."""
from __future__ import annotations

import sys

from . import events


def run(*, notify: bool = False) -> int:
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
        mute_changed = pyqtSignal(bool)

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
    status_action = QAction("Mic: unknown (press mute once)")
    status_action.setEnabled(False)
    quit_action = QAction("Quit")
    quit_action.triggered.connect(app.quit)
    menu.addAction(status_action)
    menu.addSeparator()
    menu.addAction(quit_action)
    tray.setContextMenu(menu)
    tray.setToolTip("HyperX Alpha 2: mic state unknown")
    tray.show()

    last: dict[str, bool | None] = {"muted": None}

    def on_mute(muted: bool) -> None:
        changed = last["muted"] is not muted
        last["muted"] = muted
        text = "Mic: MUTED" if muted else "Mic: live"
        tray.setIcon(icons[muted])
        tray.setToolTip(f"HyperX Alpha 2: {'muted' if muted else 'live'}")
        status_action.setText(text)
        if notify and changed:
            tray.showMessage("HyperX Alpha 2", text, QSystemTrayIcon.MessageIcon.NoIcon, 1500)

    bridge = Bridge()
    bridge.mute_changed.connect(on_mute)  # queued: emitted from the watcher thread

    def on_event(ev: events.Event) -> None:
        state = events.mute_state(ev)
        if state is not None:
            bridge.mute_changed.emit(state)

    watcher = events.Watcher(on_event)
    watcher.start()
    try:
        return app.exec()
    finally:
        watcher.stop()
