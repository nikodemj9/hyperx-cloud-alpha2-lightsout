"""Read-only helpers for the puck's firmware flash-report protocol."""
from __future__ import annotations

import time
from dataclasses import dataclass

PAGE_SIZE = 0x40
FLASH_BASE = 0x17C00
RESP_HEADER_BYTES = 4

READ_REPORT_LEN = 64
FLASH_READ_CMD = bytes([0x44, 0x06, 0x01])
FLASH_READ_RESP = bytes([0x45, 0x06])

BUTTON_COLOR_PAGE = 0x1D4
BUTTON_COLOR_FLASH = FLASH_BASE + BUTTON_COLOR_PAGE * PAGE_SIZE
BUTTON_COLOR_RECORD_OFFSET = 4
BUTTON_COLOR_RECORD_SIZE = 4
BUTTON_COLOR_RECORDS = 6

BUTTON_COLOR_PHYSICAL_MAP = (
    "top-left button (observed purple)",
    "top-middle button (observed dark blue)",
    "top-right button (observed blue/cyan)",
    "bottom-left button (color-match red/orange)",
    "bottom-middle button (color-match yellow)",
    "bottom-right button (color-match green)",
)


@dataclass(frozen=True)
class ButtonColorRecord:
    index: int
    flash_offset: int
    raw: bytes
    rgb: tuple[int, int, int]
    physical_mapping: str


def flash_addr_for_page(page: int) -> int:
    return FLASH_BASE + page * PAGE_SIZE


def build_read_page_request(page: int) -> bytes:
    if not 0 <= page <= 0xFFFF:
        raise ValueError(f"page out of range: {page:#x}")
    lo = page & 0xFF
    hi = (page >> 8) & 0xFF
    return FLASH_READ_CMD + bytes([lo, hi]) + b"\x00" * (READ_REPORT_LEN - 5)


def response_matches_page(resp: bytes, page: int) -> bool:
    if len(resp) < RESP_HEADER_BYTES:
        return False
    lo = page & 0xFF
    hi = (page >> 8) & 0xFF
    return resp[:RESP_HEADER_BYTES] == FLASH_READ_RESP + bytes([lo, hi])


def read_page_response(
    h,
    page: int,
    *,
    max_retries: int = 4,
    attempt_timeout_s: float = 1.0,
    read_timeout_ms: int = 100,
) -> bytes | None:
    """Return the matching 0x45 06 response for one 0x44 06 01 read request."""
    from . import device

    req = build_read_page_request(page)

    for _ in range(max_retries):
        device.send_report(h, req)
        deadline = time.monotonic() + attempt_timeout_s
        while time.monotonic() < deadline:
            resp = device.read_report(h, READ_REPORT_LEN, timeout_ms=read_timeout_ms)
            if not resp:
                continue
            if response_matches_page(resp, page):
                return resp
    return None


def read_page(
    h,
    page: int,
    *,
    max_retries: int = 4,
    attempt_timeout_s: float = 1.0,
    read_timeout_ms: int = 100,
) -> bytes | None:
    """Return flash bytes 4..63 for a page, or None when no response matched."""
    resp = read_page_response(
        h,
        page,
        max_retries=max_retries,
        attempt_timeout_s=attempt_timeout_s,
        read_timeout_ms=read_timeout_ms,
    )
    if resp is None:
        return None
    return resp[RESP_HEADER_BYTES:READ_REPORT_LEN]


def page_from_read_response(resp: bytes) -> bytes:
    if len(resp) < READ_REPORT_LEN:
        raise ValueError(f"expected {READ_REPORT_LEN}-byte response, got {len(resp)}")
    return b"\x00" * RESP_HEADER_BYTES + resp[RESP_HEADER_BYTES:READ_REPORT_LEN]


def button_color_record_offsets() -> list[int]:
    return [
        BUTTON_COLOR_RECORD_OFFSET + index * BUTTON_COLOR_RECORD_SIZE
        for index in range(BUTTON_COLOR_RECORDS)
    ]


def build_zeroed_button_color_page(page: bytes) -> bytes:
    """Return a copy of page 0x1D4 with only the six button records zeroed."""
    if len(page) != PAGE_SIZE:
        raise ValueError(f"expected {PAGE_SIZE} page bytes, got {len(page)}")

    patched = bytearray(page)
    for offset in button_color_record_offsets():
        patched[offset : offset + BUTTON_COLOR_RECORD_SIZE] = (
            b"\x00" * BUTTON_COLOR_RECORD_SIZE
        )
    return bytes(patched)


def decode_button_color_records(page: bytes) -> list[ButtonColorRecord]:
    if len(page) < PAGE_SIZE:
        raise ValueError(f"expected at least {PAGE_SIZE} page bytes, got {len(page)}")

    records: list[ButtonColorRecord] = []
    for index in range(BUTTON_COLOR_RECORDS):
        offset = BUTTON_COLOR_RECORD_OFFSET + index * BUTTON_COLOR_RECORD_SIZE
        raw = bytes(page[offset : offset + BUTTON_COLOR_RECORD_SIZE])
        # Firmware maps flash bytes +5/+6/+4 to RGB, so each record stores B,R,G.
        rgb = (raw[1], raw[2], raw[0])
        records.append(
            ButtonColorRecord(
                index=index,
                flash_offset=BUTTON_COLOR_FLASH + offset,
                raw=raw,
                rgb=rgb,
                physical_mapping=BUTTON_COLOR_PHYSICAL_MAP[index],
            )
        )
    return records
