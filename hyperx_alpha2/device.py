"""Device I/O — open the puck's vendor-control HID interface and write reports.

Works identically on Windows (HID#... path) and Linux (/dev/hidraw* path) because
hidapi abstracts the platform difference. The only thing that matters is picking
the right interface: usage_page 0xFF13, interface_number 2.
"""
from __future__ import annotations

import os
import re
import select
import sys
import time
from dataclasses import dataclass
from pathlib import Path
from typing import Callable, Iterable

import hid

VID = 0x03F0
PID = 0x08BE

# Interface 2 is the vendor channel — 917-byte report descriptor, 64-byte reports.
VENDOR_INTERFACE = 2
VENDOR_USAGE_PAGE = 0xFF13


class HidrawDevice:
    """Minimal read/write/close wrapper for Linux /dev/hidrawN."""

    def __init__(self, path: bytes):
        self.path = path.decode(errors="replace")
        self.fd = os.open(self.path, os.O_RDWR | os.O_CLOEXEC)

    def write(self, report: bytes) -> int:
        return os.write(self.fd, report)

    def read(self, size: int, timeout_ms: int = 1000) -> bytes:
        timeout_s = timeout_ms / 1000.0
        readable, _, _ = select.select([self.fd], [], [], timeout_s)
        if not readable:
            return b""
        return os.read(self.fd, size)

    def close(self) -> None:
        os.close(self.fd)


@dataclass
class DeviceInfo:
    interface_number: int
    usage_page: int
    usage: int
    path: bytes
    manufacturer: str
    product: str

    def __str__(self) -> str:
        return (
            f"iface={self.interface_number}  "
            f"usage_page=0x{self.usage_page:04x}  usage=0x{self.usage:04x}  "
            f"path={self.path.decode(errors='replace')}"
        )


def enumerate_puck() -> list[DeviceInfo]:
    """Return every HID interface the puck exposes (4 of them)."""
    out: list[DeviceInfo] = []
    for d in hid.enumerate(VID, PID):
        out.append(
            DeviceInfo(
                interface_number=d["interface_number"],
                usage_page=d["usage_page"],
                usage=d["usage"],
                path=d["path"],
                manufacturer=d.get("manufacturer_string") or "",
                product=d.get("product_string") or "",
            )
        )
    return out


def find_vendor_interface() -> DeviceInfo:
    """Locate iface 2 (usage_page 0xFF13) — the vendor-control HID."""
    candidates = [
        d for d in enumerate_puck()
        if d.interface_number == VENDOR_INTERFACE
        and d.usage_page in (VENDOR_USAGE_PAGE, 0)
    ]
    if not candidates:
        raise SystemExit(
            "Puck vendor-control interface (iface=2) not found.\n"
            "Is the puck plugged in? On Linux, is your user in the plugdev group\n"
            "and is /etc/udev/rules.d/99-hyperx-alpha2.rules installed?"
        )
    return candidates[0]


def _linux_hidraw_path_for_interface(interface_number: int) -> bytes | None:
    """Find /dev/hidrawN for the puck interface via sysfs.

    Ubuntu's apt hidapi binding can enumerate paths like "1-1.2:1.2" that open
    through USB permissions. Opening the corresponding /dev/hidrawN is the path
    our udev rule controls.
    """
    hidraw_root = Path("/sys/class/hidraw")
    if not hidraw_root.exists():
        return None

    needle = f":1.{interface_number}/"
    for node in hidraw_root.glob("hidraw*"):
        try:
            resolved = f"{(node / 'device').resolve()}/"
            uevent = (node / "device" / "uevent").read_text(errors="replace")
        except OSError:
            continue
        if needle not in resolved:
            continue
        if "0003:000003f0:000008be" not in uevent.lower():
            continue
        return f"/dev/{node.name}".encode()
    return None


def open_vendor():
    """Open the vendor-control HID interface for writing reports.

    Returns a hidapi `hid.device` instance with `.write()` and `.close()`.
    """
    info = find_vendor_interface()
    h = hid.device()
    hidraw_path = _linux_hidraw_path_for_interface(info.interface_number)
    open_path = hidraw_path or info.path
    try:
        h.open_path(open_path)
        return h
    except OSError as e:
        if hidraw_path is not None:
            try:
                return HidrawDevice(hidraw_path)
            except OSError as hidraw_error:
                e = hidraw_error
                open_path = hidraw_path
        path = open_path.decode(errors="replace")
        raise SystemExit(
            f"failed to open puck vendor interface: iface={info.interface_number}, "
            f"usage_page=0x{info.usage_page:04x}, path={path!r}: {e}\n"
            "On Linux this is usually a /dev/hidraw permission problem. Check:\n"
            "  ls -l /dev/hidraw*\n"
            "  id -nG\n"
            "Then replug the puck after installing the udev rule, or run once with sudo "
            "to confirm permissions are the blocker."
        ) from e


def puck_hidraw_nodes() -> dict[int, str]:
    """Map USB interface number -> /dev/hidrawN for every HID interface of the puck (Linux)."""
    out: dict[int, str] = {}
    root = Path("/sys/class/hidraw")
    if not root.exists():
        return out
    for node in sorted(root.glob("hidraw*")):
        try:
            resolved = str((node / "device").resolve())
            uevent = (node / "device" / "uevent").read_text(errors="replace").lower()
        except OSError:
            continue
        if "0003:000003f0:000008be" not in uevent:
            continue
        m = re.search(r":1\.(\d+)/", resolved + "/")
        if m:
            out[int(m.group(1))] = f"/dev/{node.name}"
    return out


def listen_all(
    on_report: Callable[[int, bytes], None],
    *,
    stop: Callable[[], bool] = lambda: False,
    interfaces: Iterable[int] | None = None,
) -> None:
    """Read input reports from the puck interfaces and call on_report(iface, data).

    Read-only: nothing is written to the device. On Linux this reads the hidraw nodes;
    elsewhere (Windows) it uses hidapi. `interfaces` limits which USB interfaces are
    opened (default: all). Raises OSError if the device disappears while listening.
    """
    if not sys.platform.startswith("linux"):
        return _listen_hidapi(on_report, stop=stop, interfaces=interfaces)
    nodes = puck_hidraw_nodes()
    if interfaces is not None:
        wanted = set(interfaces)
        nodes = {i: p for i, p in nodes.items() if i in wanted}
    if not nodes:
        raise SystemExit("No puck hidraw nodes found (is the puck plugged in? Linux only).")
    fds: dict[int, int] = {}
    try:
        for iface, path in nodes.items():
            try:
                fds[os.open(path, os.O_RDONLY | os.O_CLOEXEC)] = iface
            except OSError as e:
                print(f"warning: cannot open {path} (iface {iface}): {e}")
        if not fds:
            raise SystemExit("Could not open any puck interface; check udev permissions.")
        while not stop():
            readable, _, _ = select.select(list(fds), [], [], 0.5)
            for fd in readable:
                on_report(fds[fd], os.read(fd, 256))
    finally:
        for fd in fds:
            os.close(fd)


def _listen_hidapi(
    on_report: Callable[[int, bytes], None],
    *,
    stop: Callable[[], bool] = lambda: False,
    interfaces: Iterable[int] | None = None,
) -> None:
    """listen_all() for hidapi platforms (Windows): poll each interface without blocking."""
    wanted = None if interfaces is None else set(interfaces)
    handles: list[tuple[int, "hid.device"]] = []
    try:
        for info in enumerate_puck():
            if wanted is not None and info.interface_number not in wanted:
                continue
            h = hid.device()
            try:
                h.open_path(info.path)
                h.set_nonblocking(True)
            except OSError as e:
                print(f"warning: cannot open puck interface {info.interface_number}: {e}")
                continue
            handles.append((info.interface_number, h))
        if not handles:
            raise SystemExit("Could not open any puck interface (is the puck plugged in?).")
        while not stop():
            data_seen = False
            for iface, h in handles:
                data = h.read(64)
                if data:
                    data_seen = True
                    on_report(iface, bytes(data))
            if not data_seen:
                time.sleep(0.02)
    finally:
        for _, h in handles:
            h.close()


def send_report(h, report: bytes, *, sleep_after_ms: int = 5) -> None:
    """Write a 64-byte HID output report and pause briefly between writes.

    The NGenuity capture shows ~30-35 ms between OUT URBs during init bursts;
    5 ms is a comfortable lower bound and stops the firmware from dropping
    back-to-back writes. Adjust upward if individual frames start being lost.
    """
    if len(report) != 64:
        raise ValueError(f"expected 64-byte report, got {len(report)}")
    written = h.write(report)
    if written < 0:
        raise OSError(f"hid_write returned {written}")
    if sleep_after_ms:
        time.sleep(sleep_after_ms / 1000.0)


def read_report(h, size: int = 64, timeout_ms: int = 1000) -> bytes:
    """Read one HID input report and return it as bytes.

    Both hidapi and the direct hidraw fallback expose a `.read(size,
    timeout_ms=...)` method. hidapi returns a list of integers; hidraw returns
    bytes. Normalize both so read-only tools can share the device backend.
    """
    if size <= 0:
        raise ValueError(f"read size must be positive, got {size}")
    report = h.read(size, timeout_ms=timeout_ms)
    if not report:
        return b""
    return bytes(report)


def request(
    h,
    report: bytes,
    *,
    expect_reply: bool = False,
    reply_matches: Callable[[bytes], bool] | None = None,
    timeout_ms: int = 500,
) -> bytes | None:
    """Send a 64-byte report and wait for its `FF 01` ack (and optional reply).

    Unrelated input reports (such as async headset events) are skipped while
    waiting, as are replies that `reply_matches` (if given) rejects. Raises RuntimeError on a non-0x01 ack and TimeoutError on timeout.
    """
    send_report(h, report, sleep_after_ms=0)
    cmd, sub = report[0], report[1]
    reply_cmd = (cmd + 1) & 0xFF
    deadline = time.monotonic() + timeout_ms / 1000.0
    acked = False
    answer: bytes | None = None

    while not (acked and (answer is not None or not expect_reply)):
        remaining_ms = int((deadline - time.monotonic()) * 1000)
        if remaining_ms <= 0:
            raise TimeoutError(f"no reply to command {cmd:02x} {sub:02x}")
        resp = read_report(h, 64, timeout_ms=remaining_ms)
        if not resp:
            raise TimeoutError(f"no reply to command {cmd:02x} {sub:02x}")
        if len(resp) >= 16 and resp[0] == 0xFF and resp[0x0E] == cmd and resp[0x0F] == sub:
            if resp[1] != 0x01:
                raise RuntimeError(
                    f"command {cmd:02x} {sub:02x} rejected by the device (status={resp[1]:#04x})"
                )
            acked = True
        elif (
            expect_reply
            and len(resp) >= 2
            and resp[0] == reply_cmd
            and resp[1] == sub
            and (reply_matches is None or reply_matches(resp))
        ):
            answer = resp

    return answer


def send_sequence(reports: Iterable[bytes]) -> None:
    """Open the device, send each report in order, close."""
    h = open_vendor()
    try:
        for r in reports:
            send_report(h, r)
    finally:
        try:
            h.close()
        except Exception:
            pass


if __name__ == "__main__":
    # Smoke test: enumerate
    for d in enumerate_puck():
        print(d)
    print()
    print("vendor iface:", find_vendor_interface())
