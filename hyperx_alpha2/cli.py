"""Command-line interface for the puck lights-off tool."""
from __future__ import annotations

import re
import time

import click

from . import control
from . import device
from . import protocol


COLOR_PRESETS: dict[str, protocol.RGB] = {
    "red": (0xFF, 0x00, 0x00),
    "green": (0x6D, 0xD4, 0x00),  # NGenuity's preset, captured verbatim
    "blue": (0x00, 0x91, 0xFF),   # NGenuity's preset
    "white": (0xFF, 0xFF, 0xFF),
    "off": (0x00, 0x00, 0x00),
}


def parse_color(value: str) -> protocol.RGB:
    """Parse a preset name, hex color (#RRGGBB / RRGGBB), or R,G,B triplet."""
    text = value.strip()
    lower = text.lower()
    if lower in COLOR_PRESETS:
        return COLOR_PRESETS[lower]

    if "," in text:
        parts = [p.strip() for p in text.split(",")]
        if len(parts) == 3:
            try:
                rgb = tuple(int(p) for p in parts)
                if all(0 <= c <= 255 for c in rgb):
                    return rgb  # type: ignore[return-value]
            except ValueError:
                pass
        raise click.UsageError(f"invalid RGB color {value!r}; expected R,G,B with values 0..255")

    hex_str = lower.removeprefix("#")
    if re.fullmatch(r"[0-9a-f]{6}", hex_str):
        raw = int(hex_str, 16)
        return ((raw >> 16) & 0xFF, (raw >> 8) & 0xFF, raw & 0xFF)

    raise click.UsageError(
        f"unknown color {value!r}; pick one of {list(COLOR_PRESETS)}, "
        "#RRGGBB, or R,G,B"
    )


@click.group(context_settings={"help_option_names": ["-h", "--help"]})
def main() -> None:
    """Turn the HyperX Cloud Alpha 2 Wireless puck LEDs on or off.

    Examples:

        hyperx-alpha2 dump          # list HID interfaces
        hyperx-alpha2 off           # turn the dial ring dark (the main goal)
        hyperx-alpha2 color blue    # set permanent static ring color
        hyperx-alpha2 rainbow       # restore factory rainbow wave
        hyperx-alpha2 raw 44 02 00 00 00 00 ff   # send a custom report
    """


@main.command("dump")
def cmd_dump() -> None:
    """List every HID interface the puck exposes."""
    for d in device.enumerate_puck():
        print(d)


@main.command("off")
@click.option(
    "--loop",
    is_flag=True,
    help="Use the older volatile ring-frame path and keep streaming it at ~5 Hz"
    " until Ctrl+C. Not needed for the persistent brightness=0 path.",
)
@click.option(
    "--interval-ms",
    default=200,
    show_default=True,
    type=int,
    help="Stream interval when --loop is set. NGenuity's captured cadence was 14.5ms"
    " average with a 500ms worst-case gap; 200ms (5 Hz) is the comfortable middle.",
)
@click.option(
    "--with-init",
    is_flag=True,
    help="Replay NGenuity's six one-shot startup commands (reports 0x10, 0x52, 0x40,"
    " 0x20, 0x22, 0x42) before the lighting frames. One of these is likely the"
    " 'host claims lighting control' signal that stops the puck's internal animation.",
)
def cmd_off(loop: bool, interval_ms: int, with_init: bool) -> None:
    """Turn the dial ring LEDs off.

    Default path sends the persistent brightness=0 report.
    With --loop, uses the older volatile ring-frame stream until Ctrl+C.
    """
    if not loop:
        frames = []
        if with_init:
            frames.extend(protocol.build_full_init())
        frames.append(protocol.build_brightness(0))
        device.send_sequence(frames)
        click.echo("sent persistent brightness 0")
        return

    # Hold the dark state by streaming the ring-set pair NGenuity emits.
    # NGenuity's baseline-idle traffic contains both 02-00 (ring-all) AND
    # 02-01 (single-LED-0) frames. Streaming only one of them may not be enough.
    keepalive_all    = protocol.build_ring_set_all((0, 0, 0))
    keepalive_single = protocol.build_ring_set_single((0, 0, 0))
    click.echo(f"streaming off pair at {1000/interval_ms:.1f} Hz per pair, Ctrl+C to stop")
    h = device.open_vendor()
    n = 0
    try:
        if with_init:
            for f in protocol.build_full_init():
                device.send_report(h, f)
        device.send_report(h, protocol.build_lighting_handshake())
        while True:
            device.send_report(h, keepalive_all, sleep_after_ms=5)
            device.send_report(h, keepalive_single, sleep_after_ms=interval_ms)
            n += 2
            if n % 100 == 0:
                click.echo(f"  ...{n} frames sent")
    except KeyboardInterrupt:
        click.echo("\nstopped")
    finally:
        try:
            h.close()
        except Exception:
            pass


@main.command("bright")
@click.argument("level", type=click.IntRange(0, 255))
def cmd_bright(level: int) -> None:
    """Set persistent LED brightness (0..255). level=0 turns lighting off.

    Unlike the ring-color commands, brightness is persistent in firmware —
    one frame and it sticks across host disconnect. This is the recommended
    "lights off" path: `hyperx-alpha2 bright 0`.
    """
    device.send_sequence([protocol.build_brightness(level)])
    click.echo(f"sent brightness {level}")


@main.command("color")
@click.argument("name")
@click.option(
    "--volatile",
    is_flag=True,
    help="Send a volatile live frame (reverts after ~2 s) instead of writing flash.",
)
def cmd_color(name: str, volatile: bool) -> None:
    """Set the dial ring to a static color (preset, #RRGGBB, or R,G,B).

    By default, stores the 21-LED frame in flash (0x17C00) and switches the puck's
    idle effect to stored mode (M=6) so the color persists across timeouts,
    reboots, and unplugging. Use `hyperx-alpha2 rainbow` to restore the factory
    rainbow wave.
    """
    rgb = parse_color(name)
    if volatile:
        control.set_ring_color_volatile(rgb)
        click.echo(f"sent volatile color {name} = RGB{rgb}")
        return

    control.set_ring_color(rgb)
    click.echo(f"stored permanent color {name} = RGB{rgb}")


@main.command("rainbow")
@click.option(
    "--period",
    default=0,
    show_default=True,
    type=click.IntRange(0, 65535),
    help="Effect step period (0 keeps current; factory default is 50, lower is faster).",
)
def cmd_rainbow(period: int) -> None:
    """Restore the factory rainbow wave ring mode (M=3). Writes flash."""
    control.set_ring_rainbow(period=period)
    if period:
        click.echo(f"restored rainbow wave (period={period})")
    else:
        click.echo("restored rainbow wave")


@main.command("listen")
@click.option("--all", "show_all", is_flag=True, help="Also show the vendor interface's periodic noise.")
def cmd_listen(show_all: bool) -> None:
    """Print input reports from every puck interface (find mute/volume/battery events).

    Press the mute button, turn the volume dial, etc. Only reports that differ
    from the previous one on the same interface are shown. Ctrl+C to stop.
    """
    last: dict[int, bytes] = {}
    t0 = time.monotonic()

    def on_report(iface: int, data: bytes) -> None:
        if not show_all and last.get(iface) == data:
            return
        last[iface] = data
        click.echo(f"{time.monotonic() - t0:8.2f}s  iface {iface}  [{len(data):2d}]  {data.hex(' ')}")

    click.echo("Listening on all puck interfaces; press buttons on the headset/puck. Ctrl+C to stop.")
    try:
        device.listen_all(on_report)
    except KeyboardInterrupt:
        pass


@main.command("battery")
@click.option("--raw", is_flag=True, help="Also print the raw 64-byte reply (to check the charging bit).")
def cmd_battery(raw: bool) -> None:
    """Print the headset battery percent (read-only query; headset must be on)."""
    try:
        b = control.read_battery()
    except TimeoutError:
        raise click.ClickException("no reply: is the headset on and connected?")
    click.echo(f"{b.percent}%" + (" (charging)" if b.charging else ""))
    if raw:
        click.echo(b.raw[:16].hex(" "))


@main.command("mic")
@click.argument(
    "action",
    type=click.Choice(["status", "mute", "unmute", "toggle"]),
    default="status",
    required=False,
)
def cmd_mic(action: str) -> None:
    """Show or change the headset mic mute (headset must be on).

    Examples:

        hyperx-alpha2 mic            # print muted / live
        hyperx-alpha2 mic mute
        hyperx-alpha2 mic toggle
    """
    try:
        if action == "status":
            muted = control.read_mic_muted()
        elif action == "toggle":
            muted = control.toggle_mic_muted()
        else:
            muted = control.set_mic_muted(action == "mute")
    except (TimeoutError, RuntimeError) as e:
        raise click.ClickException(f"{e} (is the headset on and connected?)")
    click.echo("muted" if muted else "live")


@main.command("tray")
@click.option("--notify", is_flag=True, help="Show desktop notifications for mute changes and low battery.")
@click.option(
    "--charge-ring/--no-charge-ring",
    default=None,
    help="While charging, breathe the ring red (<20%), yellow (<=50%) or green; solid green at 100%. "
    "Default: the saved tray option (on).",
)
@click.option(
    "--dark-when-off/--no-dark-when-off",
    default=None,
    help="Keep the dial ring dark while the headset is off or disconnected. Default: the saved tray option (on).",
)
def cmd_tray(notify: bool, charge_ring: bool | None, dark_when_off: bool | None) -> None:
    """Show headset mic mute state and battery in the system tray (Linux and Windows, needs PyQt6).

    Mute and battery are queried at startup and every 30 s, and mute button
    presses update the icon immediately.
    """
    from . import tray

    lock = tray.acquire_single_instance()  # noqa: F841  (held until the process exits)
    if lock is None:
        raise click.ClickException("the tray is already running")
    raise SystemExit(tray.run(notify=notify, charge_ring=charge_ring, dark_when_off=dark_when_off))


@main.command("info")
def cmd_info() -> None:
    """Print the device identifier and whether the headset is connected (read-only)."""
    try:
        i = control.read_info()
    except TimeoutError:
        raise click.ClickException("no reply from the puck")
    click.echo(f"device id: {i.serial}")
    try:
        connected = control.read_connected()
    except (TimeoutError, ValueError):
        click.echo("headset: unknown")
    else:
        click.echo("headset: " + ("connected" if connected else "not connected"))


@main.command("autostart")
@click.argument("action", type=click.Choice(["enable", "disable", "status"]), default="status", required=False)
@click.option("--notify", is_flag=True, help="Start the tray with desktop notifications.")
@click.option("--charge-ring/--no-charge-ring", default=None, help="Force the charging ring effect on or off.")
@click.option("--dark-when-off/--no-dark-when-off", default=None, help="Force the dark-when-off ring on or off.")
def cmd_autostart(action: str, notify: bool, charge_ring: bool | None, dark_when_off: bool | None) -> None:
    """Start the tray icon at login (Linux: ~/.config/autostart/; Windows: the per-user Run key)."""
    from . import autostart

    if action == "enable":
        click.echo(f"autostart enabled: {autostart.enable(notify, charge_ring=charge_ring, dark_when_off=dark_when_off)}")
    elif action == "disable":
        click.echo("autostart disabled" if autostart.disable() else "autostart was not enabled")
    else:
        click.echo("enabled" if autostart.is_enabled() else "disabled")


@main.command("ringfx")
@click.argument("percent", type=click.IntRange(0, 100))
@click.option("--seconds", default=10.0, show_default=True, type=float, help="How long to show it.")
def cmd_ringfx(percent: int, seconds: float) -> None:
    """Preview the charging ring effect for a battery PERCENT (volatile, writes no flash)."""
    from . import ringfx

    effect = ringfx.choose(percent, True)
    fx = ringfx.RingFx()
    fx.set(effect)
    click.echo(f"{percent}% charging: {'breathing' if effect.breathing else 'solid'} RGB{effect.color}")
    try:
        time.sleep(seconds)
    except KeyboardInterrupt:
        pass
    finally:
        fx.stop()


@main.command("raw")
@click.argument("bytes_hex", nargs=-1, required=True)
def cmd_raw(bytes_hex: tuple[str, ...]) -> None:
    """Send a raw 64-byte report (pass each byte as a hex pair).

    Example: hyperx-alpha2 raw 44 02 00 00 ff 00 00
    """
    try:
        data = bytes(int(b, 16) for b in bytes_hex)
    except ValueError as e:
        raise click.UsageError(f"bad hex byte: {e}")
    padded = protocol._pad(data)
    device.send_sequence([padded])
    click.echo(f"sent {len(bytes_hex)} bytes ({len(padded)}B padded)")


if __name__ == "__main__":
    main()
