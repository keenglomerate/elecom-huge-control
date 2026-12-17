# ELECOM HUGE Control

A native Linux English configurator, **scroll wheel anti-jitter filter**, and **left-click switch debouncer** for the **ELECOM HUGE TrackBall** (`M-HT1URBK` wired `056e:010c` and `M-HT1DRBK` wireless `056e:010d`).

> Official **ELECOM Mouse Assistant** only supports Windows and macOS (and cannot configure Linux input devices inside Wine because it relies on low-level Windows mouse driver hooks). **ELECOM HUGE Control** runs natively on X11 Linux using the kernel `hid_elecom` driver, `libinput`, `XInput2`, `XTEST`, and an optional `/dev/uinput` filtered pointer proxy — with **no `sudo` required**.

---

## Screenshots

### Interactive Button Mapper & Live Pin Tester
![ELECOM HUGE Control Buttons Tab](docs/screenshot-buttons.png)

### Scroll Wheel Anti-Jitter & Hit-or-Miss Click Fixes
![ELECOM HUGE Control Scroll and Click Fixes Tab](docs/screenshot-fixes.png)

### Ball Speed, Ball-to-Scroll & Ergonomics
![ELECOM HUGE Control Ball and Pointer Tab](docs/screenshot-pointer.png)

---

## Features

- **Real-Photo Visual Layout & Live Tester**: Clickable pins and callout cards mapped to every physical button (**Left `1`**, **Middle `2`**, **Right `3`**, **Back `8`**, **Forward `9`**, **Fn1 `10`**, **Fn2 `11`**, **Fn3 `12`**) with instant highlight when pressed.
- **Sticky / Jittery Scroll Wheel Fix** (filtered `/dev/uinput` proxy):
  - **Direction Reversal Lock**: Ignores single opposite-direction encoder bounce glitches while scrolling (two rapid opposite ticks still reverse smoothly).
  - **Bounce Debounce & Strict Start Mode**: Drops micro-bounces and optional accidental idle-wheel twitches.
  - **Mute Broken Physical Wheel + 1-Click Ball-to-Scroll**: Disable the physical wheel completely and assign **Fn3** (or any button) to turn the 52mm trackball into a smooth 2D scroll wheel.
- **Hit-or-Miss Left Click Fix** (filtered `/dev/uinput` proxy):
  - **Drag / Hold Dropout Bridge**: Bridges brief worn-switch contact dropouts during drag-and-drop and text selection.
  - **Double-Click Chatter Guard**: Blocks unintended phantom double-clicks from switch bounce while keeping `0 ms` press latency.
  - **1-Click Rescue Actions**: Map **Fn1** as a healthy **Backup Left Click** or **Fn2** as **Drag Lock (Click-to-Hold Left)**.
- **Full Button Actions**: Mouse button remapping, Double/Triple Click, Drag Lock, Ball-to-Scroll (Hold or Toggle Lock), Precision Slow Mode (Hold or Toggle), Interactive Keyboard Shortcut Recorder, Hold Modifier/Key (great for Blender/CAD), Media & System Keys, Run Shell Command, or Disable.
- **Ball & Pointer Tuning**: Pointer Speed, Adaptive vs Flat profile, Precision Slow Speed, Ball Rotation Angle (`-180°` to `+180°`), Natural Scrolling, Horizontal Wheel Tilt toggle, Left-Handed swap, and Middle-Click emulation.
- **Per-Application Profiles**: Automatically switch profiles when switching windows (`WM_CLASS` matching with a running-window picker) + quick-start templates.
- **Tray Icon, Login Autostart & Fail-Safe Recovery**: Minimizes cleanly to system tray and automatically reattaches your physical device on exit or via `elecom-huge-daemon --recover`.

---

## Requirements

- Linux X11 desktop session (tested on Linux Mint 21.3 / Ubuntu 22.04+ with `hid_elecom`)
- Python 3.10+
- System packages:
  ```bash
  sudo apt install python3-pyqt5 python3-xlib xinput
  ```
- Note on `/dev/uinput`: Required for the Scroll Anti-Jitter & Click Debounce proxy. Most desktop Linux sessions grant your user ACL write access to `/dev/uinput` via `systemd-logind` (`uaccess`). If `/dev/uinput` is not writable on your distro, button remapping and `libinput` pointer features still work in direct X11 mode.
- Note on Wayland: X11 (`xinput`, `XInput2`, `XTEST`) is required; on pure Wayland sessions, consider [`input-remapper`](https://github.com/sezanzeb/input-remapper) for key remapping.

---

## Installation

### Option 1: Debian / Ubuntu / Linux Mint `.deb` Package (Recommended)
Download `elecom-huge-control_1.0.0_all.deb` from [GitHub Releases](https://github.com/keenglomerate/elecom-huge-control/releases) and install:
```bash
sudo apt install ./elecom-huge-control_1.0.0_all.deb
```

### Option 2: User-Local Install from Source (No `sudo` Needed)
```bash
git clone https://github.com/keenglomerate/elecom-huge-control.git
cd elecom-huge-control
./install.sh
```
Make sure `~/.local/bin` is on your `PATH`. To uninstall later:
```bash
./uninstall.sh          # keeps ~/.config/elecom-huge-control/config.json
./uninstall.sh --purge  # removes config and cache as well
```

---

## Usage

```bash
elecom-huge-control            # Open GUI (automatically starts background daemon)
elecom-huge-control --tray     # Start minimized to system tray
elecom-huge-daemon --status    # Print JSON daemon, proxy, and filter telemetry
elecom-huge-daemon --reload    # Reload ~/.config/elecom-huge-control/config.json
elecom-huge-daemon --stop      # Stop daemon cleanly and reattach physical mouse
elecom-huge-daemon --recover   # Emergency reattach & reset of all ELECOM HUGE devices
```

---

## Running Tests

```bash
python3 -m pytest -v
```

---

## Building Release Artifacts

```bash
./scripts/build_release.sh
```
Outputs `.deb`, `.tar.gz`, and `SHA256SUMS.txt` into `dist/`.

---

## License

[MIT](LICENSE)
