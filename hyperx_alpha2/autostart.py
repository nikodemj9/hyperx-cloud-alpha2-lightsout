"""Start the tray at login: an XDG autostart entry on Linux, a per-user Run entry on Windows."""
from __future__ import annotations

import ntpath
import os
import shlex
import subprocess
import sys
from pathlib import Path

NAME = "hyperx-alpha2-tray.desktop"
WIN_RUN_KEY = r"Software\Microsoft\Windows\CurrentVersion\Run"
WIN_VALUE = "HyperX Alpha 2 LightsOut"  # the installer writes the same value name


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


def windows_command(
    notify: bool = False,
    charge_ring: bool | None = None,
    dark_when_off: bool | None = None,
    *,
    frozen: bool | None = None,
    exe: str | None = None,
) -> str:
    """Command line for the Run entry. The packaged app with no arguments starts the
    tray (`--tray`; its saved options apply); from source, run the CLI's `tray` command with
    pythonw so no console window opens."""
    if frozen is None:
        frozen = getattr(sys, "frozen", False)
    if frozen:
        return subprocess.list2cmdline([exe or sys.executable, "--tray"])
    python = exe or sys.executable
    pythonw = ntpath.join(ntpath.dirname(python), "pythonw.exe")
    args = ["-m", "hyperx_alpha2.cli", "tray"] + (["--notify"] if notify else [])
    args += _flag("charge-ring", charge_ring) + _flag("dark-when-off", dark_when_off)
    return subprocess.list2cmdline([pythonw if Path(pythonw).exists() else python, *args])


def _win_key(access: int):
    import winreg

    return winreg.OpenKey(winreg.HKEY_CURRENT_USER, WIN_RUN_KEY, 0, access)


def enable(
    notify: bool = False,
    path: Path | None = None,
    charge_ring: bool | None = None,
    dark_when_off: bool | None = None,
) -> str:
    """Start the tray at login. Returns where the entry was written (for display)."""
    if sys.platform == "win32" and path is None:  # an explicit path always means a file
        import winreg

        cmd = windows_command(notify, charge_ring, dark_when_off)
        with winreg.CreateKey(winreg.HKEY_CURRENT_USER, WIN_RUN_KEY) as key:
            winreg.SetValueEx(key, WIN_VALUE, 0, winreg.REG_SZ, cmd)
        return f"HKCU\\{WIN_RUN_KEY}\\{WIN_VALUE}"
    path = path or desktop_path()
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_text(entry(notify, charge_ring, dark_when_off))
    return str(path)


def disable(path: Path | None = None) -> bool:
    if sys.platform == "win32" and path is None:  # an explicit path always means a file
        import winreg

        try:
            with _win_key(winreg.KEY_SET_VALUE) as key:
                winreg.DeleteValue(key, WIN_VALUE)
        except FileNotFoundError:
            return False
        return True
    path = path or desktop_path()
    try:
        path.unlink()
    except FileNotFoundError:
        return False
    return True


def is_enabled(path: Path | None = None) -> bool:
    if sys.platform == "win32" and path is None:  # an explicit path always means a file
        import winreg

        try:
            with _win_key(winreg.KEY_READ) as key:
                winreg.QueryValueEx(key, WIN_VALUE)
        except FileNotFoundError:
            return False
        return True
    return (path or desktop_path()).exists()
