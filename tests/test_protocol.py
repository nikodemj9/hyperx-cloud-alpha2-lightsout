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

    def test_ring_flash_open_matches_firmware_shape(self):
        report = protocol.build_ring_flash_open(1, 2)

        self.assertEqual(len(report), 64)
        self.assertEqual(report[:6], bytes([0x44, 0x03, 0x01, 0x02, 0x00, 0x01]))
        self.assertEqual(report[6:], b"\x00" * 58)

    def test_ring_flash_packets_cover_all_21_leds(self):
        blue = (0x00, 0x91, 0xFF)
        leds = protocol.normalize_ring_colors(blue)
        self.assertEqual(len(leds), 21)

        p0 = protocol.build_ring_flash_packet(0, leds[:20])
        p1 = protocol.build_ring_flash_packet(1, leds[20:])

        self.assertEqual(len(p0), 64)
        self.assertEqual(p0[:4], bytes([0x44, 0x04, 0x00, 0x00]))
        self.assertEqual(p0[4:], bytes([0x00, 0x91, 0xFF]) * 20)

        self.assertEqual(len(p1), 64)
        self.assertEqual(p1[:7], bytes([0x44, 0x04, 0x01, 0x00, 0x00, 0x91, 0xFF]))
        self.assertEqual(p1[7:], b"\x00" * 57)

    def test_ring_flash_packet_rejects_signature_sector(self):
        with self.assertRaises(ValueError):
            protocol.build_ring_flash_packet(0x200, [(1, 2, 3)])

    def test_set_ring_mode_stored_and_rainbow(self):
        stored = protocol.build_set_ring_mode(protocol.RingMode.STORED)
        self.assertEqual(len(stored), 64)
        self.assertEqual(stored[:7], bytes([0x42, 0x02, 0x01, 0x00, 0x06, 0x00, 0x00]))
        self.assertEqual(stored[7:], b"\x00" * 57)

        rainbow = protocol.build_set_ring_mode(protocol.RingMode.RAINBOW, period=50)
        self.assertEqual(len(rainbow), 64)
        self.assertEqual(rainbow[:7], bytes([0x42, 0x02, 0x01, 0x00, 0x03, 0x32, 0x00]))
        self.assertEqual(rainbow[7:], b"\x00" * 57)

    def test_read_stored_animation_header(self):
        report = protocol.build_read_stored_animation_header()
        self.assertEqual(len(report), 64)
        self.assertEqual(report[:2], bytes([0x44, 0x05]))
        self.assertEqual(report[2:], b"\x00" * 62)


if __name__ == "__main__":
    unittest.main()
