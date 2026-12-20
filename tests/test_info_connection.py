import tempfile
import unittest
from pathlib import Path

from hyperx_alpha2 import autostart, connection, info

# Real startup replies from an NGenuity capture.
INFO = bytes.fromhex(
    "11 01 43 31 56 35 32 37 30 35 57 42 00 00 00 00 00 00 00 12 61 01 00 f0 03 be 09 00"
) + bytes(36)
CONNECTED = bytes([0x53, 0x01, 0x01]) + bytes(61)


class InfoTests(unittest.TestCase):
    def test_query_bytes(self):
        self.assertEqual(info.build_query()[:2], b"\x10\x01")
        self.assertEqual(len(info.build_query()), 64)

    def test_parse_real_reply(self):
        self.assertEqual(info.parse_reply(INFO).serial, "C1V52705WB")

    def test_rejects_bad_reply(self):
        with self.assertRaises(ValueError):
            info.parse_reply(bytes(64))


class ConnectionTests(unittest.TestCase):
    def test_query_bytes(self):
        self.assertEqual(connection.build_query()[:2], b"\x52\x01")

    def test_parse(self):
        self.assertIs(connection.parse_reply(CONNECTED), True)
        self.assertIs(connection.parse_reply(CONNECTED[:2] + b"\x00" + CONNECTED[3:]), False)

    def test_rejects_bad(self):
        with self.assertRaises(ValueError):
            connection.parse_reply(bytes(64))
        with self.assertRaises(ValueError):
            connection.parse_reply(CONNECTED[:2] + b"\x05" + CONNECTED[3:])


class AutostartTests(unittest.TestCase):
    def test_enable_disable(self):
        with tempfile.TemporaryDirectory() as d:
            p = Path(d) / "autostart" / "x.desktop"
            self.assertFalse(autostart.is_enabled(p))
            autostart.enable(notify=True, path=p)
            self.assertTrue(autostart.is_enabled(p))
            text = p.read_text()
            self.assertIn("hyperx_alpha2.cli tray --notify", text)
            self.assertTrue(text.startswith("[Desktop Entry]"))
            self.assertTrue(autostart.disable(p))
            self.assertFalse(autostart.disable(p))
