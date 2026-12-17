#!/usr/bin/env bash
set -euo pipefail

SCRIPT_DIR="$(cd "$(dirname "${BASH_SOURCE[0]}")" && pwd)"
DATA_HOME="${XDG_DATA_HOME:-$HOME/.local/share}"
INSTALL_DIR="$DATA_HOME/elecom-huge-control"
BIN_DIR="$HOME/.local/bin"
APP_DIR="$DATA_HOME/applications"

# Check required system dependencies
missing=()
for mod in PyQt5 Xlib; do
    if ! /usr/bin/python3 -c "import $mod" >/dev/null 2>&1; then
        missing+=("$mod")
    fi
done
if ! command -v xinput >/dev/null 2>&1; then
    missing+=("xinput")
fi
if [ ${#missing[@]} -gt 0 ]; then
    echo "Missing required packages (${missing[*]})." >&2
    echo "Install on Debian/Ubuntu/Linux Mint with:" >&2
    echo "  sudo apt install python3-pyqt5 python3-xlib xinput" >&2
    exit 1
fi

mkdir -p "$INSTALL_DIR" "$BIN_DIR" "$APP_DIR"
rm -rf "$INSTALL_DIR/elecom_huge_control"
cp -a "$SCRIPT_DIR/elecom_huge_control" "$INSTALL_DIR/"
find "$INSTALL_DIR/elecom_huge_control" -name "__pycache__" -type d -exec rm -rf {} +
find "$INSTALL_DIR/elecom_huge_control" -name "*.pyc" -delete

cat > "$BIN_DIR/elecom-huge-control" <<'EOF'
#!/usr/bin/python3
"""Launcher for ELECOM HUGE Control GUI."""

import os
import sys

data_home = os.environ.get("XDG_DATA_HOME", os.path.expanduser("~/.local/share"))
sys.path.insert(0, os.path.join(data_home, "elecom-huge-control"))

from elecom_huge_control.gui import main

if __name__ == "__main__":
    raise SystemExit(main())
EOF

cat > "$BIN_DIR/elecom-huge-daemon" <<'EOF'
#!/usr/bin/python3
"""Launcher for ELECOM HUGE Control background daemon."""

import os
import sys

data_home = os.environ.get("XDG_DATA_HOME", os.path.expanduser("~/.local/share"))
sys.path.insert(0, os.path.join(data_home, "elecom-huge-control"))

from elecom_huge_control.daemon import main

if __name__ == "__main__":
    raise SystemExit(main())
EOF

chmod +x "$BIN_DIR/elecom-huge-control" "$BIN_DIR/elecom-huge-daemon"

ICON_PATH="$(
    QT_QPA_PLATFORM=offscreen /usr/bin/python3 - "$INSTALL_DIR" <<'PYEOF'
import sys
sys.path.insert(0, sys.argv[1])
from PyQt5.QtWidgets import QApplication
from elecom_huge_control.icons import ensure_desktop_icon_file

_app = QApplication([])
print(ensure_desktop_icon_file())
PYEOF
)"

cat > "$APP_DIR/elecom-huge-control.desktop" <<EOF
[Desktop Entry]
Type=Application
Name=ELECOM HUGE Control
GenericName=TrackBall Configurator
Comment=Customize ELECOM HUGE TrackBall buttons, ball-scroll, precision mode, and hardware fixes
Exec=$BIN_DIR/elecom-huge-control
Icon=$ICON_PATH
Terminal=false
Categories=Utility;Settings;HardwareSettings;
Keywords=elecom;huge;trackball;mouse;remap;buttons;
StartupNotify=true
StartupWMClass=elecom-huge-control
EOF
chmod +x "$APP_DIR/elecom-huge-control.desktop"

if command -v update-desktop-database >/dev/null 2>&1; then
    update-desktop-database "$APP_DIR" >/dev/null 2>&1 || true
fi
if command -v gtk-update-icon-cache >/dev/null 2>&1; then
    gtk-update-icon-cache -f -t "$DATA_HOME/icons/hicolor" >/dev/null 2>&1 || true
fi

echo "Installed ELECOM HUGE Control to: $INSTALL_DIR"
echo "Launch GUI:       elecom-huge-control"
echo "Daemon status:    elecom-huge-daemon --status"
echo "Emergency reset:  elecom-huge-daemon --recover"
