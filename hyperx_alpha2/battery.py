"""Headset battery query (read-only): `50 02` -> `51 02 PP 00 xx 00 FF ...`.

The puck relays the query to the headset. PP is the battery percent and bit 7 of
byte 6 is the charging flag. Layout from HaloBattery PR #127 via the hypershit
project, and checked on a real puck (reply byte 2 matched the phone's reading).
Raises TimeoutError if the headset is off or out of range.
"""
from __future__ import annotations

from dataclasses import dataclass, field

from . import device

QUERY_CMD = 0x50
QUERY_SUB = 0x02
TIMEOUT_MS = 1000


@dataclass(frozen=True)
class Battery:
    percent: int
    charging: bool
    raw: bytes = field(default=b"", compare=False, repr=False)


def build_query() -> bytes:
    return bytes([QUERY_CMD, QUERY_SUB]) + bytes(62)


def parse_reply(reply: bytes) -> Battery:
    if len(reply) < 7 or reply[0] != QUERY_CMD + 1 or reply[1] != QUERY_SUB:
        raise ValueError(f"not a battery reply: {reply[:8].hex(' ')}")
    if reply[2] > 100:
        raise ValueError(f"battery percent out of range: {reply[2]}")
    return Battery(percent=reply[2], charging=bool(reply[6] & 0x80), raw=bytes(reply))


def read(h) -> Battery:
    """Query the battery on an open vendor handle."""
    answer = device.request(h, build_query(), expect_reply=True, timeout_ms=TIMEOUT_MS)
    if answer is None:
        raise TimeoutError("no battery reply")
    return parse_reply(answer)
