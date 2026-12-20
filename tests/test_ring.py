import unittest
from unittest import mock

from click.testing import CliRunner

from hyperx_alpha2 import cli, protocol, ring


def _ack(cmd: int, sub: int, status: int = 0x01) -> bytes:
    buf = bytearray(64)
    buf[0] = 0xFF
    buf[1] = status
    buf[0x0E] = cmd
    buf[0x0F] = sub
    return bytes(buf)


def _reply(cmd: int, sub: int, payload: bytes = b"") -> bytes:
    buf = bytearray(64)
    buf[0] = (cmd + 1) & 0xFF
    buf[1] = sub
    buf[2 : 2 + len(payload)] = payload
    return bytes(buf)


class _FakeHidDevice:
    def __init__(self, responder):
        self.writes: list[bytes] = []
        self._queue: list[bytes] = []
        self._responder = responder

    def write(self, report: bytes) -> int:
        self.writes.append(bytes(report))
        self._queue.extend(self._responder(bytes(report)))
        return len(report)

    def read(self, size: int, timeout_ms: int = 1000) -> bytes:
        if not self._queue:
            return b""
        return self._queue.pop(0)[:size]


class RingTests(unittest.TestCase):
    def test_set_static_color_full_sequence_and_skips_async_events(self):
        noise = bytes([0xFB, 0x13, 0x00, 0x57]) + b"\x00" * 60

        def responder(req: bytes) -> list[bytes]:
            cmd, sub = req[0], req[1]
            if (cmd, sub) == (0x44, 0x03):
                return [noise, _ack(0x44, 0x03)]
            if (cmd, sub) == (0x44, 0x04):
                lo, hi = req[2], req[3]
                return [_reply(0x44, 0x04, bytes([lo, hi, 0x00])), noise, _ack(0x44, 0x04)]
            if (cmd, sub) == (0x44, 0x05):
                return [_ack(0x44, 0x05), _reply(0x44, 0x05, bytes([0x00, 0x02]))]
            if (cmd, sub) == (0x42, 0x02):
                return [_ack(0x42, 0x02)]
            raise AssertionError(f"unexpected request {cmd:02x} {sub:02x}")

        dev = _FakeHidDevice(responder)
        ring.set_static_color(dev, (0x00, 0x91, 0xFF))

        self.assertEqual(len(dev.writes), 5)
        self.assertEqual(dev.writes[0][:6], bytes([0x44, 0x03, 0x01, 0x02, 0x00, 0x01]))
        self.assertEqual(dev.writes[1][:4], bytes([0x44, 0x04, 0x00, 0x00]))
        self.assertEqual(dev.writes[1][4:], bytes([0x00, 0x91, 0xFF]) * 20)
        self.assertEqual(dev.writes[2][:7], bytes([0x44, 0x04, 0x01, 0x00, 0x00, 0x91, 0xFF]))
        self.assertEqual(dev.writes[3][:2], bytes([0x44, 0x05]))
        self.assertEqual(dev.writes[4][:7], bytes([0x42, 0x02, 0x01, 0x00, 0x06, 0x00, 0x00]))

    def test_set_static_color_aborts_when_flash_packet_refused(self):
        def responder(req: bytes) -> list[bytes]:
            cmd, sub = req[0], req[1]
            if (cmd, sub) == (0x44, 0x03):
                return [_ack(0x44, 0x03)]
            if (cmd, sub) == (0x44, 0x04):
                return [_ack(0x44, 0x04), _reply(0x44, 0x04, bytes([req[2], req[3], 0x01]))]
            raise AssertionError(f"unexpected request {cmd:02x} {sub:02x}")

        dev = _FakeHidDevice(responder)
        with self.assertRaises(RuntimeError):
            ring.set_static_color(dev, (0x00, 0x91, 0xFF))

        self.assertEqual(len(dev.writes), 2)

    def test_rejected_ack_raises_runtime_error(self):
        dev = _FakeHidDevice(lambda req: [_ack(req[0], req[1], status=0x02)])
        with self.assertRaises(RuntimeError):
            ring.set_mode(dev, protocol.RingMode.STORED)

    def test_missing_ack_raises_timeout_error(self):
        dev = _FakeHidDevice(lambda _req: [])
        with self.assertRaises(TimeoutError):
            ring.stored_animation_packets(dev)

    def test_read_stored_frame_none_and_populated(self):
        empty_dev = _FakeHidDevice(
            lambda _req: [_ack(0x44, 0x05), _reply(0x44, 0x05, bytes([0xFF, 0xFF]))]
        )
        self.assertIsNone(ring.read_stored_frame(empty_dev))

        def responder(req: bytes) -> list[bytes]:
            if req[:2] == bytes([0x44, 0x05]):
                return [_ack(0x44, 0x05), _reply(0x44, 0x05, bytes([0x00, 0x02]))]
            if req[:5] == bytes([0x44, 0x06, 0x01, 0x00, 0x00]):
                return [_reply(0x44, 0x06, bytes([0x00, 0x00]) + bytes([1, 2, 3]) * 20)]
            if req[:5] == bytes([0x44, 0x06, 0x01, 0x01, 0x00]):
                return [_reply(0x44, 0x06, bytes([0x01, 0x00, 4, 5, 6]))]
            raise AssertionError(f"unexpected request {req[:5].hex()}")

        dev = _FakeHidDevice(responder)
        leds = ring.read_stored_frame(dev)
        self.assertEqual(leds, [(1, 2, 3)] * 20 + [(4, 5, 6)])


class CliRingTests(unittest.TestCase):
    def test_cli_color_blue_defaults_to_permanent(self):
        runner = CliRunner()
        with mock.patch("hyperx_alpha2.cli.control.set_ring_color") as set_perm:
            res = runner.invoke(cli.main, ["color", "blue"])
        self.assertEqual(res.exit_code, 0, res.output)
        set_perm.assert_called_once_with((0x00, 0x91, 0xFF))

    def test_cli_color_hex_and_rgb_and_volatile(self):
        runner = CliRunner()
        with mock.patch("hyperx_alpha2.cli.control.set_ring_color") as set_perm:
            res_hex = runner.invoke(cli.main, ["color", "#112233"])
            res_rgb = runner.invoke(cli.main, ["color", "10,20,30"])
        self.assertEqual(res_hex.exit_code, 0, res_hex.output)
        self.assertEqual(res_rgb.exit_code, 0, res_rgb.output)
        self.assertEqual(
            set_perm.call_args_list,
            [mock.call((0x11, 0x22, 0x33)), mock.call((10, 20, 30))],
        )

        with mock.patch("hyperx_alpha2.cli.control.set_ring_color_volatile") as set_vol:
            res_vol = runner.invoke(cli.main, ["color", "blue", "--volatile"])
        self.assertEqual(res_vol.exit_code, 0, res_vol.output)
        set_vol.assert_called_once_with((0x00, 0x91, 0xFF))

    def test_cli_rainbow_restores_mode(self):
        runner = CliRunner()
        with mock.patch("hyperx_alpha2.cli.control.set_ring_rainbow") as set_rainbow:
            res = runner.invoke(cli.main, ["rainbow", "--period", "40"])
        self.assertEqual(res.exit_code, 0, res.output)
        set_rainbow.assert_called_once_with(period=40)


if __name__ == "__main__":
    unittest.main()
