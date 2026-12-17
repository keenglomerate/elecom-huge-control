"""Background X11/XInput2 remapping, anti-jitter, debounce, and uinput proxy daemon."""

from __future__ import annotations

import atexit
import dataclasses
import json
import logging
import os
import select
import signal
import socket
import sys
import time
from typing import Any

import Xlib.display
import Xlib.X as X
import Xlib.ext.xinput as xi

from .config import load_config, resolve_profile_for_window, save_config
from .constants import CACHE_DIR, LOG_PATH, PID_PATH, SOCKET_PATH
from .filters import ButtonDebouncer, ScrollAntiJitterFilter
from .uinput_proxy import UInputTrackballProxy, is_uinput_available
from .x11_backend import (
    ElecomDevice,
    X11InputSynthesizer,
    apply_precision_speed,
    apply_profile_to_device,
    find_elecom_devices,
    find_virtual_proxy_device,
    get_active_window_class,
    init_xi2,
    parse_raw_xi_event,
    prepare_physical_for_proxy,
    read_live_pointer_settings,
    recover_all_elecom_devices,
    reset_device_defaults,
    spawn_command,
    wait_for_virtual_proxy_device,
)

log = logging.getLogger("elecom-huge-daemon")


def send_ipc_command(payload: dict[str, Any], timeout: float = 1.5) -> dict[str, Any] | None:
    """Send a JSON command to the running daemon over UNIX socket."""
    if not SOCKET_PATH.exists():
        return None
    sock = socket.socket(socket.AF_UNIX, socket.SOCK_STREAM)
    sock.settimeout(timeout)
    try:
        sock.connect(str(SOCKET_PATH))
        sock.sendall((json.dumps(payload) + "\n").encode("utf-8"))
        chunks: list[bytes] = []
        while True:
            data = sock.recv(4096)
            if not data:
                break
            chunks.append(data)
            if b"\n" in data:
                break
        raw = b"".join(chunks).decode("utf-8", errors="ignore").strip()
        if not raw:
            return None
        return json.loads(raw.splitlines()[0])
    except Exception:
        return None
    finally:
        sock.close()


def is_daemon_running() -> bool:
    resp = send_ipc_command({"cmd": "ping"}, timeout=0.4)
    return bool(resp and resp.get("ok"))


class ElecomHugeDaemon:
    def __init__(self) -> None:
        self.running = True
        self.display = Xlib.display.Display()
        init_xi2(self.display)
        self.root = self.display.screen().root
        self.atom_active_window = self.display.intern_atom("_NET_ACTIVE_WINDOW")

        self.synth = X11InputSynthesizer(self.display)
        self.devices: dict[int, ElecomDevice] = {}
        self.uinput: UInputTrackballProxy | None = None
        self.virtual_device: ElecomDevice | None = None
        self.proxy_active = False

        self.precision_toggled = False
        self.precision_held_buttons: set[int] = set()
        self.last_wm_class = ""
        self.effective_profile_name = "Default"
        self._pending_hierarchy_refresh = False

        # Motion & horizontal wheel accumulators for filtered uinput proxy
        self._rem_dx = 0.0
        self._rem_dy = 0.0
        self._rem_hscroll = 0.0
        self._last_hscroll_ms = 0.0

        # Reference-counted logical mouse button holders (e.g. phys_1, phys_10, drag_lock)
        self.mouse_holders: dict[int, set[str]] = {}

        # Probe live pointer settings before creating first-ever config.json
        initial_devices = find_elecom_devices()
        live_ptr = read_live_pointer_settings(initial_devices[0].device_id) if initial_devices else None
        self.cfg = load_config(live_pointer=live_ptr)
        self.effective_profile_name = self.cfg["active_profile"]

        fixes = self.cfg["fixes"]
        self.scroll_filter = ScrollAntiJitterFilter(
            enabled=fixes["scroll_antijitter_enabled"],
            mute_wheel=fixes["scroll_mute_wheel"],
            reversal_lock_ms=fixes["scroll_reversal_lock_ms"],
            debounce_ms=fixes["scroll_debounce_ms"],
            require_confirm=fixes["scroll_require_confirm"],
        )
        self.debouncers: dict[int, ButtonDebouncer] = {
            1: ButtonDebouncer(
                enabled=fixes["left_debounce_enabled"],
                release_debounce_ms=fixes["left_release_debounce_ms"],
                chatter_guard_ms=fixes["left_chatter_guard_ms"],
            ),
            2: ButtonDebouncer(
                enabled=fixes["middle_debounce_enabled"],
                release_debounce_ms=fixes["other_release_debounce_ms"],
                chatter_guard_ms=fixes["other_chatter_guard_ms"],
            ),
            3: ButtonDebouncer(
                enabled=fixes["right_debounce_enabled"],
                release_debounce_ms=fixes["other_release_debounce_ms"],
                chatter_guard_ms=fixes["other_chatter_guard_ms"],
            ),
        }

        self.ipc_sock = self._setup_ipc()
        self._select_x11_events()
        self._refresh_devices(force_apply=True)

    def _setup_ipc(self) -> socket.socket:
        CACHE_DIR.mkdir(parents=True, exist_ok=True)
        if SOCKET_PATH.exists():
            try:
                SOCKET_PATH.unlink()
            except OSError:
                pass
        sock = socket.socket(socket.AF_UNIX, socket.SOCK_STREAM)
        sock.bind(str(SOCKET_PATH))
        os.chmod(SOCKET_PATH, 0o600)
        sock.listen(8)
        sock.setblocking(False)
        PID_PATH.write_text(str(os.getpid()), encoding="utf-8")
        return sock

    def _select_x11_events(self) -> None:
        self.root.xinput_select_events(
            [
                (
                    xi.AllDevices,
                    xi.RawButtonPressMask
                    | xi.RawButtonReleaseMask
                    | xi.RawMotionMask
                    | xi.HierarchyChangedMask,
                )
            ]
        )
        self.root.change_attributes(event_mask=X.PropertyChangeMask)
        self.display.sync()

    @property
    def precision_active(self) -> bool:
        return self.precision_toggled or bool(self.precision_held_buttons)

    def _get_effective_profile(self) -> dict[str, Any]:
        profiles = self.cfg["profiles"]
        name = self.effective_profile_name
        if name not in profiles:
            name = self.cfg["active_profile"]
        if name not in profiles:
            name = "Default"
        self.effective_profile_name = name
        return profiles[name]

    def _sync_filter_settings(self) -> None:
        fixes = self.cfg["fixes"]
        self.scroll_filter.configure(
            enabled=fixes["scroll_antijitter_enabled"],
            mute_wheel=fixes["scroll_mute_wheel"],
            reversal_lock_ms=fixes["scroll_reversal_lock_ms"],
            debounce_ms=fixes["scroll_debounce_ms"],
            require_confirm=fixes["scroll_require_confirm"],
        )
        self.debouncers[1].configure(
            enabled=fixes["left_debounce_enabled"],
            release_debounce_ms=fixes["left_release_debounce_ms"],
            chatter_guard_ms=fixes["left_chatter_guard_ms"],
        )
        self.debouncers[2].configure(
            enabled=fixes["middle_debounce_enabled"],
            release_debounce_ms=fixes["other_release_debounce_ms"],
            chatter_guard_ms=fixes["other_chatter_guard_ms"],
        )
        self.debouncers[3].configure(
            enabled=fixes["right_debounce_enabled"],
            release_debounce_ms=fixes["other_release_debounce_ms"],
            chatter_guard_ms=fixes["other_chatter_guard_ms"],
        )

    def _needs_proxy(self) -> bool:
        if not self.cfg.get("enabled", True) or not self.devices or not is_uinput_available():
            return False
        fixes = self.cfg["fixes"]
        return bool(
            fixes.get("scroll_antijitter_enabled")
            or fixes.get("scroll_mute_wheel")
            or fixes.get("left_debounce_enabled")
            or fixes.get("right_debounce_enabled")
            or fixes.get("middle_debounce_enabled")
        )

    def _engage_proxy(self) -> bool:
        if self.proxy_active and self.uinput is not None and self.virtual_device is not None:
            for dev in self.devices.values():
                prepare_physical_for_proxy(dev)
            return True

        try:
            if self.uinput is None:
                self.uinput = UInputTrackballProxy()
            vdev = wait_for_virtual_proxy_device(timeout=2.5)
            if vdev is None:
                log.warning("Virtual uinput pointer did not appear in XInput; falling back to direct mode.")
                self._disengage_proxy()
                return False
            self.virtual_device = vdev
            self.proxy_active = True
            for dev in self.devices.values():
                prepare_physical_for_proxy(dev)
            return True
        except Exception as exc:
            log.warning("Failed to engage uinput proxy (%s); falling back to direct mode.", exc)
            self._disengage_proxy()
            return False

    def _disengage_proxy(self) -> None:
        self._release_all_inputs()
        self.proxy_active = False
        self.virtual_device = None
        for dev in self.devices.values():
            reset_device_defaults(dev)
        if self.uinput is not None:
            self.uinput.close()
            self.uinput = None

    def _release_all_inputs(self) -> None:
        self.synth.release_all_held()
        for deb in self.debouncers.values():
            deb.force_release()
        for btn_id, holders in list(self.mouse_holders.items()):
            if holders:
                holders.clear()
                if self.proxy_active and self.uinput is not None:
                    self.uinput.set_button(btn_id, False)
                else:
                    self.synth.set_button(btn_id, False)
        if self.uinput is not None:
            self.uinput.release_all()
        self.precision_held_buttons.clear()
        self._rem_dx = 0.0
        self._rem_dy = 0.0
        self._rem_hscroll = 0.0

    def _refresh_devices(self, force_apply: bool = False) -> None:
        found = find_elecom_devices()
        new_map = {d.device_id: d for d in found}
        changed = set(new_map.keys()) != set(self.devices.keys())
        self.devices = new_map
        if self.proxy_active:
            vdev = find_virtual_proxy_device()
            if vdev is not None:
                self.virtual_device = vdev
        if changed or force_apply:
            self._apply_current_state()

    def _apply_current_state(self) -> None:
        self._release_all_inputs()
        self._sync_filter_settings()

        if not self.cfg.get("enabled", True):
            self.precision_toggled = False
            if self.proxy_active or self.uinput is not None:
                self._disengage_proxy()
            base_prof = self._get_effective_profile()
            restore_spd = base_prof.get("pointer", {}).get("accel_speed")
            for dev in self.devices.values():
                reset_device_defaults(dev, restore_speed=restore_spd)
            return

        self._update_active_window_profile(apply_on_change=False)
        prof = self._get_effective_profile()

        if self._needs_proxy() and self._engage_proxy() and self.virtual_device is not None:
            apply_profile_to_device(
                self.virtual_device,
                prof,
                precision_active=self.precision_active,
                proxy_mode=True,
            )
            return

        if self.proxy_active or self.uinput is not None:
            self._disengage_proxy()

        for dev in self.devices.values():
            apply_profile_to_device(dev, prof, precision_active=self.precision_active, proxy_mode=False)

    def _update_active_window_profile(self, apply_on_change: bool = True) -> None:
        if not self.cfg.get("enabled", True):
            return
        wm_class = get_active_window_class(self.display)
        self.last_wm_class = wm_class
        target = resolve_profile_for_window(self.cfg, wm_class)
        if target != self.effective_profile_name:
            self.effective_profile_name = target
            self.precision_toggled = False
            self._release_all_inputs()
            if apply_on_change:
                prof = self._get_effective_profile()
                if self.proxy_active and self.virtual_device is not None:
                    apply_profile_to_device(self.virtual_device, prof, precision_active=False, proxy_mode=True)
                else:
                    for dev in self.devices.values():
                        apply_profile_to_device(dev, prof, precision_active=False, proxy_mode=False)

    def _set_logical_mouse_button(self, target_btn: int, holder: str, down: bool) -> None:
        holders = self.mouse_holders.setdefault(target_btn, set())
        was_down = bool(holders)
        if down:
            holders.add(holder)
        else:
            holders.discard(holder)
        is_down = bool(holders)
        if is_down == was_down:
            return
        if self.proxy_active and self.uinput is not None:
            self.uinput.set_button(target_btn, is_down)
        else:
            self.synth.set_button(target_btn, is_down)

    def _update_precision_speed(self, prof: dict[str, Any]) -> None:
        if self.proxy_active and self.virtual_device is not None:
            apply_precision_speed(self.virtual_device, prof, self.precision_active)
        else:
            for dev in self.devices.values():
                apply_precision_speed(dev, prof, self.precision_active)

    def _dispatch_logical_button(self, btn_id: int, pressed: bool) -> None:
        prof = self._get_effective_profile()
        act = prof.get("buttons", {}).get(str(btn_id), {"type": "default"})
        atype = act.get("type", "default")

        if not pressed:
            self.synth.release_held_button(btn_id)
            if btn_id in self.precision_held_buttons:
                self.precision_held_buttons.discard(btn_id)
                self._update_precision_speed(prof)
            if self.proxy_active:
                if atype in ("default", "ball_scroll"):
                    self._set_logical_mouse_button(btn_id, f"phys_{btn_id}", False)
                elif atype == "mouse_button":
                    target = int(act.get("button", btn_id))
                    self._set_logical_mouse_button(target, f"phys_{btn_id}", False)
            return

        # Pressed
        if atype == "disabled":
            return

        if atype in ("default", "ball_scroll"):
            if btn_id == 1 and "drag_lock" in self.mouse_holders.get(1, set()):
                self._set_logical_mouse_button(1, "drag_lock", False)
            if self.proxy_active:
                self._set_logical_mouse_button(btn_id, f"phys_{btn_id}", True)
            return

        if atype == "mouse_button":
            target = int(act.get("button", btn_id))
            if target == 1 and "drag_lock" in self.mouse_holders.get(1, set()):
                self._set_logical_mouse_button(1, "drag_lock", False)
            if self.proxy_active:
                self._set_logical_mouse_button(target, f"phys_{btn_id}", True)
            return

        if atype == "drag_lock":
            holders = self.mouse_holders.get(1, set())
            currently_locked = "drag_lock" in holders
            self._set_logical_mouse_button(1, "drag_lock", not currently_locked)
            return

        if atype == "double_click":
            if self.proxy_active and self.uinput is not None:
                self.uinput.click(1, 2)
            else:
                self.synth.click_button(1, 2)
        elif atype == "triple_click":
            if self.proxy_active and self.uinput is not None:
                self.uinput.click(1, 3)
            else:
                self.synth.click_button(1, 3)
        elif atype == "shortcut":
            self.synth.tap_shortcut(act.get("value", ""))
        elif atype == "hold_key":
            self.synth.hold_key_down(btn_id, act.get("value", ""))
        elif atype == "media":
            self.synth.tap_media(act.get("value", ""))
        elif atype == "command":
            spawn_command(act.get("value", ""))
        elif atype == "precision_hold":
            was_active = self.precision_active
            self.precision_held_buttons.add(btn_id)
            if not was_active:
                self._update_precision_speed(prof)
        elif atype == "precision_toggle":
            self.precision_toggled = not self.precision_toggled
            self._update_precision_speed(prof)

    def _handle_raw_button(self, dev_id: int, btn_id: int, flags: int, pressed: bool) -> None:
        if dev_id not in self.devices or not self.cfg.get("enabled", True):
            return
        # Ignore emulated wheel/tilt clicks (flags bit 16 = XIPointerEmulated)
        if (flags & (1 << 16)) or btn_id in (4, 5, 6, 7):
            return

        now_ms = time.monotonic() * 1000.0
        if self.proxy_active and btn_id in self.debouncers:
            res = self.debouncers[btn_id].on_raw_event(pressed, now_ms)
            if res is None:
                return
            self._dispatch_logical_button(btn_id, res)
            return

        self._dispatch_logical_button(btn_id, pressed)

    def _handle_raw_motion(self, dev_id: int, raw_vals: dict[int, float]) -> None:
        if not self.proxy_active or self.uinput is None or dev_id not in self.devices:
            return
        if not self.cfg.get("enabled", True):
            return

        now_ms = time.monotonic() * 1000.0

        # Pointer XY movement (valuators 0, 1)
        if 0 in raw_vals or 1 in raw_vals:
            self._rem_dx += raw_vals.get(0, 0.0)
            self._rem_dy += raw_vals.get(1, 0.0)
            ix = int(self._rem_dx)
            iy = int(self._rem_dy)
            if ix != 0 or iy != 0:
                self._rem_dx -= ix
                self._rem_dy -= iy
                self.uinput.move(ix, iy)

        # Vertical scroll wheel (valuator 3) -> pass through anti-jitter filter
        if 3 in raw_vals:
            steps = self.scroll_filter.feed_raw_valuator(raw_vals[3], now_ms)
            if steps != 0:
                self.uinput.scroll_vert(steps)

        # Horizontal tilt wheel (valuator 2)
        if 2 in raw_vals:
            prof = self._get_effective_profile()
            if prof.get("pointer", {}).get("horizontal_scroll", True):
                if self._last_hscroll_ms > 0.0 and (now_ms - self._last_hscroll_ms) > 250.0:
                    self._rem_hscroll = 0.0
                self._last_hscroll_ms = now_ms
                self._rem_hscroll += raw_vals[2]
                h_steps = 0
                while self._rem_hscroll >= 120.0:
                    self._rem_hscroll -= 120.0
                    h_steps += 1
                while self._rem_hscroll <= -120.0:
                    self._rem_hscroll += 120.0
                    h_steps -= 1
                if h_steps != 0:
                    self.uinput.scroll_horiz(h_steps)

    def _poll_debouncers(self) -> float | None:
        now_ms = time.monotonic() * 1000.0
        next_deadline: float | None = None
        for btn_id, deb in self.debouncers.items():
            if deb.poll(now_ms) is False:
                self._dispatch_logical_button(btn_id, False)
            dl = deb.next_deadline_ms()
            if dl is not None:
                if next_deadline is None or dl < next_deadline:
                    next_deadline = dl
        if next_deadline is None:
            return None
        return max(0.002, (next_deadline - now_ms) / 1000.0)

    def _status_payload(self) -> dict[str, Any]:
        return {
            "ok": True,
            "pid": os.getpid(),
            "enabled": self.cfg.get("enabled", True),
            "active_profile": self.cfg.get("active_profile", "Default"),
            "effective_profile": self.effective_profile_name,
            "precision_active": self.precision_active,
            "proxy_active": self.proxy_active,
            "virtual_device_id": self.virtual_device.device_id if self.virtual_device else None,
            "drag_lock_active": "drag_lock" in self.mouse_holders.get(1, set()),
            "last_wm_class": self.last_wm_class,
            "devices": [dataclasses.asdict(d) for d in self.devices.values()],
            "stats": {
                "scroll_passed": self.scroll_filter.stats.passed_ticks,
                "scroll_glitches_blocked": self.scroll_filter.stats.glitches_blocked,
                "left_bounces_blocked": self.debouncers[1].stats.bounces_blocked,
                "left_dropouts_bridged": self.debouncers[1].stats.dropouts_bridged,
            },
        }

    def _handle_ipc_client(self) -> None:
        try:
            conn, _ = self.ipc_sock.accept()
        except OSError:
            return
        with conn:
            conn.settimeout(1.0)
            try:
                raw = conn.recv(8192).decode("utf-8", errors="ignore").strip()
                req = json.loads(raw.splitlines()[0]) if raw else {}
            except Exception:
                conn.sendall(b'{"ok": false, "error": "invalid_request"}\n')
                return

            cmd = req.get("cmd")
            if cmd == "ping":
                resp = {"ok": True, "pid": os.getpid()}
            elif cmd == "status":
                self._refresh_devices(force_apply=False)
                resp = self._status_payload()
            elif cmd == "reload":
                self.cfg = load_config()
                self.effective_profile_name = self.cfg["active_profile"]
                self.precision_toggled = False
                self._refresh_devices(force_apply=True)
                resp = self._status_payload()
            elif cmd == "reset_stats":
                self.scroll_filter.reset_stats()
                for deb in self.debouncers.values():
                    deb.reset_stats()
                resp = self._status_payload()
            elif cmd == "set_profile":
                target = str(req.get("profile", ""))
                if target in self.cfg["profiles"]:
                    self.cfg["active_profile"] = target
                    save_config(self.cfg)
                    self.effective_profile_name = target
                    self.precision_toggled = False
                    self._apply_current_state()
                    resp = self._status_payload()
                else:
                    resp = {"ok": False, "error": "unknown_profile"}
            elif cmd == "set_enabled":
                self.cfg["enabled"] = bool(req.get("enabled", True))
                save_config(self.cfg)
                self._apply_current_state()
                resp = self._status_payload()
            elif cmd == "stop":
                resp = {"ok": True, "stopping": True}
                self.running = False
            else:
                resp = {"ok": False, "error": "unknown_command"}

            try:
                conn.sendall((json.dumps(resp) + "\n").encode("utf-8"))
            except OSError:
                pass

    def _drain_x11_events(self) -> None:
        while self.display.pending_events():
            ev = self.display.next_event()
            if ev.type == X.PropertyNotify and ev.atom == self.atom_active_window:
                self._update_active_window_profile(apply_on_change=True)
            elif hasattr(ev, "evtype"):
                if ev.evtype == xi.RawMotion:
                    dev_id, _det, _flg, _ts, raw_vals = parse_raw_xi_event(ev)
                    self._handle_raw_motion(dev_id, raw_vals)
                elif ev.evtype == xi.RawButtonPress:
                    dev_id, detail, flags, _ts, _rv = parse_raw_xi_event(ev)
                    self._handle_raw_button(dev_id, detail, flags, pressed=True)
                elif ev.evtype == xi.RawButtonRelease:
                    dev_id, detail, flags, _ts, _rv = parse_raw_xi_event(ev)
                    self._handle_raw_button(dev_id, detail, flags, pressed=False)
                elif ev.evtype == xi.HierarchyChanged:
                    self._pending_hierarchy_refresh = True

    def run(self) -> None:
        x_fd = self.display.fileno()
        ipc_fd = self.ipc_sock.fileno()
        last_hierarchy_check = 0.0

        while self.running:
            self._drain_x11_events()
            deb_wait = self._poll_debouncers()

            if self._pending_hierarchy_refresh and (time.monotonic() - last_hierarchy_check > 0.25):
                self._pending_hierarchy_refresh = False
                last_hierarchy_check = time.monotonic()
                time.sleep(0.08)
                self._refresh_devices(force_apply=False)

            if self.display.pending_events():
                continue

            timeout = 0.2 if self._pending_hierarchy_refresh else 1.5
            if deb_wait is not None:
                timeout = min(timeout, deb_wait)

            try:
                readable, _, _ = select.select([x_fd, ipc_fd], [], [], timeout)
            except (InterruptedError, ValueError):
                continue

            if ipc_fd in readable:
                self._handle_ipc_client()

    def cleanup(self) -> None:
        try:
            self._release_all_inputs()
        except Exception:
            pass
        try:
            base_prof = self._get_effective_profile()
            restore_spd = base_prof.get("pointer", {}).get("accel_speed")
            self.proxy_active = False
            for dev in self.devices.values():
                reset_device_defaults(dev, restore_speed=restore_spd)
        except Exception:
            pass
        try:
            if self.uinput is not None:
                self.uinput.close()
                self.uinput = None
        except Exception:
            pass
        try:
            self.ipc_sock.close()
        except Exception:
            pass
        for path in (SOCKET_PATH, PID_PATH):
            try:
                if path.exists():
                    path.unlink()
            except OSError:
                pass


def main() -> int:
    CACHE_DIR.mkdir(parents=True, exist_ok=True)
    logging.basicConfig(
        filename=str(LOG_PATH),
        level=logging.INFO,
        format="%(asctime)s [%(levelname)s] %(message)s",
    )

    if len(sys.argv) > 1:
        arg = sys.argv[1]
        if arg == "--status":
            resp = send_ipc_command({"cmd": "status"})
            print(json.dumps(resp or {"ok": False, "running": False}, indent=2))
            return 0 if resp else 1
        if arg == "--reload":
            resp = send_ipc_command({"cmd": "reload"})
            return 0 if (resp and resp.get("ok")) else 1
        if arg == "--stop":
            resp = send_ipc_command({"cmd": "stop"})
            return 0 if (resp and resp.get("ok")) else 0
        if arg == "--recover":
            send_ipc_command({"cmd": "stop"})
            time.sleep(0.3)
            recovered = recover_all_elecom_devices()
            print(json.dumps({"ok": True, "recovered_device_ids": recovered}))
            return 0

    if is_daemon_running():
        log.info("Daemon already running; requesting reload.")
        send_ipc_command({"cmd": "reload"})
        return 0

    daemon = ElecomHugeDaemon()

    def _stop_handler(_signum: int, _frame: Any) -> None:
        daemon.running = False

    signal.signal(signal.SIGTERM, _stop_handler)
    signal.signal(signal.SIGINT, _stop_handler)
    signal.signal(signal.SIGHUP, _stop_handler)
    atexit.register(daemon.cleanup)

    log.info("ELECOM HUGE daemon started (pid=%s, proxy=%s)", os.getpid(), daemon.proxy_active)
    try:
        daemon.run()
    except Exception:
        log.exception("Unhandled error in daemon event loop")
        return 1
    finally:
        daemon.cleanup()
        log.info("ELECOM HUGE daemon stopped")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
