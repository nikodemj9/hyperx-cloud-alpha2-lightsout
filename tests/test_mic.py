import unittest

from hyperx_alpha2 import mic

# Real replies: NGenuity capture with the mic muted, and live.
MUTED = bytes.fromhex("61 02 5a 00 01 10 00 00 00 11 00 00 80 01 10 01 00 00 00 30 00 ff ff 03") + bytes(40)
LIVE = bytes.fromhex("61 02 5a 00 00 10 00 00 00 11 00 00 80 01 10 01 00 00 00 30 00 ff ff 03") + bytes(40)


class MicTests(unittest.TestCase):
    def test_query_bytes(self):
        q = mic.build_query()
        self.assertEqual(len(q), 64)
        self.assertEqual(q[:2], b"\x60\x02")

    def test_parse_real_replies(self):
        self.assertIs(mic.parse_reply(MUTED), True)
        self.assertIs(mic.parse_reply(LIVE), False)

    def test_set_bytes_match_ngenuity(self):
        captured = bytes.fromhex("60 01 01 10 00 00 00 11 00 00 80 01 10 01") + bytes(50)
        self.assertEqual(mic.build_set(True), captured)
        self.assertEqual(mic.build_set(False), captured[:2] + b"\x00" + captured[3:])
        self.assertEqual(len(mic.build_set(True)), 64)

    def test_rejects_bad_replies(self):
        with self.assertRaises(ValueError):
            mic.parse_reply(bytes(64))
        with self.assertRaises(ValueError):
            mic.parse_reply(MUTED[:4] + b"\x07" + MUTED[5:])
        with self.assertRaises(ValueError):
            mic.parse_reply(b"\x61\x02")


if __name__ == "__main__":
    unittest.main()
