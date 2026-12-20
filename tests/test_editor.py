import unittest

from hyperx_alpha2 import buttons, colors, demo, editor


class ColorTests(unittest.TestCase):
    def test_hex_round_trip_and_quasar_rgb(self):
        self.assertEqual(colors.from_hex("#0091ff"), (0x00, 0x91, 0xFF))
        self.assertEqual(colors.from_hex("0091FF"), (0x00, 0x91, 0xFF))
        self.assertEqual(colors.from_hex("rgb(1, 2, 3)"), (1, 2, 3))
        self.assertEqual(colors.to_hex((0, 145, 255)), "#0091ff")
        for bad in ("", "#12345", "-fffff", "ff_ff0", "rgb(1,2,300)"):
            with self.assertRaises(ValueError, msg=bad):
                colors.from_hex(bad)

    def test_split_and_compose_keep_hue(self):
        base, level = colors.split((0x3C, 0x0A, 0x5A))
        self.assertEqual(max(base), 255)
        self.assertEqual(level, 35)
        self.assertEqual(colors.compose((255, 0, 0), 50), (128, 0, 0))
        self.assertEqual(colors.compose((255, 0, 0), 100), (255, 0, 0))

    def test_off_is_near_black_triplet(self):
        self.assertEqual(colors.compose((255, 0, 0), 0), colors.OFF_TRIPLET)
        self.assertEqual(colors.compose((255, 0, 0), 80, enabled=False), colors.OFF_TRIPLET)
        self.assertEqual(colors.split((1, 1, 1)), (colors.WHITE, 0))
        self.assertEqual(colors.split((0, 0, 0)), (colors.WHITE, 0))


class EditorTests(unittest.TestCase):
    def setUp(self):
        self.ed = editor.ButtonEditor()
        self.ed.load(demo.FACTORY_BUTTONS)

    def test_load_is_clean_and_untouched_buttons_write_back_exactly(self):
        self.assertEqual(self.ed.dirty(), [])
        self.ed.set_level(50, [2])
        self.assertEqual(self.ed.dirty(), [2])
        rgbs = self.ed.target_rgbs()
        for i in (0, 1, 3, 4, 5):
            self.assertEqual(rgbs[i], demo.FACTORY_BUTTONS[i])

    def test_brightness_keeps_hue(self):
        self.ed.set_base((255, 0, 0), [0])
        self.ed.set_level(40, [0])
        self.assertEqual(self.ed.target_rgbs()[0], (102, 0, 0))
        self.ed.set_level(100, [0])
        self.assertEqual(self.ed.target_rgbs()[0], (255, 0, 0))

    def test_disable_and_enable_restores_color(self):
        before = self.ed.target_rgbs()[1]
        self.ed.set_enabled(False, [1])
        self.assertEqual(self.ed.target_rgbs()[1], colors.OFF_TRIPLET)
        self.ed.set_enabled(True, [1])
        self.assertEqual(self.ed.dirty(), [])
        self.assertEqual(self.ed.target_rgbs()[1], before)

    def test_copy_paste_between_buttons(self):
        self.ed.copy(0)
        self.ed.paste([3, 5])
        rgbs = self.ed.target_rgbs()
        self.assertEqual(rgbs[3], demo.FACTORY_BUTTONS[0])
        self.assertEqual(rgbs[5], demo.FACTORY_BUTTONS[0])
        self.assertEqual(self.ed.dirty(), [3, 5])

    def test_selection_edits_apply_to_all_selected(self):
        self.ed.select(1)
        self.ed.select(4, add=True)
        self.assertEqual(self.ed.selected, {1, 4})
        self.ed.set_base((0, 255, 0))
        self.ed.set_level(100)
        rgbs = self.ed.target_rgbs()
        self.assertEqual(rgbs[1], (0, 255, 0))
        self.assertEqual(rgbs[4], (0, 255, 0))
        self.ed.select(4, add=True)  # shift-click again deselects
        self.assertEqual(self.ed.selected, {1})

    def test_dark_button_remembers_hue_and_level(self):
        remembered = editor.ButtonState(base=(255, 0, 0), level=60)
        rgbs = list(demo.FACTORY_BUTTONS)
        rgbs[2] = colors.OFF_TRIPLET
        self.ed.load(rgbs, [None, None, remembered])
        state = self.ed.pending[2]
        self.assertFalse(state.enabled)
        self.ed.set_enabled(True, [2])
        self.assertEqual(self.ed.target_rgbs()[2], (153, 0, 0))

    def test_all_off_and_revert(self):
        self.ed.all_off()
        self.assertEqual(self.ed.target_rgbs(), [colors.OFF_TRIPLET] * 6)
        self.ed.revert()
        self.assertEqual(self.ed.dirty(), [])

    def test_demo_backend_round_trip(self):
        backend = demo.DemoBackend(latency_s=0)
        self.ed.set_enabled(False, [0])
        backend.set_button_colors(self.ed.target_rgbs())
        self.ed.mark_saved()
        reread = editor.ButtonEditor()
        reread.load(backend.read_button_colors())
        self.assertEqual(reread.target_rgbs(), self.ed.target_rgbs())
        self.assertEqual(backend.button_writes, 1)


class StagingTests(unittest.TestCase):
    def test_staging_bytes_for_maps_black_to_off_triplet(self):
        staged = buttons.staging_bytes_for([(0, 0, 0), (1, 2, 3)] + [(9, 9, 9)] * 4)
        self.assertEqual(staged[:6], bytes([1, 1, 1, 1, 2, 3]))
        self.assertEqual(len(staged), 18)
        with self.assertRaises(ValueError):
            buttons.staging_bytes_for([(0, 0, 0)] * 5)


if __name__ == "__main__":
    unittest.main()
