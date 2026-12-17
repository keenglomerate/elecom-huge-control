#!/usr/bin/env bash
set -euo pipefail

PURGE=false
if [ "${1:-}" = "--purge" ]; then
    PURGE=true
fi

DATA_HOME="${XDG_DATA_HOME:-$HOME/.local/share}"
CONFIG_HOME="${XDG_CONFIG_HOME:-$HOME/.config}"
BIN_DIR="$HOME/.local/bin"

if [ -x "$BIN_DIR/elecom-huge-daemon" ]; then
    "$BIN_DIR/elecom-huge-daemon" --recover >/dev/null 2>&1 || true
    "$BIN_DIR/elecom-huge-daemon" --stop >/dev/null 2>&1 || true
fi

for p in $(pgrep -f '^/usr/bin/python3 .*/elecom-huge-(control|daemon)' || true); do
    kill "$p" >/dev/null 2>&1 || true
done

rm -rf "$DATA_HOME/elecom-huge-control"
rm -f "$BIN_DIR/elecom-huge-control" "$BIN_DIR/elecom-huge-daemon"
rm -f "$DATA_HOME/applications/elecom-huge-control.desktop"
rm -f "$CONFIG_HOME/autostart/elecom-huge-control.desktop"
rm -f "$DATA_HOME/icons/hicolor/256x256/apps/elecom-huge-control.png"

if [ "$PURGE" = true ]; then
    rm -rf "$CONFIG_HOME/elecom-huge-control"
    rm -rf "${XDG_CACHE_HOME:-$HOME/.cache}/elecom-huge-control"
fi

echo "Uninstalled ELECOM HUGE Control cleanly."
