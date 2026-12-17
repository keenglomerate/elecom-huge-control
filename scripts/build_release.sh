#!/usr/bin/env bash
set -euo pipefail

VERSION="1.0.0"
PKG_NAME="elecom-huge-control"
SCRIPT_DIR="$(cd "$(dirname "${BASH_SOURCE[0]}")" && pwd)"
ROOT_DIR="$(cd "$SCRIPT_DIR/.." && pwd)"
DIST_DIR="$ROOT_DIR/dist"

rm -rf "$DIST_DIR"
mkdir -p "$DIST_DIR"

STAGE="$(mktemp -d)"
trap 'rm -rf "$STAGE"' EXIT

DEB_ROOT="$STAGE/${PKG_NAME}_${VERSION}_all"
mkdir -p \
    "$DEB_ROOT/DEBIAN" \
    "$DEB_ROOT/usr/share/$PKG_NAME" \
    "$DEB_ROOT/usr/bin" \
    "$DEB_ROOT/usr/share/applications" \
    "$DEB_ROOT/usr/share/icons/hicolor/256x256/apps"

cp -a "$ROOT_DIR/elecom_huge_control" "$DEB_ROOT/usr/share/$PKG_NAME/"
find "$DEB_ROOT/usr/share/$PKG_NAME" -name "__pycache__" -type d -exec rm -rf {} +
find "$DEB_ROOT/usr/share/$PKG_NAME" -name "*.pyc" -delete

cat > "$DEB_ROOT/DEBIAN/control" <<EOF
Package: $PKG_NAME
Version: $VERSION
Section: utils
Priority: optional
Architecture: all
Depends: python3 (>= 3.10), python3-pyqt5, python3-xlib, xinput
Maintainer: keenglomerate <keen55th@gmail.com>
Homepage: https://github.com/keenglomerate/elecom-huge-control
Description: Native Linux configurator and hardware fix suite for ELECOM HUGE trackball
 Visual English GUI and background X11/uinput daemon for customizing all 8
 ELECOM HUGE buttons, Ball-to-Scroll, Precision Mode, per-app profiles,
 scroll wheel anti-jitter filtering, and left-click switch debouncing.
EOF

cat > "$DEB_ROOT/usr/bin/elecom-huge-control" <<'EOF'
#!/usr/bin/python3
"""Launcher for ELECOM HUGE Control GUI."""

import sys

sys.path.insert(0, "/usr/share/elecom-huge-control")

from elecom_huge_control.gui import main

if __name__ == "__main__":
    raise SystemExit(main())
EOF

cat > "$DEB_ROOT/usr/bin/elecom-huge-daemon" <<'EOF'
#!/usr/bin/python3
"""Launcher for ELECOM HUGE Control background daemon."""

import sys

sys.path.insert(0, "/usr/share/elecom-huge-control")

from elecom_huge_control.daemon import main

if __name__ == "__main__":
    raise SystemExit(main())
EOF

chmod 755 "$DEB_ROOT/usr/bin/elecom-huge-control" "$DEB_ROOT/usr/bin/elecom-huge-daemon"

cat > "$DEB_ROOT/usr/share/applications/elecom-huge-control.desktop" <<'EOF'
[Desktop Entry]
Type=Application
Name=ELECOM HUGE Control
GenericName=TrackBall Configurator
Comment=Customize ELECOM HUGE TrackBall buttons, ball-scroll, precision mode, and hardware fixes
Exec=/usr/bin/elecom-huge-control
Icon=elecom-huge-control
Terminal=false
Categories=Utility;Settings;HardwareSettings;
Keywords=elecom;huge;trackball;mouse;remap;buttons;
StartupNotify=true
StartupWMClass=elecom-huge-control
EOF

QT_QPA_PLATFORM=offscreen /usr/bin/python3 - "$ROOT_DIR" "$DEB_ROOT/usr/share/icons/hicolor/256x256/apps/elecom-huge-control.png" <<'PYEOF'
import sys
from pathlib import Path

sys.path.insert(0, sys.argv[1])
from PyQt5.QtWidgets import QApplication
from PyQt5.QtGui import QBrush, QColor, QLinearGradient, QPainter, QPen, QPixmap
from PyQt5.QtCore import QRectF, Qt
from elecom_huge_control.constants import ASSET_MOUSE_PNG

_app = QApplication([])
out_path = Path(sys.argv[2])
pm = QPixmap(256, 256)
pm.fill(Qt.transparent)
p = QPainter(pm)
p.setRenderHint(QPainter.Antialiasing, True)
p.setRenderHint(QPainter.SmoothPixmapTransform, True)

bg_grad = QLinearGradient(0, 0, 256, 256)
bg_grad.setColorAt(0.0, QColor("#222836"))
bg_grad.setColorAt(1.0, QColor("#12161f"))
p.setBrush(QBrush(bg_grad))
p.setPen(QPen(QColor("#3c465b"), 4))
p.drawRoundedRect(QRectF(8, 8, 240, 240), 52, 52)

cutout = QPixmap(str(ASSET_MOUSE_PNG))
scaled = cutout.scaled(218, 218, Qt.KeepAspectRatio, Qt.SmoothTransformation)
p.drawPixmap(int(round((256 - scaled.width()) / 2.0)), int(round((256 - scaled.height()) / 2.0)), scaled)
p.end()
pm.save(str(out_path), "PNG")
PYEOF

DEB_FILE="$DIST_DIR/${PKG_NAME}_${VERSION}_all.deb"
dpkg-deb --build --root-owner-group "$DEB_ROOT" "$DEB_FILE"

TAR_STAGE="$STAGE/${PKG_NAME}-${VERSION}"
mkdir -p "$TAR_STAGE"
cp -a \
    "$ROOT_DIR/elecom_huge_control" \
    "$ROOT_DIR/docs" \
    "$ROOT_DIR/scripts" \
    "$ROOT_DIR/tests" \
    "$ROOT_DIR/install.sh" \
    "$ROOT_DIR/uninstall.sh" \
    "$ROOT_DIR/pyproject.toml" \
    "$ROOT_DIR/README.md" \
    "$ROOT_DIR/LICENSE" \
    "$TAR_STAGE/"
find "$TAR_STAGE" -name "__pycache__" -type d -exec rm -rf {} +
find "$TAR_STAGE" -name "*.pyc" -delete

TAR_FILE="$DIST_DIR/${PKG_NAME}-${VERSION}-linux.tar.gz"
tar -czf "$TAR_FILE" -C "$STAGE" "${PKG_NAME}-${VERSION}"

(
    cd "$DIST_DIR"
    sha256sum "${PKG_NAME}_${VERSION}_all.deb" "${PKG_NAME}-${VERSION}-linux.tar.gz" > SHA256SUMS.txt
)

ls -lh "$DIST_DIR"
