"""Start the tray at login via an XDG autostart entry (Linux)."""
from __future__ import annotations

import os
import shlex
import sys
from pathlib import Path

NAME = "hyperx-alpha2-tray.desktop"


def desktop_path() -> Path:
    base = Path(os.environ.get("XDG_CONFIG_HOME", Path.home() / ".config"))
    return base / "autostart" / NAME


def _flag(name: str, value: bool | None) -> list[str]:
    return [] if value is None else [f"--{'' if value else 'no-'}{name}"]


def entry(notify: bool = False, charge_ring: bool | None = None, dark_when_off: bool | None = None) -> str:
    cmd = [sys.executable, "-m", "hyperx_alpha2.cli", "tray"] + (["--notify"] if notify else []) + _flag("charge-ring", charge_ring) + _flag("dark-when-off", dark_when_off)
    return (
        "[Desktop Entry]\n"
        "Type=Application\n"
        "Name=HyperX Alpha 2 tray\n"
        "Comment=Headset mute and battery status\n"
        f"Exec={' '.join(shlex.quote(c) if ' ' in c else c for c in cmd)}\n"
        "Terminal=false\n"
        "X-GNOME-Autostart-enabled=true\n"
    )


def enable(
    notify: bool = False,
    path: Path | None = None,
    charge_ring: bool | None = None,
    dark_when_off: bool | None = None,
) -> Path:
    path = path or desktop_path()
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_text(entry(notify, charge_ring, dark_when_off))
    return path


def disable(path: Path | None = None) -> bool:
    path = path or desktop_path()
    try:
        path.unlink()
    except FileNotFoundError:
        return False
    return True


def is_enabled(path: Path | None = None) -> bool:
    return (path or desktop_path()).exists()
