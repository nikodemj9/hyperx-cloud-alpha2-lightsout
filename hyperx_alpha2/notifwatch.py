"""Watch desktop notifications (Linux) so the tray can flash the ring.

Uses `dbus-monitor` on the session bus for `org.freedesktop.Notifications.Notify`
calls; no extra Python packages. Only the app name and the replaces-id are read.
Nothing about a notification's text is kept.
"""
from __future__ import annotations

import re
import shutil
import subprocess
import sys
import threading
from dataclasses import dataclass
from typing import Callable, Iterable, Iterator

MATCH = "interface='org.freedesktop.Notifications',member='Notify'"
_ARG = re.compile(r"^\s+(string|uint32)\s+(.*)$")


@dataclass(frozen=True)
class Notification:
    app: str
    replaces_id: int  # 0 for a brand-new notification; non-zero updates an existing one


def available() -> bool:
    """True on Linux with dbus-monitor. Windows has no equivalent here yet."""
    return sys.platform.startswith("linux") and shutil.which("dbus-monitor") is not None


def parse_stream(lines: Iterable[str]) -> Iterator[Notification]:
    """Yield one Notification per `Notify` call in `dbus-monitor` output."""
    args: list[str] | None = None
    for line in lines:
        if not line.startswith((" ", "\t")):  # a message header line
            args = [] if line.startswith("method call") and "member=Notify" in line else None
            continue
        if args is None or len(args) >= 2:
            continue
        m = _ARG.match(line.rstrip("\n"))
        if not m:
            args = None
            continue
        args.append(m.group(2).strip().strip('"'))
        if len(args) == 2:
            try:
                yield Notification(app=args[0], replaces_id=int(args[1]))
            except ValueError:
                pass


def dnd_active() -> bool:
    """True if GNOME's Do Not Disturb is on (banners off). False if unknown."""
    if shutil.which("gsettings") is None:
        return False
    try:
        out = subprocess.run(
            ["gsettings", "get", "org.gnome.desktop.notifications", "show-banners"],
            capture_output=True, text=True, timeout=2,
        ).stdout.strip()
    except (OSError, subprocess.SubprocessError):
        return False
    return out == "false"


class Watcher:
    """Runs dbus-monitor in a thread and calls `on_notify(Notification)` for each one."""

    def __init__(self, on_notify: Callable[[Notification], None]) -> None:
        self._on_notify = on_notify
        self._stop = threading.Event()
        self._proc: subprocess.Popen | None = None
        self._thread = threading.Thread(target=self._run, name="hyperx-notif", daemon=True)

    def start(self) -> None:
        self._thread.start()

    def stop(self) -> None:
        self._stop.set()
        proc = self._proc
        if proc is not None:
            proc.terminate()

    def _run(self) -> None:
        while not self._stop.is_set():
            try:
                self._proc = subprocess.Popen(
                    ["dbus-monitor", "--session", MATCH],
                    stdout=subprocess.PIPE, stderr=subprocess.DEVNULL, text=True, bufsize=1,
                )
                for n in parse_stream(self._proc.stdout):
                    self._on_notify(n)
            except OSError:
                pass
            self._stop.wait(5)  # monitor ended (bus restart?); try again
