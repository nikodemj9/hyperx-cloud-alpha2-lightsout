import unittest

from hyperx_alpha2 import battery


def _reply(percent: int, flag: int = 0x0C) -> bytes:
    r = bytearray(64)
    r[0], r[1], r[2], r[6] = 0x51, 0x02, percent, flag
    return bytes(r)


class BatteryTests(unittest.TestCase):
    def test_query_bytes(self):
        q = battery.build_query()
        self.assertEqual(len(q), 64)
        self.assertEqual(q[:2], b"\x50\x02")

    def test_parse_real_capture(self):
        raw = bytes.fromhex("51 02 35 00 19 00 0c 0f 01 01 0a") + bytes(53)
        self.assertEqual(battery.parse_reply(raw), battery.Battery(53, False))

    def test_charging_bit(self):
        self.assertTrue(battery.parse_reply(_reply(87, 0x8C)).charging)

    def test_rejects_bad_replies(self):
        with self.assertRaises(ValueError):
            battery.parse_reply(bytes(64))
        with self.assertRaises(ValueError):
            battery.parse_reply(_reply(200))


if __name__ == "__main__":
    unittest.main()
