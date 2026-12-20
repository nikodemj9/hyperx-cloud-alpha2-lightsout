"""Device info query (read-only): `10 01` -> `11 01 <ASCII id> 00 ...`.

NGenuity sends this first at startup. In captures the reply starts with the
device's identifier string (e.g. `C1V52705WB`) followed by bytes that are not
decoded yet; they are returned raw. The puck answers it itself, so it may work
even while the headset is off (not verified).
"""
from __future__ import annotations

from dataclasses import dataclass

from . import device

QUERY_CMD = 0x10
QUERY_SUB = 0x01
TIMEOUT_MS = 1000
ID_START = 2
ID_MAX_END = 18  # the string sits in bytes 2..17 and is NUL-padded


@dataclass(frozen=True)
class Info:
    serial: str
    raw: bytes  # the whole 64-byte reply, for the undecoded fields


def build_query() -> bytes:
    return bytes([QUERY_CMD, QUERY_SUB]) + bytes(62)


def parse_reply(reply: bytes) -> Info:
    if len(reply) < ID_START + 1 or reply[0] != QUERY_CMD + 1 or reply[1] != QUERY_SUB:
        raise ValueError(f"not a device info reply: {reply[:8].hex(' ')}")
    text = reply[ID_START:ID_MAX_END].split(b"\x00", 1)[0]
    return Info(serial=text.decode("ascii", errors="replace"), raw=bytes(reply))


def read(h) -> Info:
    answer = device.request(h, build_query(), expect_reply=True, timeout_ms=TIMEOUT_MS)
    if answer is None:
        raise TimeoutError("no device info reply")
    return parse_reply(answer)
