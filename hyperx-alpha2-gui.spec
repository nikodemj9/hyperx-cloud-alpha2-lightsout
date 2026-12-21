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
import re
import sys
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
# On Linux, leave the C++/GLib runtime to the host. The build host's copies would shadow
# the user's own: the system GIO modules then fail with "undefined symbol g_task_set_static_name"
# and system libLLVM (loaded for VA-API) with "GLIBCXX_3.4.32 not found". Only the sonames are
# dropped; the hashed copies auditwheel vendored for hidapi stay, because hidapi needs them.
if sys.platform.startswith("linux"):
    HOST_PROVIDED = re.compile(
        r"^(libstdc\+\+\.so\.6|libgcc_s\.so\.1|libffi\.so\.8|"
        r"libglib-2\.0\.so\.0|libgio-2\.0\.so\.0|libgobject-2\.0\.so\.0|"
        r"libgmodule-2\.0\.so\.0|libgthread-2\.0\.so\.0|"
        r"libmount\.so\.1|libblkid\.so\.1|libselinux\.so\.1|libpcre2-8\.so\.0)$")
    a.binaries = [b for b in a.binaries if not HOST_PROVIDED.match(os.path.basename(b[0]))]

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
