import unittest

from hyperx_alpha2 import flash


class FlashTests(unittest.TestCase):
    def test_build_read_page_request_matches_firmware_shape(self):
        request = flash.build_read_page_request(0x1D4)

        self.assertEqual(len(request), 64)
        self.assertEqual(request[:5], bytes([0x44, 0x06, 0x01, 0xD4, 0x01]))
        self.assertEqual(request[5:], b"\x00" * 59)

    def test_response_match_requires_page_echo(self):
        self.assertTrue(
            flash.response_matches_page(bytes([0x45, 0x06, 0xD4, 0x01]), 0x1D4)
        )
        self.assertFalse(
            flash.response_matches_page(bytes([0x45, 0x06, 0xD3, 0x01]), 0x1D4)
        )

    def test_decode_button_color_records_uses_firmware_byte_order(self):
        payload = bytes.fromhex(
            "5a 3c 0a 00"
            "c8 00 1e 00"
            "f0 18 ff 00"
            "00 c8 14 00"
            "00 f7 ad 00"
            "14 3c dc 00"
        ) + b"\xff" * (60 - 24)
        response = bytes([0x45, 0x06, 0xD4, 0x01]) + payload
        page = flash.page_from_read_response(response)

        records = flash.decode_button_color_records(page)

        self.assertEqual(
            [record.rgb for record in records],
            [
                (60, 10, 90),
                (0, 30, 200),
                (24, 255, 240),
                (200, 20, 0),
                (247, 173, 0),
                (60, 220, 20),
            ],
        )
        self.assertEqual(records[0].flash_offset, 0x1F104)
        self.assertEqual(records[5].flash_offset, 0x1F118)
        self.assertIn("top-left", records[0].physical_mapping)
        self.assertIn("bottom-right", records[5].physical_mapping)


if __name__ == "__main__":
    unittest.main()
