<div align="center">
  <img src="assets/icon.svg" width="96" alt="">
  <h1>HyperX Alpha 2 LightsOut</h1>
  <p>Control the LEDs on the HyperX Cloud Alpha 2 Wireless control puck, and see your headset's battery and mic state, on Linux and Windows. No NGenuity needed.</p>
</div>

The official NGenuity app only lets you change the dial ring's brightness. It can't
touch the six action-button LEDs, and it doesn't run on Linux. LightsOut talks to the
puck directly so you can:

- Turn the **dial ring** off, or set its brightness. The setting stays on the puck.
- Set a **color for each action button**, or dim them. You can switch them back to the
  factory colors at any time.
- See the headset's **battery level** and whether the **mic is muted**, and mute or
  unmute the mic from your PC.

It comes as a small **window** (the color editor), a **command line tool**, and on
Linux a **system tray icon**.

> Only the wireless **control puck** is supported (USB ID `03f0:08be`). Settings are
> written to the puck and survive reboots and unplugging.

> This is a fork of [peroxy/hyperx-cloud-alpha2-lightsout](https://github.com/peroxy/hyperx-cloud-alpha2-lightsout)
> (MIT). Credit for the original puck protocol work and the CLI goes to its author.

## Install

### Linux (Ubuntu / Debian)

Tagged releases ship a `.deb` on the [GitHub Releases](https://github.com/nikodemj9/hyperx-cloud-alpha2-lightsout/releases)
page:

```bash
sudo apt install ./hyperx-alpha2-lightsout_<version>_amd64.deb
```

Then log out and back in. The tray icon starts at login. On GNOME you need the
AppIndicator extension (`gnome-shell-extension-appindicator` on Ubuntu) for the tray
icon to show.

The package installs a udev rule, so the puck works without root. It also adds you to
the `plugdev` group. Replug the puck after installing.

### Windows installer

Tagged releases ship a Windows installer, `hyperx-alpha2-lightsout-<version>-setup.exe`,
on the [GitHub Releases](https://github.com/nikodemj9/hyperx-cloud-alpha2-lightsout/releases)
page. Run it. It installs for your user only (no admin rights), adds Start menu entries,
and by default starts the tray icon at sign-in. Double-click the tray icon to open the
color settings.

The installer isn't code-signed, so SmartScreen shows "Windows protected your PC". Click
**More info → Run anyway**.

### Run from source (Windows and Linux)

The command line tool works on Python 3.9+. The window needs Python 3.11+:

```powershell
git clone https://github.com/nikodemj9/hyperx-cloud-alpha2-lightsout.git
cd hyperx-cloud-alpha2-lightsout
python -m venv .venv
.venv\Scripts\Activate.ps1
pip install -r requirements.txt

python gui/app.py                  # the color editor window
python -m hyperx_alpha2.cli off    # command line
```

On Linux, activate the venv with `. .venv/bin/activate` instead. Running from source also
needs the udev rule so the puck works without root:

```bash
sudo cp udev/99-hyperx-alpha2.rules /etc/udev/rules.d/
sudo udevadm control --reload-rules && sudo udevadm trigger
sudo usermod -aG plugdev $USER      # then log out/in; replug the puck
```

Try the window without a puck: `python gui/app.py --demo`.

## Usage

### Color editor (window)

Built with [NiceGUI](https://nicegui.io) and shown in a native window.

- **Buttons:** a 2×3 grid that matches the puck. Each tile has an on/off switch and its
  own brightness slider. Brightness scales the color without changing its hue, so you
  don't need to pick a darker shade to dim a button.
- **Color editor:** a spectrum picker, hex input and palette. Shift- or Ctrl-click tiles
  to edit several at once.
- **Copy and paste:** copy one button's color and brightness, then paste it onto others
  (or "Paste to selected").
- **Apply:** edits are staged and marked "unsaved" until you press **Apply to puck**,
  which writes them in one go. **Revert** discards them. **Factory colors** stages the
  original colors.
- **Dial ring:** global brightness (applied when you release the slider), a static color
  with live preview and **Save color to puck**, or the factory rainbow wave with an
  adjustable speed.

Button colors you've switched off are remembered in
`~/.config/hyperx-alpha2-lightsout/settings.json` (`%APPDATA%` on Windows), because the
puck only stores near-black for them.

On Linux, `python gui/app.py` starts in the tray. Pass `--window` to open the window
directly, `--browser` to open it in your web browser, or `--demo` to try it without a
puck.

### Tray icon (Linux and Windows)

The tray icon shows the headset's state. On Windows it's in the notification area (the `^`
overflow):

- **White:** mic is live.
- **Red with a slash:** mic is muted.
- **Grey:** not read yet.
- **Dim with a "−" badge:** headset is off or disconnected.

The tooltip and menu show the mic state and battery percent. Use the **Mute mic /
Unmute mic** item to change the mic. Pressing the headset's mute button updates the
icon right away. Battery and mic state refresh at startup, after the headset reconnects,
and every 30 seconds. The last battery reading is kept and shown as "last seen" until
the headset reports again.

The menu also has:

- **Color settings…**: opens the color editor. The tray leaves the puck alone while it's open.
- **Charging indicator on ring**: the dial ring shows the charge while the headset
  charges. Breathing red below 20%, yellow up to 50%, green above that, and solid green
  at 100%.
- **Dark ring when headset is off**: keeps the ring dark while the headset is off or
  disconnected.

Both options are on by default. Their settings are saved in
`~/.config/hyperx-alpha2-lightsout/tray-prefs.json` (`%APPDATA%\hyperx-alpha2-lightsout` on
Windows). The ring effects are temporary:
nothing is written to the puck's memory, and the ring returns to its stored mode a few
seconds after the tray quits or the effect ends.

Start the tray at login with `python -m hyperx_alpha2.cli autostart enable`. The `.deb`
and the Windows installer do this for you. On Windows, `autostart enable` writes the same
per-user Run entry as the installer.

**Blink ring on new notification** (on by default) flashes the ring blue three times
when a desktop notification arrives. It only reads the name of the app that sent it,
never the text. It skips GNOME Do Not Disturb and waits 3 seconds between flashes. On
Ubuntu it needs `dbus-bin` (`sudo apt install dbus-bin`) if it's missing.

Add `--notify` to `tray` for desktop notifications when the mic state changes and a
one-time warning when the battery drops to 15%.

If the puck is attached to a virtual machine, Linux can't see it, and the tray shows the
last known state until it comes back.

### Command line

```bash
python -m hyperx_alpha2.cli off            # dial ring off (persistent)
python -m hyperx_alpha2.cli bright 50      # ring brightness, 0..255
python -m hyperx_alpha2.cli color blue     # permanent static ring color
python -m hyperx_alpha2.cli rainbow        # restore the factory rainbow wave
python -m hyperx_alpha2.cli ringfx 35      # preview the charging ring colors for 35% (10 s)
```

Headset status (the headset must be on and connected):

```bash
python -m hyperx_alpha2.cli battery        # e.g. "53%" or "87% (charging)"
python -m hyperx_alpha2.cli mic            # print "muted" or "live"
python -m hyperx_alpha2.cli mic mute       # also: unmute, toggle (prints the state read back)
python -m hyperx_alpha2.cli info           # device id and whether the headset is connected
python -m hyperx_alpha2.cli tray           # system tray icon (Linux), add --notify for notifications
python -m hyperx_alpha2.cli autostart enable   # start the tray at login (Linux); also: disable, status
```

The `mic mute`, `unmute` and `toggle` commands change only the headset's mute state. They
don't write anything to the headset's memory. Whether the headset remembers the mute
state across a power cycle hasn't been checked yet. The battery and mic commands were
developed and tested on Linux. They haven't been tried on Windows.

## Notes

- Button LEDs can't be set to pure black. The puck's firmware skips it, so "off" uses
  near-black, which looks dark.
- Button color changes are saved to the puck's memory. Use **Factory colors** to restore
  the original colors.
- Tested on one Cloud Alpha 2 Wireless on Ubuntu. The Windows build is newer and less tested.

## Contributing

Protocol notes, build steps, tests and the release process are in
[CONTRIBUTING.md](CONTRIBUTING.md).

## License

MIT. See [LICENSE](LICENSE).
