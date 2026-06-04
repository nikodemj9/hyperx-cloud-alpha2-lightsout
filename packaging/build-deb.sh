#!/bin/sh
# Build the Linux .deb: PyInstaller binary + udev rule + menu icon + launcher.
# Run from the repo root:  sh packaging/build-deb.sh [version]
# Requires: pip install pyinstaller ; dpkg-deb (dpkg).
set -e

VER="${1:-0.1.0}"
PKG="hyperx-alpha2-lightsout_${VER}_amd64"

# 1. Build the standalone binary.
pyinstaller hyperx-alpha2-gui.spec

# 2. Lay out the package tree.
rm -rf "$PKG" "$PKG.deb"
mkdir -p "$PKG/DEBIAN" "$PKG/usr/bin" "$PKG/usr/share/applications" \
         "$PKG/lib/udev/rules.d" \
         "$PKG/usr/share/icons/hicolor/scalable/apps" \
         "$PKG/usr/share/icons/hicolor/256x256/apps"

cp dist/hyperx-alpha2-lightsout "$PKG/usr/bin/"
cp udev/99-hyperx-alpha2.rules  "$PKG/lib/udev/rules.d/"
cp assets/icon.svg              "$PKG/usr/share/icons/hicolor/scalable/apps/hyperx-alpha2-lightsout.svg"
cp assets/icon_256.png          "$PKG/usr/share/icons/hicolor/256x256/apps/hyperx-alpha2-lightsout.png"

cat > "$PKG/DEBIAN/control" <<EOF
Package: hyperx-alpha2-lightsout
Version: $VER
Architecture: amd64
Maintainer: peroxy <nejc@axdevlabs.com>
Depends: libusb-1.0-0
Description: Control HyperX Cloud Alpha 2 Wireless puck LEDs
 Ring on/off, brightness, and per-button colors. No NGenuity required.
EOF

cat > "$PKG/usr/share/applications/hyperx-alpha2-lightsout.desktop" <<EOF
[Desktop Entry]
Type=Application
Name=HyperX Alpha 2 LightsOut
Exec=/usr/bin/hyperx-alpha2-lightsout
Icon=hyperx-alpha2-lightsout
StartupWMClass=hyperx-alpha2-lightsout
Categories=Utility;
Terminal=false
EOF

cat > "$PKG/DEBIAN/postinst" <<'EOF'
#!/bin/sh
set -e
udevadm control --reload-rules || true
udevadm trigger || true
if [ -n "$SUDO_USER" ]; then usermod -aG plugdev "$SUDO_USER" || true; fi
gtk-update-icon-cache -q /usr/share/icons/hicolor 2>/dev/null || true
update-desktop-database -q 2>/dev/null || true
echo "Replug the puck (and re-login if you were just added to plugdev)."
EOF
chmod 0755 "$PKG/DEBIAN/postinst"

# 3. Build and clean up the staging tree.
dpkg-deb --build --root-owner-group "$PKG"
rm -rf "$PKG"
echo "Built $PKG.deb"
