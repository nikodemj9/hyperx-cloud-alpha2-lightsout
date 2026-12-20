# PyInstaller spec — portable single-file GUI for Win/macOS/Linux.
# Build:  pyinstaller hyperx-alpha2-gui.spec
# Output: dist/hyperx-alpha2-lightsout(.exe)
#
# hidapi ships a native lib (hidapi.dll / libhidapi.*.dylib / libhidapi-*.so) that
# PyInstaller's hook usually bundles automatically; if a target OS misses it, add the
# path to `binaries` below. The original-colors backup is bundled so "Restore" works
# from the packaged app.

# NiceGUI serves its own static files (Vue/Quasar bundles) at runtime, so the
# whole package directory is shipped as data (what `nicegui-pack` does too).
import os
import nicegui
from PyInstaller.utils.hooks import collect_submodules

block_cipher = None

a = Analysis(
    ['gui/app.py'],
    pathex=['.'],
    binaries=[],
    datas=[
        ('assets/button_colors_default.bin', 'assets'),
        ('assets/icon_256.png', 'assets'),
        (os.path.dirname(nicegui.__file__), 'nicegui'),
    ],
    hiddenimports=['hid'] + collect_submodules('webview'),
    hookspath=[],
    runtime_hooks=[],
    excludes=[],
    cipher=block_cipher,
)
pyz = PYZ(a.pure, a.zipped_data, cipher=block_cipher)

exe = EXE(
    pyz,
    a.scripts,
    a.binaries,
    a.datas,
    [],
    name='hyperx-alpha2-lightsout',
    debug=False,
    bootloader_ignore_signals=False,
    strip=False,
    upx=True,
    console=False,
    disable_windowed_traceback=False,
    icon='assets/icon.ico',   # Windows .exe icon; ignored on Linux
)
