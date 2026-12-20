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

Available as a small **GUI** or a **CLI**, on Linux and Windows.

> Only the wireless **control puck** is supported (USB ID `03f0:08be`). Settings are
> written to the puck and persist across reboots and unplugging.

## Install

### Linux — `.deb` (Debian / Ubuntu)
Download the `.deb` from the [latest release](https://github.com/peroxy/hyperx-alpha2-lightsout/releases/latest), then:

```bash
sudo apt install ./hyperx-alpha2-lightsout_*_amd64.deb
```

This installs the GUI, an application-menu launcher, and the udev rule that grants
non-root device access (and adds you to the `plugdev` group). Replug the puck
afterwards (log out/in if you were just added to `plugdev`). Launch it from your app
menu or run `hyperx-alpha2-lightsout`.

### Linux — other distros
Download the standalone `hyperx-alpha2-lightsout` binary from the release, then:

```bash
chmod +x hyperx-alpha2-lightsout
sudo cp udev/99-hyperx-alpha2.rules /etc/udev/rules.d/   # for non-root access
sudo udevadm control --reload-rules && sudo udevadm trigger
./hyperx-alpha2-lightsout
```

### Windows — `.exe`
Download `hyperx-alpha2-lightsout.exe` from the release and run it. It's unsigned, so
SmartScreen shows "Windows protected your PC" → click **More info → Run anyway**.

### Run from source (CLI or GUI)
Works anywhere Python 3.9+ runs:

```bash
git clone https://github.com/peroxy/hyperx-alpha2-lightsout.git
cd hyperx-alpha2-lightsout
python -m venv .venv && . .venv/bin/activate    # Windows: .venv\Scripts\Activate.ps1
pip install -r requirements.txt

python -m hyperx_alpha2.cli off                 # CLI: ring off
python gui/app.py                               # GUI
```

On Linux, install the udev rule (see "other distros" above) and be in `plugdev`.

## Usage

### GUI
A small window with a ring-brightness slider + on/off, and a 2×3 grid of button
swatches — click a swatch to pick that button's color. Changes apply live and persist.

### CLI

```bash
python -m hyperx_alpha2.cli off            # dial ring off (persistent)
python -m hyperx_alpha2.cli bright 50      # ring brightness 0..255
python -m hyperx_alpha2.cli color blue     # permanent static ring color (flash)
python -m hyperx_alpha2.cli rainbow        # restore factory rainbow wave
python -m hyperx_alpha2.cli dump           # list the puck's HID interfaces
```

## Build from source

Standalone binaries are built with [PyInstaller](https://pyinstaller.org) (it cannot
cross-compile — build each OS on that OS):

```bash
pip install pyinstaller
pyinstaller hyperx-alpha2-gui.spec         # -> dist/hyperx-alpha2-lightsout(.exe)
```

To build the Linux `.deb` (binary + udev rule + menu icon + launcher), see the
packaging steps in [`packaging/`](packaging/build-deb.sh).

## Notes

- Button LEDs can't be set to pure black `(0,0,0)` (a firmware quirk skips it); the
  app uses near-black `(1,1,1)` for "off", which is visually dark.
- Button color changes write to flash. They're reversible — the bundled default-color
  backup restores the factory colors ("Restore" in the GUI).

## License

MIT — see [LICENSE](LICENSE).
