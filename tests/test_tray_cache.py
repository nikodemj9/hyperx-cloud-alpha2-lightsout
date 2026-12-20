import tempfile
import unittest
from pathlib import Path

from hyperx_alpha2 import tray


class BatteryCacheTests(unittest.TestCase):
    def test_round_trip_and_bad_data(self):
        with tempfile.TemporaryDirectory() as d:
            path = Path(d) / "sub" / "tray-state.json"
            self.assertIsNone(tray.load_cached_battery(path))
            tray.save_cached_battery(52, path)
            self.assertEqual(tray.load_cached_battery(path), 52)
            path.write_text("not json")
            self.assertIsNone(tray.load_cached_battery(path))
            path.write_text('{"battery": 300}')
            self.assertIsNone(tray.load_cached_battery(path))


if __name__ == "__main__":
    unittest.main()


class PrefsTests(unittest.TestCase):
    def test_defaults_on_and_roundtrip(self):
        import tempfile
        from pathlib import Path

        from hyperx_alpha2 import tray

        with tempfile.TemporaryDirectory() as d:
            p = Path(d) / "tray-prefs.json"
            self.assertEqual(tray.load_prefs(p), {"charge_ring": True, "dark_when_off": True, "notify_blink": True})
            tray.save_prefs({"charge_ring": False, "dark_when_off": True, "notify_blink": True}, p)
            self.assertEqual(tray.load_prefs(p), {"charge_ring": False, "dark_when_off": True, "notify_blink": True})
            p.write_text("[1]")
            self.assertTrue(tray.load_prefs(p)["charge_ring"])
