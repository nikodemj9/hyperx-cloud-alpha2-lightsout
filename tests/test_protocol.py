import unittest

from hyperx_alpha2 import protocol


class ProtocolTests(unittest.TestCase):
    def test_brightness_zero_matches_captured_off_report(self):
        report = protocol.build_brightness(0)

        self.assertEqual(len(report), 64)
        self.assertEqual(report[:5], bytes([0x40, 0x01, 0x00, 0x00, 0x00]))
        self.assertEqual(report[5:], b"\x00" * 59)

    def test_brightness_max_matches_captured_startup_report(self):
        report = protocol.build_brightness(255)

        self.assertEqual(len(report), 64)
        self.assertEqual(report[:5], bytes([0x40, 0x01, 0x00, 0x00, 0xFF]))
        self.assertEqual(report[5:], b"\x00" * 59)

    def test_ring_all_frame_is_full_64_byte_report(self):
        report = protocol.build_ring_set_all((0xFF, 0x00, 0x00))

        self.assertEqual(len(report), 64)
        self.assertEqual(report[:4], bytes([0x44, 0x02, 0x00, 0x00]))
        self.assertEqual(report[4:], bytes([0xFF, 0x00, 0x00]) * 20)

    def test_ring_single_frame_pads_after_one_rgb_triplet(self):
        report = protocol.build_ring_set_single((0x00, 0x91, 0xFF))

        self.assertEqual(len(report), 64)
        self.assertEqual(report[:7], bytes([0x44, 0x02, 0x01, 0x00, 0x00, 0x91, 0xFF]))
        self.assertEqual(report[7:], b"\x00" * 57)


if __name__ == "__main__":
    unittest.main()
