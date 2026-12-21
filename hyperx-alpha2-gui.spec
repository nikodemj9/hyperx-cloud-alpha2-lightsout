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

# On Linux the app only needs Qt Widgets, the WebEngine view (pywebview), D-Bus for the tray and
# the Qt core/GUI stack. Everything else that PyQt6's hooks pull in (Quick3D, Multimedia/FFmpeg,
# Designer, sensors, ...) is dropped below; the sizes are the bulk of the .deb.
LINUX = sys.platform.startswith("linux")
QT_PY_EXCLUDES = [
    "PyQt6.QtBluetooth", "PyQt6.QtDesigner", "PyQt6.QtHelp", "PyQt6.QtMultimedia",
    "PyQt6.QtMultimediaWidgets", "PyQt6.QtNfc", "PyQt6.QtQuick3D", "PyQt6.QtQuickControls2",
    "PyQt6.QtRemoteObjects", "PyQt6.QtSensors", "PyQt6.QtSerialPort", "PyQt6.QtSpatialAudio",
    "PyQt6.QtSql", "PyQt6.QtStateMachine", "PyQt6.QtSvg", "PyQt6.QtSvgWidgets",
    "PyQt6.QtTest", "PyQt6.QtTextToSpeech", "PyQt6.QtWebEngineQuick", "PyQt6.QtWebSockets",
    "PyQt6.QtXml",
] if LINUX else []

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
    excludes=QT_PY_EXCLUDES,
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

if LINUX:
    # Qt libraries the app's Python modules, the kept Qt plugins and QtWebEngine link against
    # (ldd closure from the kept modules and plugins). Everything else under Qt6/lib is dropped.
    QT_LIB_KEEP = {
        "libQt6Concurrent.so.6", "libQt6Core.so.6", "libQt6DBus.so.6",
        "libQt6EglFSDeviceIntegration.so.6", "libQt6Gui.so.6", "libQt6Help.so.6",
        "libQt6Network.so.6", "libQt6OpenGL.so.6", "libQt6OpenGLWidgets.so.6",
        "libQt6Positioning.so.6", "libQt6PrintSupport.so.6", "libQt6Qml.so.6",
        "libQt6QmlMeta.so.6", "libQt6QmlModels.so.6", "libQt6QmlWorkerScript.so.6",
        "libQt6Quick.so.6", "libQt6QuickWidgets.so.6", "libQt6Sql.so.6", "libQt6Svg.so.6",
        "libQt6WaylandClient.so.6", "libQt6WebChannel.so.6", "libQt6WebEngineCore.so.6",
        "libQt6WebEngineWidgets.so.6", "libQt6Widgets.so.6", "libQt6WlShellIntegration.so.6",
        "libQt6XcbQpa.so.6",
    }
    QT_PLUGIN_DROP = {"assetimporters", "designer", "geometryloaders", "multimedia",
                      "networkinformation", "position", "qmllint", "qmlls", "renderers",
                      "renderplugins", "scxmldatamodel", "sceneparsers", "sensors",
                      "sqldrivers", "texttospeech", "webview"}
    FFMPEG_LIB = re.compile(r"^lib(avcodec|avformat|avutil|avfilter|avdevice|swresample|swscale|postproc)\.so")

    def _drop_qt(dest):
        d = dest.replace("\\", "/")
        base = os.path.basename(d)
        if "/Qt6/lib/" in "/" + d and base.startswith("libQt6") and base not in QT_LIB_KEEP:
            return True
        if FFMPEG_LIB.match(base):
            return True
        if "/Qt6/plugins/" in "/" + d and d.split("/Qt6/plugins/", 1)[1].split("/")[0] in QT_PLUGIN_DROP:
            return True
        if "/Qt6/qml/" in "/" + d:
            return True
        if "/Qt6/translations/" in "/" + d and not d.endswith("qtwebengine_locales/en-US.pak"):
            return True
        return base == "qtwebengine_devtools_resources.pak"

    a.binaries = [b for b in a.binaries if not _drop_qt(b[0])]
    a.datas = [x for x in a.datas if not _drop_qt(x[0])]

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
