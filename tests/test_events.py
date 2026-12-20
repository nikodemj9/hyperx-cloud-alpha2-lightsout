import unittest
from unittest import mock

from hyperx_alpha2 import events


def _report(code: int, value: int) -> bytes:
    return bytes([0xFB, code, value]) + bytes(61)


class ParseEventTests(unittest.TestCase):
    def test_mute_on_and_off(self):
        self.assertIs(events.mute_state(events.parse_event(_report(0x0D, 1))), True)
        self.assertIs(events.mute_state(events.parse_event(_report(0x0D, 0))), False)

    def test_volume_is_not_mute(self):
        ev = events.parse_event(_report(0x19, 0x10))
        self.assertEqual(ev, events.Event(0x19, 0x10))
        self.assertIsNone(events.mute_state(ev))

    def test_other_reports_ignored(self):
        self.assertIsNone(events.parse_event(bytes([0xFF, 0x01]) + bytes(62)))
        self.assertIsNone(events.parse_event(b""))
        self.assertIsNone(events.mute_state(events.Event(0x0D, 7)))


class BatteryTests(unittest.TestCase):
    def test_battery_percent(self):
        ev = events.parse_event(bytes([0xFB, 0x13, 0x00, 0x34]) + bytes(60))
        self.assertEqual(events.battery_percent(ev), 52)
        self.assertIsNone(events.mute_state(ev))

    def test_battery_out_of_range_ignored(self):
        ev = events.parse_event(bytes([0xFB, 0x13, 0x00, 0xFF]) + bytes(60))
        self.assertIsNone(events.battery_percent(ev))

    def test_charging_and_connected(self):
        self.assertIs(events.charging_state(events.parse_event(_report(0x09, 1))), True)
        self.assertIs(events.charging_state(events.parse_event(_report(0x09, 0))), False)
        self.assertIs(events.connected_state(events.parse_event(_report(0x0A, 1))), True)
        self.assertIs(events.connected_state(events.parse_event(_report(0x0A, 0))), False)
        self.assertIsNone(events.charging_state(events.parse_event(_report(0x0D, 1))))


class WatcherTests(unittest.TestCase):
    def test_dispatches_events_and_retries_after_unplug(self):
        got: list[events.Event] = []
        calls = {"n": 0}

        def fake_listen(cb, *, stop, interfaces):
            calls["n"] += 1
            self.assertEqual(list(interfaces), [events.EVENT_INTERFACE])
            if calls["n"] == 1:
                cb(2, _report(0x0D, 1))
                cb(2, bytes([0xFF]) + bytes(63))  # ignored
                raise OSError("unplugged")
            cb(2, _report(0x0D, 0))
            while not stop():
                pass

        with mock.patch.object(events.device, "listen_all", fake_listen):
            w = events.Watcher(got.append, retry_s=0.01)
            w.start()
            for _ in range(200):
                if len(got) >= 2:
                    break
                events.time.sleep(0.01)
            w.stop()

        self.assertEqual([events.mute_state(e) for e in got], [True, False])


if __name__ == "__main__":
    unittest.main()
