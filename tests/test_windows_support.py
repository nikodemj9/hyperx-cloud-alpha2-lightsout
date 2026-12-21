import os
import sys
import unittest
from pathlib import Path
from unittest import mock

from hyperx_alpha2 import autostart, notifwatch, paths


class ConfigDirTests(unittest.TestCase):
    def test_linux_uses_xdg_config_home(self):
        if not sys.platform.startswith("linux"):
            self.skipTest("XDG path is Linux-specific")
        with mock.patch.dict(os.environ, {"XDG_CONFIG_HOME": "/tmp/xdg-test"}):
            self.assertEqual(paths.config_dir(), Path("/tmp/xdg-test") / "hyperx-alpha2-lightsout")

    def test_windows_uses_appdata(self):
        with mock.patch.object(paths.sys, "platform", "win32"), mock.patch.dict(
            os.environ, {"APPDATA": r"C:\Users\me\AppData\Roaming"}
        ):
            self.assertEqual(
                paths.config_dir(), Path(r"C:\Users\me\AppData\Roaming") / "hyperx-alpha2-lightsout"
            )


class WindowsAutostartTests(unittest.TestCase):
    def test_packaged_app_runs_with_no_arguments(self):
        cmd = autostart.windows_command(frozen=True, exe=r"C:\Program Files\HyperX\hyperx-alpha2-lightsout.exe")
        self.assertEqual(cmd, r'"C:\Program Files\HyperX\hyperx-alpha2-lightsout.exe" --tray')

    def test_source_install_uses_pythonw_and_the_tray_command(self):
        exe = r"C:\Venvs\hx\Scripts\python.exe"
        with mock.patch.object(Path, "exists", return_value=False):
            cmd = autostart.windows_command(True, False, None, frozen=False, exe=exe)
        self.assertEqual(cmd, exe + " -m hyperx_alpha2.cli tray --notify --no-charge-ring")

    def test_source_install_prefers_pythonw_when_present(self):
        exe = r"C:\Venvs\hx\Scripts\python.exe"
        with mock.patch.object(Path, "exists", return_value=True):
            cmd = autostart.windows_command(frozen=False, exe=exe)
        self.assertEqual(cmd, r"C:\Venvs\hx\Scripts\pythonw.exe -m hyperx_alpha2.cli tray")


class NotifyAvailabilityTests(unittest.TestCase):
    def test_blink_needs_linux_and_dbus_monitor(self):
        with mock.patch.object(notifwatch.sys, "platform", "win32"), mock.patch.object(
            notifwatch.shutil, "which", return_value="/usr/bin/dbus-monitor"
        ):
            self.assertFalse(notifwatch.available())


if __name__ == "__main__":
    unittest.main()


class FakeHid:
    """Stands in for hid.device: returns queued reports, then nothing."""

    opened: list = []

    def __init__(self):
        self.queue: list[list[int]] = []
        self.closed = False

    def open_path(self, path):
        FakeHid.opened.append(path)

    def set_nonblocking(self, v):
        pass

    def read(self, size, timeout_ms=0):
        return self.queue.pop(0) if self.queue else []

    def close(self):
        self.closed = True


class HidapiListenerTests(unittest.TestCase):
    def test_reads_only_wanted_interfaces_and_closes(self):
        from hyperx_alpha2 import device

        infos = [
            device.DeviceInfo(0, 0x01, 0, b"path0", "", ""),
            device.DeviceInfo(2, 0xFF13, 0, b"path2", "", ""),
        ]
        handles = []

        def make():
            h = FakeHid()
            h.queue = [[0xFB, 0x0D, 1] + [0] * 61] if not handles else []
            handles.append(h)
            return h

        calls = {"n": 0}

        def stop():
            calls["n"] += 1
            return calls["n"] > 3

        got = []
        with mock.patch.object(device, "enumerate_puck", return_value=infos), mock.patch.object(
            device.hid, "device", side_effect=make
        ):
            device._listen_hidapi(lambda i, d: got.append((i, d[:3])), stop=stop, interfaces=[2])
        self.assertEqual(FakeHid.opened[-1:], [b"path2"])  # interface 0 was skipped
        self.assertEqual(got, [(2, bytes([0xFB, 0x0D, 1]))])
        self.assertTrue(handles[0].closed)
