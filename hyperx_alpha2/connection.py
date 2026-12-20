"""Headset connection query (read-only): `52 01` -> `53 01 CC`.

NGenuity sends this at startup; the reply was `53 01 01` with the headset on.
CC is read as 01 = connected, 00 = not connected. The "00" case has not been
seen in a capture. A TimeoutError means the puck did not answer at all.
"""
from __future__ import annotations

from . import device

QUERY_CMD = 0x52
QUERY_SUB = 0x01
TIMEOUT_MS = 1000


def build_query() -> bytes:
    return bytes([QUERY_CMD, QUERY_SUB]) + bytes(62)


def parse_reply(reply: bytes) -> bool:
    if len(reply) < 3 or reply[0] != QUERY_CMD + 1 or reply[1] != QUERY_SUB:
        raise ValueError(f"not a connection reply: {reply[:8].hex(' ')}")
    if reply[2] not in (0, 1):
        raise ValueError(f"unexpected connection value: {reply[2]:#04x}")
    return reply[2] == 1


def read(h) -> bool:
    answer = device.request(h, build_query(), expect_reply=True, timeout_ms=TIMEOUT_MS)
    if answer is None:
        raise TimeoutError("no connection reply")
    return parse_reply(answer)
