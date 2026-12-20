import threading
import time
import unittest

from hyperx_alpha2 import autostart, ringfx


class ChooseTests(unittest.TestCase):
    def test_no_effect_when_not_charging(self):
        for pct in (0, 19, 50, 100):
            self.assertIsNone(ringfx.choose(pct, False))

    def test_colour_bands(self):
        c = ringfx.choose
        self.assertEqual(c(0, True), ringfx.Effect(ringfx.RED, True))
        self.assertEqual(c(19, True), ringfx.Effect(ringfx.RED, True))
        self.assertEqual(c(20, True), ringfx.Effect(ringfx.YELLOW, True))
        self.assertEqual(c(50, True), ringfx.Effect(ringfx.YELLOW, True))
        self.assertEqual(c(51, True), ringfx.Effect(ringfx.GREEN, True))
        self.assertEqual(c(99, True), ringfx.Effect(ringfx.GREEN, True))
        self.assertEqual(c(100, True), ringfx.Effect(ringfx.GREEN, False))


class BreathTests(unittest.TestCase):
    def test_level_range_and_period(self):
        p = ringfx.BREATH_PERIOD_S
        self.assertAlmostEqual(ringfx.breath_level(0), 0.05)
        self.assertAlmostEqual(ringfx.breath_level(p / 2), 1.0)
        self.assertAlmostEqual(ringfx.breath_level(p), 0.05)
        for i in range(100):
            self.assertTrue(0 <= ringfx.breath_level(i * 0.1) <= 1)

    def test_scale_and_solid(self):
        self.assertEqual(ringfx.scale((255, 170, 0), 0.5), (128, 85, 0))
        solid = ringfx.Effect(ringfx.GREEN, False)
        self.assertEqual(ringfx.frame_color(solid, 1.234), ringfx.GREEN)


class RingFxThreadTests(unittest.TestCase):
    def test_streams_then_goes_quiet(self):
        frames, opened, closed = [], [], []

        class H:
            def close(self):
                closed.append(1)

        def open_fn():
            opened.append(1)
            return H()

        fx = ringfx.RingFx(open_fn=open_fn, send=lambda h, rgb: frames.append(rgb))
        fx.set(ringfx.Effect(ringfx.RED, True))
        time.sleep(0.3)
        self.assertGreater(len(frames), 3)
        self.assertEqual(len(opened), 1)
        fx.set(None)
        time.sleep(0.15)
        n = len(frames)
        time.sleep(0.2)
        self.assertEqual(len(frames), n)
        self.assertEqual(len(closed), 1)
        fx.stop()

    def test_recovers_when_device_missing(self):
        calls = []

        def open_fn():
            calls.append(1)
            raise SystemExit("no puck")

        fx = ringfx.RingFx(open_fn=open_fn, send=lambda h, rgb: None)
        fx.set(ringfx.Effect(ringfx.GREEN, False))
        time.sleep(0.2)
        self.assertEqual(len(calls), 1)  # retries only every 2 s
        fx.stop()


class AutostartFlagTests(unittest.TestCase):
    def test_flag_in_exec(self):
        self.assertIn("tray --charge-ring", autostart.entry(charge_ring=True))
        self.assertNotIn("charge-ring", autostart.entry())
        self.assertIn("tray --no-dark-when-off", autostart.entry(dark_when_off=False))


class DarkTests(unittest.TestCase):
    def test_dark_effect_is_black_solid(self):
        self.assertEqual(ringfx.frame_color(ringfx.DARK, 3.0), (0, 0, 0))
        self.assertFalse(ringfx.DARK.breathing)
