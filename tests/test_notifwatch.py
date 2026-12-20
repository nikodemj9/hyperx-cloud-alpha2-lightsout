import unittest

from hyperx_alpha2 import notifwatch, ringfx

SAMPLE = """\
method call time=1.1 sender=:1.76 -> destination=:1.5 serial=44 path=/org/freedesktop/Notifications; interface=org.freedesktop.Notifications; member=Notify
   string "Slack"
   uint32 0
   string "slack"
   string "New message"
   string "hello"
   array [
   ]
signal time=1.2 sender=:1.5 -> destination=(null destination) serial=9 path=/x; interface=org.x; member=Y
   string "ignored"
method call time=2.0 sender=:1.76 -> destination=:1.5 serial=45 path=/org/freedesktop/Notifications; interface=org.freedesktop.Notifications; member=Notify
   string "Volume"
   uint32 17
   string ""
method call time=3.0 sender=:1.76 -> destination=:1.5 serial=46 path=/org/freedesktop/Notifications; interface=org.freedesktop.Notifications; member=GetCapabilities
"""


class ParseTests(unittest.TestCase):
    def test_parse_notify_calls(self):
        got = list(notifwatch.parse_stream(SAMPLE.splitlines(keepends=True)))
        self.assertEqual(got, [notifwatch.Notification("Slack", 0), notifwatch.Notification("Volume", 17)])


class PulseTests(unittest.TestCase):
    def test_three_flashes_then_over(self):
        p = ringfx.Pulse((1, 2, 3), start=0.0)
        self.assertEqual(ringfx.pulse_color(p, 0.1), (1, 2, 3))
        self.assertEqual(ringfx.pulse_color(p, 0.3), (0, 0, 0))
        self.assertEqual(ringfx.pulse_color(p, 1.1), (1, 2, 3))  # third flash
        self.assertIsNone(ringfx.pulse_color(p, 1.5))
        self.assertIsNone(ringfx.pulse_color(p, -0.1))


class PulseThreadTests(unittest.TestCase):
    def test_pulse_sends_flashes_then_stops(self):
        import time

        frames = []

        class H:
            def close(self):
                pass

        fx = ringfx.RingFx(open_fn=H, send=lambda h, rgb: frames.append(rgb))
        fx.pulse((9, 9, 9), times=1)
        time.sleep(0.8)
        self.assertIn((9, 9, 9), frames)
        self.assertIn((0, 0, 0), frames)
        n = len(frames)
        time.sleep(0.2)
        self.assertEqual(len(frames), n)
        fx.stop()
