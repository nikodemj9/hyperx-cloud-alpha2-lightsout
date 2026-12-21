<div align="center">
  <img src="assets/icon.svg" width="96" alt="">
  <h1>HyperX Alpha 2 LightsOut</h1>
  <p>Turn off (or recolor) the LEDs on the HyperX Cloud Alpha 2 Wireless control puck — on Linux and Windows, without NGenuity.</p>
</div>

The official HyperX NGenuity app only exposes the dial-ring brightness slider, never
the six action-button LEDs, and it doesn't run on Linux at all. This project talks to
the puck's HID protocol directly so you can:

- Turn the **dial ring** off or set its brightness (persists in firmware).
- Set **per-button LED colors** or darken them (persists to flash, reversible).
- Read the headset's **battery level** and **mic mute state**, and **mute or unmute
  the mic from the PC**, from the CLI or a Linux **system tray icon**.

Available as a small **GUI** or a **CLI**, on Linux and Windows, with the tray icon on
both.

> This is a fork of [peroxy/hyperx-cloud-alpha2-lightsout](https://github.com/peroxy/hyperx-cloud-alpha2-lightsout)
> (MIT). It replaces the Tkinter GUI with a NiceGUI app and adds the headset battery,
> mic mute status and control, and the Linux tray icon. Credit for the original puck
> protocol work and the CLI goes to its author.

> Only the wireless **control puck** is supported (USB ID `03f0:08be`). Settings are
> written to the puck and persist across reboots and unplugging.

## Install

Tagged releases ship a Linux `.deb` and a Windows installer
(`hyperx-alpha2-lightsout-<version>-setup.exe`) on the GitHub Releases page. You can also
run it from source (below) or [build your own](#build-from-source).

### Windows installer
Run the `-setup.exe`. It installs for your user only (no admin rights), adds Start menu
entries, and by default starts the tray icon at sign-in. Double-clicking the app opens the
color settings; the tray runs from `hyperx-alpha2-lightsout.exe --tray`. The installer is not code-signed,
so SmartScreen shows "Windows protected your PC": click **More info → Run anyway**.

### Run from source (CLI or GUI)
The CLI works anywhere Python 3.9+ runs; the GUI needs Python 3.11+:

```bash
git clone https://github.com/nikodemj9/hyperx-cloud-alpha2-lightsout.git
cd hyperx-cloud-alpha2-lightsout
python -m venv .venv && . .venv/bin/activate    # Windows: .venv\Scripts\Activate.ps1
pip install -r requirements.txt

python -m hyperx_alpha2.cli off                 # CLI: ring off
python gui/app.py                               # GUI (native window)
python gui/app.py --browser                     # GUI in your web browser
python gui/app.py --demo                        # try the GUI without a puck
```

### Linux: device access
Install the udev rule so the puck can be used without root, and be in the `plugdev`
group it grants access to:

```bash
sudo cp udev/99-hyperx-alpha2.rules /etc/udev/rules.d/
sudo udevadm control --reload-rules && sudo udevadm trigger
sudo usermod -aG plugdev $USER      # then log out/in; replug the puck
```

## Usage

### GUI
Built with [NiceGUI](https://nicegui.io), shown in a native window.

- **Buttons:** a 2×3 grid that matches the puck. Each tile has an on/off switch and
  its own brightness slider. The brightness scales the button's color without
  changing its hue, so you don't have to pick darker shades of black to dim it.
- **Color editor:** a spectrum picker, hex input and palette. They edit the selected
  button; Shift/Ctrl-click tiles to edit several at once.
- **Copy/paste:** copy a button's color and brightness, then paste it onto other
  buttons (or "Paste to selected").
- **Apply:** edits are staged, marked "unsaved", and written to the puck in one
  flash write when you press **Apply to puck**. **Revert** discards them, and
  **Factory colors** stages the original colors.
- **Dial ring:** global brightness (applied when you release the slider), a static
  color with live preview and **Save color to puck**, or the factory rainbow wave
  with an adjustable speed.

The hue and brightness of buttons you switch off are remembered in
`~/.config/hyperx-alpha2-lightsout/settings.json` (`%APPDATA%` on Windows), because
the puck only stores near-black for them.

### CLI

```bash
python -m hyperx_alpha2.cli off            # dial ring off (persistent)
python -m hyperx_alpha2.cli bright 50      # ring brightness 0..255
python -m hyperx_alpha2.cli color blue     # permanent static ring color (flash)
python -m hyperx_alpha2.cli rainbow        # restore factory rainbow wave
python -m hyperx_alpha2.cli dump           # list the puck's HID interfaces
```

Headset status and mic mute (the headset must be on and connected):

```bash
python -m hyperx_alpha2.cli battery        # e.g. "53%" or "87% (charging)"
python -m hyperx_alpha2.cli mic            # print "muted" or "live"
python -m hyperx_alpha2.cli mic mute       # also: unmute, toggle (prints the state read back)
python -m hyperx_alpha2.cli info           # device id and whether the headset is connected
python -m hyperx_alpha2.cli tray           # system tray icon (Linux), see below
python -m hyperx_alpha2.cli autostart enable   # start the tray at login (Linux); also: disable, status
python -m hyperx_alpha2.cli ringfx 35      # preview the charging ring effect for 35% (10 s)
python -m hyperx_alpha2.cli listen         # print raw puck reports (Linux), for debugging
```

These only read from the puck, except `mic mute|unmute|toggle`, which sends the same
mute command NGenuity does. That command only changes the headset's mute state; this
tool doesn't write anything to flash for it, and whether the headset keeps it across a
power cycle hasn't been checked. They were developed and tested on Linux; `battery` and `mic`
use the same HID access as the rest of the CLI, but haven't been tried on Windows.

### Tray icon (Linux and Windows)

```bash
python -m hyperx_alpha2.cli tray           # add --notify for desktop notifications
```

On Windows the icon is in the notification area (the `^` overflow). `autostart enable`
writes the same per-user Run entry as the installer's start-at-sign-in option.

Shows a headset icon with a boom mic (white = live, red with a slash = muted, grey =
not read yet, dim with a "−" badge = headset off or disconnected), with the
mic state and battery percent in the tooltip and menu, and a **Mute mic / Unmute mic**
menu item. Mute and battery are read at startup, after the headset reconnects and
every 30 seconds; pressing the headset's mute button updates the icon immediately.
The last battery value is cached in
`~/.config/hyperx-alpha2-lightsout/tray-state.json` and shown as "last seen" until the
headset reports it. `--notify` adds a desktop notification when mute changes and a
one-time "battery low" warning at 15%.

The tray menu also has **Color settings…**, which opens the GUI window (the tray
leaves the puck alone while it is open), and two checkable options: **Charging
indicator on ring** and **Dark ring when headset is off**. Both are on by default and
are saved in `~/.config/hyperx-alpha2-lightsout/tray-prefs.json` (`%APPDATA%\hyperx-alpha2-lightsout` on
Windows). Running `python gui/app.py` on Linux or Windows starts in the tray; pass
`--window` (or `--browser`, `--demo`) to open the window directly.

**Blink ring on new notification** (Linux only for now, on by default there) flashes the ring blue three
times when a desktop notification arrives. It watches the session bus with
`dbus-monitor` (Ubuntu: `sudo apt install dbus-bin` if missing), ignores updates to
existing notifications and the tray's own toasts, skips GNOME Do Not Disturb, and
waits 3 s between flashes. It also flashes while the headset is off, since the ring is
driven by the puck. Only the sending app's name is read, never the text.

The charging indicator makes the dial ring show the charge while the headset is
charging: breathing red below 20%, breathing yellow up to 50%, breathing green above
that, and solid green at 100%. These are live frames streamed from the tray (about 25
per second, like NGenuity); nothing is written to flash, and the ring returns to its
stored mode a couple of seconds after charging stops or the tray quits. Try the
colors with `ringfx PERCENT`. `--no-charge-ring` and `--no-dark-when-off` turn an option off for one run.

The dark-ring option keeps the ring dark while the headset is off or disconnected, by
streaming black live frames (one per second) from the tray. Nothing is written to
flash, so the ring goes back to normal once the tray quits or the headset returns.

It needs PyQt6 (installed with the GUI requirements on Linux and by `requirements.txt` on
Windows) and a tray host.
On GNOME that means the AppIndicator extension (Ubuntu:
`gnome-shell-extension-appindicator`). If the puck is attached to a virtual machine,
Linux can't see it and the tray shows the last known state until it comes back.

## Protocol notes

Everything here was reverse engineered from USB captures; byte layouts for the puck's
vendor interface (interface 2, usage page `0xFF13`, 64-byte reports):

| Message | Bytes | Meaning |
|---|---|---|
| Device info query | `10 01` → `11 01 <ASCII id> 00 …` | identifier string; the rest of the reply is not decoded |
| Connection query | `52 01` → `53 01 CC` | `01` = headset connected (the `00` case has not been captured) |
| Battery query | `50 02` → `51 02 PP 00 xx 00 FF …` | `PP` = percent, bit 7 of byte 6 = charging |
| Mic state query | `60 02` → `61 02 5A 00 MM 10 00 00 …` | `MM` = `01` muted, `00` live |
| Mic mute set | `60 01 MM 10 00 00 00 11 00 00 80 01 10 01` | acked only, no event is sent back |
| Event: mute button | `FB 0D 01` / `FB 0D 00` | muted / live |
| Event: battery | `FB 13 00 PP` | percent, sent when it changes |
| Event: charger | `FB 09 01` / `FB 09 00` | plugged in / unplugged |
| Event: headset | `FB 0A 01` / `FB 0A 00` | connected / powered off |
| Event: volume dial | `FB 19 NN` | dial position |

The other bytes of the `61 02` reply and the other `FB` codes (`0E`, `10`, `17`, `18`,
`1A`, `1D`) are not decoded. The battery query layout is also documented by the
[HaloBattery](https://github.com/HeyOkay/HaloBattery) project; the rest comes from
captures of NGenuity talking to the puck. Use `listen` to see the events yourself.

## Build from source

Standalone binaries are built with [PyInstaller](https://pyinstaller.org) (it cannot
cross-compile — build each OS on that OS):

```bash
pip install pyinstaller
pyinstaller hyperx-alpha2-gui.spec         # -> dist/hyperx-alpha2-lightsout(.exe)
```

On Windows, `packaging\build-exe.ps1` builds the exe and then the installer with
[Inno Setup 6](https://jrsoftware.org/isinfo.php) (`choco install innosetup`):

```powershell
powershell -ExecutionPolicy Bypass -File packaging\build-exe.ps1 -Version 0.2.0
# -> dist\hyperx-alpha2-lightsout-0.2.0-setup.exe
```

To build the Linux `.deb` (binary + udev rule + menu icon + launcher), see the
packaging steps in [`packaging/`](packaging/build-deb.sh). Installing it also installs
the udev rule and adds you to `plugdev`.

The Windows installer and exe are unsigned, so SmartScreen shows "Windows protected your
PC" → click **More info → Run anyway**.

## Notes

- Button LEDs can't be set to pure black `(0,0,0)` (a firmware quirk skips it); the
  app uses near-black `(1,1,1)` for "off", which is visually dark.
- Button color changes write to flash. They're reversible — the bundled default-color
  backup restores the factory colors ("Factory colors" in the GUI).

## License

MIT — see [LICENSE](LICENSE).
