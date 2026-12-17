"""X11, XInput2, libinput, and XTEST backend for ELECOM HUGE Control."""

from __future__ import annotations

import re
import struct
import subprocess
import time
from dataclasses import dataclass
from typing import Any

import Xlib.XK
import Xlib.display
import Xlib.error
import Xlib.X as X
import Xlib.ext.xinput as xi
import Xlib.ext.xtest as xtest

from .constants import (
    BUTTON_ORDER,
    ELECOM_HUGE_PRODUCTS,
    ELECOM_VENDOR_ID,
    KEY_TOKEN_TO_KEYSYM,
    MEDIA_ACTIONS,
    MODIFIER_TOKENS,
    VIRTUAL_DEVICE_NAME,
)

_XINPUT_SLAVE_RE = re.compile(r"↳\s+(.+?)\s+id=(\d+)\s+\[slave\s+(pointer|keyboard)")
_XINPUT_FLOAT_RE = re.compile(r"[∼~]\s+(.+?)\s+id=(\d+)\s+\[floating slave")
_XINPUT_MASTER_PTR_RE = re.compile(r"Virtual core pointer\s+id=(\d+)\s+\[master\s+pointer")


@dataclass
class ElecomDevice:
    device_id: int
    name: str
    vendor_id: int | None
    product_id: int | None
    model_label: str
    device_node: str
    button_count: int
    is_floating: bool = False


def init_xi2(display: Xlib.display.Display) -> int:
    """Initialize XInput2 on a Display."""
    display.xinput_query_version()
    return display.display.get_extension_major("XInputExtension")


def parse_raw_xi_event(ev: Any) -> tuple[int, int, int, int, dict[int, float]]:
    """Decode XI_RawButtonPress/Release/Motion from GenericEvent safely.

    Returns (device_id, detail, flags, time_ms, raw_valuators).
    """
    raw = getattr(ev, "data", None)
    if isinstance(raw, (bytes, bytearray)):
        if len(raw) < 22:
            return 0, 0, 0, 0, {}
        dev_id, ts_ms, detail, _src_id, vlen, flags = struct.unpack_from("<HIIHHI", raw, 0)
        raw_vals: dict[int, float] = {}
        if vlen > 0 and len(raw) >= 22 + vlen * 4:
            mask_bytes = raw[22 : 22 + vlen * 4]
            mask_int = int.from_bytes(mask_bytes, "little")
            set_bits = [bit for bit in range(vlen * 32) if (mask_int & (1 << bit))]
            # Each bit has two FP3232 entries: transformed `vals` then unaccelerated `raw_vals`.
            raw_start = 22 + vlen * 4 + len(set_bits) * 8
            if len(raw) >= raw_start + len(set_bits) * 8:
                pos = raw_start
                for bit in set_bits:
                    integ, frac = struct.unpack_from("<iI", raw, pos)
                    raw_vals[bit] = integ + frac / float(1 << 32)
                    pos += 8
        return int(dev_id), int(detail), int(flags), int(ts_ms), raw_vals

    if raw is not None:
        return (
            int(getattr(raw, "deviceid", 0)),
            int(getattr(raw, "detail", 0)),
            int(getattr(raw, "flags", 0)),
            int(getattr(raw, "time", 0)),
            {},
        )
    return 0, 0, 0, 0, {}


def _run_xinput(*args: str) -> str:
    return subprocess.check_output(["xinput", *args], text=True, stderr=subprocess.DEVNULL)


def _set_prop(device_id: int, prop_name: str, *values: str) -> None:
    subprocess.run(
        ["xinput", "set-prop", str(device_id), prop_name, *values],
        check=False,
        stdout=subprocess.DEVNULL,
        stderr=subprocess.DEVNULL,
    )


def get_device_props(device_id: int) -> dict[str, str]:
    """Parse `xinput list-props <id>` into a {prop_name: raw_value_str} dictionary."""
    try:
        out = _run_xinput("list-props", str(device_id))
    except subprocess.SubprocessError:
        return {}
    props: dict[str, str] = {}
    for line in out.splitlines()[1:]:
        if ":" not in line:
            continue
        left, right = line.split(":", 1)
        clean_name = re.sub(r"\s*\(\d+\)\s*$", "", left.strip())
        props[clean_name] = right.strip()
    return props


def find_master_pointer_id() -> int:
    try:
        out = _run_xinput("list")
        for line in out.splitlines():
            m = _XINPUT_MASTER_PTR_RE.search(line)
            if m:
                return int(m.group(1))
    except subprocess.SubprocessError:
        pass
    return 2


def float_device(device_id: int) -> bool:
    res = subprocess.run(
        ["xinput", "float", str(device_id)],
        check=False,
        stdout=subprocess.DEVNULL,
        stderr=subprocess.DEVNULL,
    )
    return res.returncode == 0


def reattach_device(device_id: int, master_id: int | None = None) -> bool:
    mid = master_id if master_id is not None else find_master_pointer_id()
    res = subprocess.run(
        ["xinput", "reattach", str(device_id), str(mid)],
        check=False,
        stdout=subprocess.DEVNULL,
        stderr=subprocess.DEVNULL,
    )
    return res.returncode == 0


def _parse_vid_pid(props: dict[str, str]) -> tuple[int | None, int | None]:
    pid_str = props.get("Device Product ID", "")
    parts = [p.strip() for p in pid_str.split(",") if p.strip()]
    if len(parts) == 2:
        try:
            return int(parts[0]), int(parts[1])
        except ValueError:
            pass
    return None, None


def find_elecom_devices() -> list[ElecomDevice]:
    """Find all connected physical ELECOM HUGE pointer devices (attached or floating)."""
    try:
        out = _run_xinput("list")
    except subprocess.SubprocessError:
        return []

    devices: list[ElecomDevice] = []
    for line in out.splitlines():
        is_floating = False
        m_slave = _XINPUT_SLAVE_RE.search(line)
        if m_slave:
            if m_slave.group(3) != "pointer":
                continue
            name = m_slave.group(1).strip()
            dev_id = int(m_slave.group(2))
        else:
            m_flt = _XINPUT_FLOAT_RE.search(line)
            if not m_flt:
                continue
            name = m_flt.group(1).strip()
            dev_id = int(m_flt.group(2))
            is_floating = True

        if name == VIRTUAL_DEVICE_NAME:
            continue

        props = get_device_props(dev_id)
        # Floating devices include the sibling keyboard interface; skip non-pointers.
        if is_floating and "libinput Accel Speed" not in props:
            continue

        vid, pid = _parse_vid_pid(props)
        is_huge_vid_pid = vid == ELECOM_VENDOR_ID and pid in ELECOM_HUGE_PRODUCTS
        is_huge_name = "elecom" in name.lower() and "huge" in name.lower()
        if not (is_huge_vid_pid or is_huge_name):
            continue

        try:
            bmap = _run_xinput("get-button-map", str(dev_id)).split()
            btn_count = len(bmap)
        except subprocess.SubprocessError:
            btn_count = 12

        node = props.get("Device Node", "").strip().strip('"')
        model_label = ELECOM_HUGE_PRODUCTS.get(pid or 0, name)
        devices.append(
            ElecomDevice(
                device_id=dev_id,
                name=name,
                vendor_id=vid,
                product_id=pid,
                model_label=model_label,
                device_node=node,
                button_count=btn_count,
                is_floating=is_floating,
            )
        )
    return devices


def find_virtual_proxy_device() -> ElecomDevice | None:
    """Locate the attached virtual /dev/uinput pointer created by the daemon."""
    try:
        out = _run_xinput("list")
    except subprocess.SubprocessError:
        return None
    for line in out.splitlines():
        m = _XINPUT_SLAVE_RE.search(line)
        if not m or m.group(3) != "pointer":
            continue
        name = m.group(1).strip()
        if name != VIRTUAL_DEVICE_NAME:
            continue
        dev_id = int(m.group(2))
        props = get_device_props(dev_id)
        if "libinput Accel Speed" not in props:
            continue
        vid, pid = _parse_vid_pid(props)
        try:
            btn_count = len(_run_xinput("get-button-map", str(dev_id)).split())
        except subprocess.SubprocessError:
            btn_count = 12
        return ElecomDevice(
            device_id=dev_id,
            name=name,
            vendor_id=vid,
            product_id=pid,
            model_label=name,
            device_node=props.get("Device Node", "").strip().strip('"'),
            button_count=btn_count,
            is_floating=False,
        )
    return None


def wait_for_virtual_proxy_device(timeout: float = 2.0) -> ElecomDevice | None:
    deadline = time.monotonic() + timeout
    while time.monotonic() < deadline:
        dev = find_virtual_proxy_device()
        if dev is not None:
            return dev
        time.sleep(0.05)
    return None


def read_live_pointer_settings(device_id: int) -> dict[str, Any]:
    """Inspect current libinput properties so first launch keeps existing pointer feel."""
    props = get_device_props(device_id)
    out: dict[str, Any] = {}

    if "libinput Accel Speed" in props:
        try:
            out["accel_speed"] = round(float(props["libinput Accel Speed"]), 3)
        except ValueError:
            pass
    if "libinput Accel Profile Enabled" in props:
        vals = [v.strip() for v in props["libinput Accel Profile Enabled"].split(",")]
        if len(vals) >= 2 and vals[1] == "1":
            out["accel_profile"] = "flat"
        else:
            out["accel_profile"] = "adaptive"
    if "libinput Natural Scrolling Enabled" in props:
        out["natural_scrolling"] = props["libinput Natural Scrolling Enabled"].strip() == "1"
    if "libinput Horizontal Scroll Enabled" in props:
        out["horizontal_scroll"] = props["libinput Horizontal Scroll Enabled"].strip() == "1"
    if "libinput Scrolling Pixel Distance" in props:
        try:
            out["scroll_distance"] = int(float(props["libinput Scrolling Pixel Distance"]))
        except ValueError:
            pass
    if "libinput Rotation Angle" in props:
        try:
            out["rotation_angle"] = round(float(props["libinput Rotation Angle"]), 1)
        except ValueError:
            pass
    if "libinput Left Handed Enabled" in props:
        out["left_handed"] = props["libinput Left Handed Enabled"].strip() == "1"
    if "libinput Middle Emulation Enabled" in props:
        out["middle_emulation"] = props["libinput Middle Emulation Enabled"].strip() == "1"
    if "libinput Scroll Method Enabled" in props:
        vals = [v.strip() for v in props["libinput Scroll Method Enabled"].split(",")]
        if len(vals) >= 3 and vals[2] == "1":
            out["ball_scroll_enabled"] = True
            if "libinput Button Scrolling Button" in props:
                try:
                    out["ball_scroll_button"] = int(props["libinput Button Scrolling Button"])
                except ValueError:
                    pass
            if "libinput Button Scrolling Button Lock Enabled" in props:
                out["ball_scroll_lock"] = props["libinput Button Scrolling Button Lock Enabled"].strip() == "1"

    return out


def compute_button_map(profile: dict[str, Any], button_count: int = 12) -> list[int]:
    """Build X11 set-button-map array for attached (non-proxy) mode."""
    bmap = list(range(1, max(12, button_count) + 1))
    buttons = profile.get("buttons", {})
    daemon_intercept_types = {
        "double_click",
        "triple_click",
        "drag_lock",
        "precision_hold",
        "precision_toggle",
        "shortcut",
        "hold_key",
        "media",
        "command",
        "disabled",
    }

    for btn_id in BUTTON_ORDER:
        idx = btn_id - 1
        if idx >= len(bmap):
            continue
        act = buttons.get(str(btn_id), {"type": "default"})
        atype = act.get("type", "default")
        if atype == "default" or atype == "ball_scroll":
            bmap[idx] = btn_id
        elif atype == "mouse_button":
            bmap[idx] = int(act.get("button", btn_id))
        elif atype in daemon_intercept_types:
            bmap[idx] = 0
    return bmap


def prepare_physical_for_proxy(device: ElecomDevice) -> None:
    """Reset physical device properties to neutral raw state and float it."""
    bmap = [str(i) for i in range(1, max(12, device.button_count) + 1)]
    subprocess.run(
        ["xinput", "set-button-map", str(device.device_id), *bmap],
        check=False,
        stdout=subprocess.DEVNULL,
        stderr=subprocess.DEVNULL,
    )
    props = get_device_props(device.device_id)
    if "libinput Scroll Method Enabled" in props:
        _set_prop(device.device_id, "libinput Scroll Method Enabled", "0", "0", "0")
    if "libinput Natural Scrolling Enabled" in props:
        _set_prop(device.device_id, "libinput Natural Scrolling Enabled", "0")
    if "libinput Horizontal Scroll Enabled" in props:
        _set_prop(device.device_id, "libinput Horizontal Scroll Enabled", "1")
    if "libinput Left Handed Enabled" in props:
        _set_prop(device.device_id, "libinput Left Handed Enabled", "0")
    if "libinput Middle Emulation Enabled" in props:
        _set_prop(device.device_id, "libinput Middle Emulation Enabled", "0")
    if "libinput Rotation Angle" in props:
        _set_prop(device.device_id, "libinput Rotation Angle", "0.0")
    if not device.is_floating:
        float_device(device.device_id)
        device.is_floating = True


def apply_profile_to_device(
    device: ElecomDevice,
    profile: dict[str, Any],
    precision_active: bool = False,
    proxy_mode: bool = False,
) -> None:
    """Apply button mapping and all libinput pointer/scroll properties to a device."""
    dev_id = device.device_id
    props = get_device_props(dev_id)
    pointer = profile.get("pointer", {})

    if proxy_mode:
        # Daemon handles all button remaps before writing to /dev/uinput; keep 1..12 intact
        bmap = list(range(1, max(12, device.button_count) + 1))
    else:
        bmap = compute_button_map(profile, device.button_count)

    subprocess.run(
        ["xinput", "set-button-map", str(dev_id), *(str(x) for x in bmap)],
        check=False,
        stdout=subprocess.DEVNULL,
        stderr=subprocess.DEVNULL,
    )

    if "libinput Accel Speed" in props:
        speed = pointer.get("precision_speed", -0.85) if precision_active else pointer.get("accel_speed", 0.0)
        _set_prop(dev_id, "libinput Accel Speed", f"{float(speed):.4f}")

    if "libinput Accel Profile Enabled" in props:
        if pointer.get("accel_profile") == "flat":
            _set_prop(dev_id, "libinput Accel Profile Enabled", "0", "1")
        else:
            _set_prop(dev_id, "libinput Accel Profile Enabled", "1", "0")

    if "libinput Natural Scrolling Enabled" in props:
        _set_prop(dev_id, "libinput Natural Scrolling Enabled", "1" if pointer.get("natural_scrolling") else "0")

    if "libinput Horizontal Scroll Enabled" in props:
        _set_prop(
            dev_id,
            "libinput Horizontal Scroll Enabled",
            "1" if pointer.get("horizontal_scroll", True) else "0",
        )

    if "libinput Scrolling Pixel Distance" in props:
        _set_prop(dev_id, "libinput Scrolling Pixel Distance", str(int(pointer.get("scroll_distance", 15))))

    if "libinput Rotation Angle" in props:
        _set_prop(dev_id, "libinput Rotation Angle", f"{float(pointer.get('rotation_angle', 0.0)):.2f}")

    if "libinput Left Handed Enabled" in props:
        _set_prop(dev_id, "libinput Left Handed Enabled", "1" if pointer.get("left_handed") else "0")

    if "libinput Middle Emulation Enabled" in props:
        _set_prop(dev_id, "libinput Middle Emulation Enabled", "1" if pointer.get("middle_emulation") else "0")

    ball_btn = None
    for b_str, act in profile.get("buttons", {}).items():
        if act.get("type") == "ball_scroll":
            ball_btn = int(b_str)
            break
    if ball_btn is None and pointer.get("ball_scroll_enabled"):
        ball_btn = int(pointer.get("ball_scroll_button", 12))

    if "libinput Scroll Method Enabled" in props:
        if ball_btn is not None:
            # In proxy mode, physical button mapped to ball_scroll emits its physical btn ID (unless remapped)
            _set_prop(dev_id, "libinput Scroll Method Enabled", "0", "0", "1")
            if "libinput Button Scrolling Button" in props:
                _set_prop(dev_id, "libinput Button Scrolling Button", str(ball_btn))
            if "libinput Button Scrolling Button Lock Enabled" in props:
                _set_prop(
                    dev_id,
                    "libinput Button Scrolling Button Lock Enabled",
                    "1" if pointer.get("ball_scroll_lock") else "0",
                )
        else:
            _set_prop(dev_id, "libinput Scroll Method Enabled", "0", "0", "0")


def apply_precision_speed(device: ElecomDevice, profile: dict[str, Any], precision_active: bool) -> None:
    """Fast path to switch only pointer speed when Precision Mode toggles."""
    pointer = profile.get("pointer", {})
    speed = pointer.get("precision_speed", -0.85) if precision_active else pointer.get("accel_speed", 0.0)
    _set_prop(device.device_id, "libinput Accel Speed", f"{float(speed):.4f}")


def reset_device_defaults(device: ElecomDevice, restore_speed: float | None = None) -> None:
    """Reattach if floating, restore clean 1..12 button map, and reset scroll override."""
    if device.is_floating:
        reattach_device(device.device_id)
        device.is_floating = False
    bmap = [str(i) for i in range(1, max(12, device.button_count) + 1)]
    subprocess.run(
        ["xinput", "set-button-map", str(device.device_id), *bmap],
        check=False,
        stdout=subprocess.DEVNULL,
        stderr=subprocess.DEVNULL,
    )
    props = get_device_props(device.device_id)
    if "libinput Scroll Method Enabled" in props:
        _set_prop(device.device_id, "libinput Scroll Method Enabled", "0", "0", "0")
    if restore_speed is not None and "libinput Accel Speed" in props:
        _set_prop(device.device_id, "libinput Accel Speed", f"{float(restore_speed):.4f}")


def recover_all_elecom_devices() -> list[int]:
    """Emergency helper: reattach all floating ELECOM HUGE devices and reset defaults."""
    master_id = find_master_pointer_id()
    recovered: list[int] = []
    for dev in find_elecom_devices():
        if dev.is_floating:
            reattach_device(dev.device_id, master_id)
            dev.is_floating = False
        reset_device_defaults(dev)
        recovered.append(dev.device_id)
    return recovered


class X11InputSynthesizer:
    """Synthesizes keyboard shortcuts, held modifiers, media keys, and clicks via XTEST."""

    def __init__(self, display: Xlib.display.Display) -> None:
        self.display = display
        Xlib.XK.load_keysym_group("xf86")
        Xlib.XK.load_keysym_group("latin1")
        Xlib.XK.load_keysym_group("miscellany")
        self.held_by_button: dict[int, list[int]] = {}

    def token_to_keycode(self, token: str) -> tuple[int, bool]:
        tok = token.strip()
        if not tok:
            return 0, False
        low = tok.lower()
        if low in KEY_TOKEN_TO_KEYSYM:
            ks_name = KEY_TOKEN_TO_KEYSYM[low]
            ks = Xlib.XK.string_to_keysym(ks_name)
            return (self.display.keysym_to_keycode(ks) if ks else 0), False

        lookup = tok.lower() if (len(tok) == 1 and "A" <= tok <= "Z") else tok
        ks = Xlib.XK.string_to_keysym(lookup)
        if not ks and lookup != low:
            ks = Xlib.XK.string_to_keysym(low)
        if not ks:
            return 0, False
        return self.display.keysym_to_keycode(ks), False

    def parse_shortcut(self, combo: str) -> list[int]:
        parts = [p.strip() for p in combo.split("+") if p.strip()]
        if combo.endswith("+") and "+" not in parts:
            parts.append("+")

        mod_codes: list[int] = []
        key_codes: list[int] = []
        has_shift = False

        for part in parts:
            low = part.lower()
            if low in MODIFIER_TOKENS:
                if "shift" in low:
                    has_shift = True
                kc, _ = self.token_to_keycode(part)
                if kc and kc not in mod_codes:
                    mod_codes.append(kc)
            else:
                kc, needs_shift = self.token_to_keycode(part)
                if needs_shift and not has_shift:
                    skc, _ = self.token_to_keycode("Shift_L")
                    if skc and skc not in mod_codes:
                        mod_codes.append(skc)
                        has_shift = True
                if kc:
                    key_codes.append(kc)

        return mod_codes + key_codes

    def tap_keycodes(self, keycodes: list[int]) -> None:
        if not keycodes:
            return
        for kc in keycodes:
            xtest.fake_input(self.display, X.KeyPress, kc)
            self.display.sync()
            time.sleep(0.005)
        for kc in reversed(keycodes):
            xtest.fake_input(self.display, X.KeyRelease, kc)
            self.display.sync()
            time.sleep(0.005)

    def tap_shortcut(self, combo: str) -> None:
        self.tap_keycodes(self.parse_shortcut(combo))

    def tap_media(self, media_id: str) -> None:
        entry = MEDIA_ACTIONS.get(media_id)
        if not entry:
            return
        ks = Xlib.XK.string_to_keysym(entry[1])
        if not ks:
            return
        kc = self.display.keysym_to_keycode(ks)
        if kc:
            self.tap_keycodes([kc])

    def hold_key_down(self, btn_id: int, combo: str) -> None:
        self.release_held_button(btn_id)
        codes = self.parse_shortcut(combo)
        if not codes:
            return
        for kc in codes:
            xtest.fake_input(self.display, X.KeyPress, kc)
        self.display.sync()
        self.held_by_button[btn_id] = codes

    def release_held_button(self, btn_id: int) -> None:
        codes = self.held_by_button.pop(btn_id, None)
        if not codes:
            return
        for kc in reversed(codes):
            xtest.fake_input(self.display, X.KeyRelease, kc)
        self.display.sync()

    def release_all_held(self) -> None:
        for btn_id in list(self.held_by_button.keys()):
            self.release_held_button(btn_id)

    def set_button(self, mouse_btn: int, down: bool) -> None:
        xtest.fake_input(self.display, X.ButtonPress if down else X.ButtonRelease, mouse_btn)
        self.display.sync()

    def click_button(self, mouse_btn: int, count: int = 1) -> None:
        for i in range(count):
            xtest.fake_input(self.display, X.ButtonPress, mouse_btn)
            self.display.sync()
            time.sleep(0.015)
            xtest.fake_input(self.display, X.ButtonRelease, mouse_btn)
            self.display.sync()
            if i < count - 1:
                time.sleep(0.045)


def spawn_command(command: str) -> None:
    cmd = command.strip()
    if not cmd:
        return
    try:
        subprocess.Popen(
            ["/bin/sh", "-c", cmd],
            start_new_session=True,
            stdout=subprocess.DEVNULL,
            stderr=subprocess.DEVNULL,
        )
    except Exception:
        pass


def get_active_window_class(display: Xlib.display.Display) -> str:
    try:
        atom = display.intern_atom("_NET_ACTIVE_WINDOW")
        root = display.screen().root
        prop = root.get_full_property(atom, X.AnyPropertyType)
        if not prop or not prop.value:
            return ""
        win_id = int(prop.value[0])
        if not win_id:
            return ""
        win = display.create_resource_object("window", win_id)
        wm_class = win.get_wm_class()
        if not wm_class:
            return ""
        return " ".join(part for part in wm_class if part)
    except Exception:
        return ""


def list_open_window_classes(display: Xlib.display.Display) -> list[tuple[str, str]]:
    results: list[tuple[str, str]] = []
    seen: set[str] = set()
    try:
        atom = display.intern_atom("_NET_CLIENT_LIST")
        name_atom = display.intern_atom("_NET_WM_NAME")
        utf8_atom = display.intern_atom("UTF8_STRING")
        root = display.screen().root
        prop = root.get_full_property(atom, X.AnyPropertyType)
        if not prop or not prop.value:
            return results
        for win_id in prop.value:
            try:
                win = display.create_resource_object("window", int(win_id))
                wm_class = win.get_wm_class()
                if not wm_class:
                    continue
                cls_name = wm_class[1] or wm_class[0]
                if not cls_name or cls_name.lower() in seen:
                    continue
                seen.add(cls_name.lower())
                title_prop = win.get_full_property(name_atom, utf8_atom)
                if title_prop and title_prop.value:
                    val = title_prop.value
                    title = val.decode("utf-8", errors="ignore") if isinstance(val, bytes) else str(val)
                else:
                    title = str(win.get_wm_name() or "")
                results.append((cls_name, title))
            except Exception:
                continue
    except Exception:
        pass
    return sorted(results, key=lambda item: item[0].lower())


def generate_xorg_conf(profile: dict[str, Any]) -> str:
    pointer = profile.get("pointer", {})
    buttons = profile.get("buttons", {})
    bmap = list(range(1, 13))
    ball_btn = None

    for btn_id in BUTTON_ORDER:
        act = buttons.get(str(btn_id), {"type": "default"})
        atype = act.get("type", "default")
        if atype == "mouse_button":
            bmap[btn_id - 1] = int(act.get("button", btn_id))
        elif atype == "disabled":
            bmap[btn_id - 1] = 0
        elif atype == "ball_scroll":
            ball_btn = btn_id

    if ball_btn is None and pointer.get("ball_scroll_enabled"):
        ball_btn = int(pointer.get("ball_scroll_button", 12))

    lines = [
        'Section "InputClass"',
        '    Identifier "ELECOM TrackBall Mouse HUGE"',
        '    MatchProduct "ELECOM TrackBall Mouse HUGE TrackBall"',
        '    MatchIsPointer "on"',
        '    Driver "libinput"',
        '    Option "Buttons" "12"',
        f'    Option "ButtonMapping" "{" ".join(str(x) for x in bmap)}"',
        f'    Option "AccelSpeed" "{float(pointer.get("accel_speed", 0.0)):.2f}"',
        f'    Option "AccelProfile" "{"flat" if pointer.get("accel_profile") == "flat" else "adaptive"}"',
        f'    Option "NaturalScrolling" "{"true" if pointer.get("natural_scrolling") else "false"}"',
        f'    Option "HorizontalScrolling" "{"true" if pointer.get("horizontal_scroll", True) else "false"}"',
        f'    Option "LeftHanded" "{"true" if pointer.get("left_handed") else "false"}"',
    ]
    if ball_btn is not None:
        lines.extend([
            '    Option "ScrollMethod" "button"',
            f'    Option "ScrollButton" "{ball_btn}"',
            f'    Option "ScrollButtonLock" "{"true" if pointer.get("ball_scroll_lock") else "false"}"',
        ])
    lines.append("EndSection")
    return "\n".join(lines) + "\n"
