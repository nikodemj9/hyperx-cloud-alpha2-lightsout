"""Headset mic mute state query (read-only): `60 02` -> `61 02 5A 00 MM 10 00 00 ...`.

MM (reply byte 4) is 01 when the mic is muted and 00 when live. Found in NGenuity
startup captures and checked on a real puck with the mic muted and live. The
matching setter is `60 01 MM 10 00 00 00 11 00 00 80 01 10 01` (seen when NGenuity
toggles mute; the puck acks it and sends no `FB 0D` event, so it is not used here).
The remaining reply bytes are unidentified.
Raises TimeoutError if the headset is off or out of range.
"""
from __future__ import annotations

from . import device

QUERY_CMD = 0x60
QUERY_SUB = 0x02
TIMEOUT_MS = 1000
MUTE_BYTE = 4


def build_query() -> bytes:
    return bytes([QUERY_CMD, QUERY_SUB]) + bytes(62)


def parse_reply(reply: bytes) -> bool:
    """True if muted, False if live."""
    if len(reply) <= MUTE_BYTE or reply[0] != QUERY_CMD + 1 or reply[1] != QUERY_SUB:
        raise ValueError(f"not a mic state reply: {reply[:8].hex(' ')}")
    if reply[MUTE_BYTE] not in (0, 1):
        raise ValueError(f"unexpected mute value: {reply[MUTE_BYTE]:#04x}")
    return reply[MUTE_BYTE] == 1


SET_CMD = 0x60
SET_SUB = 0x01
# Constant tail NGenuity sends after the mute byte (from captures; meaning unknown).
SET_TAIL = bytes([0x10, 0x00, 0x00, 0x00, 0x11, 0x00, 0x00, 0x80, 0x01, 0x10, 0x01])


def build_set(muted: bool) -> bytes:
    """`60 01 MM 10 00 00 00 11 00 00 80 01 10 01` — NGenuity's mic mute setter."""
    return (bytes([SET_CMD, SET_SUB, 1 if muted else 0]) + SET_TAIL).ljust(64, b"\x00")


def set_muted(h, muted: bool) -> None:
    """Mute or unmute the mic. The puck only acks (no FB 0D event); read back to confirm."""
    device.request(h, build_set(muted), expect_reply=False, timeout_ms=TIMEOUT_MS)


def read(h) -> bool:
    """Query the mic mute state on an open vendor handle (True = muted)."""
    answer = device.request(h, build_query(), expect_reply=True, timeout_ms=TIMEOUT_MS)
    if answer is None:
        raise TimeoutError("no mic state reply")
    return parse_reply(answer)
