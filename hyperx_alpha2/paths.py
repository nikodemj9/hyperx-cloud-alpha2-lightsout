"""Per-user config folder for the app (settings, tray state and preferences)."""
from __future__ import annotations

import os
import sys
from pathlib import Path

APP_DIR = "hyperx-alpha2-lightsout"


def config_dir() -> Path:
    """%APPDATA%\\hyperx-alpha2-lightsout on Windows, ~/Library/Application Support on
    macOS, and $XDG_CONFIG_HOME (default ~/.config) elsewhere."""
    if sys.platform == "win32":
        return Path(os.environ.get("APPDATA", Path.home())) / APP_DIR
    if sys.platform == "darwin":
        return Path.home() / "Library" / "Application Support" / APP_DIR
    return Path(os.environ.get("XDG_CONFIG_HOME", Path.home() / ".config")) / APP_DIR
