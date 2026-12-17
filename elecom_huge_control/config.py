"""Configuration persistence, normalization, and action formatting."""

from __future__ import annotations

import copy
import json
import os
from pathlib import Path
from typing import Any

from .constants import (
    ACTION_TYPES,
    BUTTON_ORDER,
    BUTTONS,
    CONFIG_DIR,
    CONFIG_PATH,
    MEDIA_ACTIONS,
    MOUSE_TARGET_BUTTONS,
    make_default_buttons,
    make_default_fixes,
    make_default_pointer,
)


def make_profile(name: str, base_pointer: dict[str, Any] | None = None, app_match: str = "") -> dict[str, Any]:
    pointer = make_default_pointer()
    if base_pointer:
        pointer.update(base_pointer)
    return {
        "name": name,
        "app_match": app_match,
        "buttons": make_default_buttons(),
        "pointer": pointer,
    }


def make_default_config(live_pointer: dict[str, Any] | None = None) -> dict[str, Any]:
    return {
        "version": 1,
        "enabled": True,
        "active_profile": "Default",
        "auto_switch_profiles": True,
        "start_minimized": False,
        "minimize_to_tray": True,
        "autostart": True,
        "fixes": make_default_fixes(),
        "profiles": {
            "Default": make_profile("Default", base_pointer=live_pointer),
        },
    }


def normalize_fixes(raw: Any) -> dict[str, Any]:
    fixes = make_default_fixes()
    if not isinstance(raw, dict):
        return fixes
    for bkey in (
        "scroll_antijitter_enabled",
        "scroll_mute_wheel",
        "scroll_require_confirm",
        "left_debounce_enabled",
        "right_debounce_enabled",
        "middle_debounce_enabled",
    ):
        if bkey in raw:
            fixes[bkey] = bool(raw[bkey])

    bounds = {
        "scroll_reversal_lock_ms": (0, 500),
        "scroll_debounce_ms": (0, 150),
        "left_release_debounce_ms": (0, 200),
        "left_chatter_guard_ms": (0, 200),
        "other_release_debounce_ms": (0, 200),
        "other_chatter_guard_ms": (0, 200),
    }
    for ikey, (lo, hi) in bounds.items():
        if ikey in raw:
            try:
                fixes[ikey] = max(lo, min(hi, int(raw[ikey])))
            except (TypeError, ValueError):
                pass
    return fixes


def normalize_action(raw: Any) -> dict[str, Any]:
    if not isinstance(raw, dict):
        return {"type": "default"}
    valid_types = {k for k, _ in ACTION_TYPES}
    atype = str(raw.get("type", "default"))
    if atype not in valid_types:
        return {"type": "default"}
    action: dict[str, Any] = {"type": atype}
    if atype == "mouse_button":
        try:
            btn = int(raw.get("button", 1))
        except (TypeError, ValueError):
            btn = 1
        valid_targets = {b for b, _ in MOUSE_TARGET_BUTTONS}
        action["button"] = btn if btn in valid_targets else 1
    elif atype in ("shortcut", "hold_key", "media", "command"):
        action["value"] = str(raw.get("value", "")).strip()
    return action


def normalize_pointer(raw: Any) -> dict[str, Any]:
    pointer = make_default_pointer()
    if not isinstance(raw, dict):
        return pointer
    for key in ("accel_speed", "precision_speed", "rotation_angle"):
        if key in raw:
            try:
                pointer[key] = float(raw[key])
            except (TypeError, ValueError):
                pass
    pointer["accel_speed"] = max(-1.0, min(1.0, pointer["accel_speed"]))
    pointer["precision_speed"] = max(-1.0, min(0.0, pointer["precision_speed"]))
    pointer["rotation_angle"] = max(-180.0, min(180.0, pointer["rotation_angle"]))

    if raw.get("accel_profile") in ("adaptive", "flat"):
        pointer["accel_profile"] = raw["accel_profile"]

    for bkey in (
        "ball_scroll_enabled",
        "ball_scroll_lock",
        "natural_scrolling",
        "horizontal_scroll",
        "left_handed",
        "middle_emulation",
    ):
        if bkey in raw:
            pointer[bkey] = bool(raw[bkey])

    if "ball_scroll_button" in raw:
        try:
            btn = int(raw["ball_scroll_button"])
            if btn in BUTTON_ORDER:
                pointer["ball_scroll_button"] = btn
        except (TypeError, ValueError):
            pass

    if "scroll_distance" in raw:
        try:
            pointer["scroll_distance"] = max(10, min(50, int(raw["scroll_distance"])))
        except (TypeError, ValueError):
            pass

    return pointer


def sync_ball_scroll_button(profile: dict[str, Any]) -> None:
    """Keep button action type='ball_scroll' and pointer.ball_scroll_* in sync."""
    buttons = profile["buttons"]
    pointer = profile["pointer"]
    ball_btn_in_buttons = None
    for b_str, act in buttons.items():
        if act.get("type") == "ball_scroll":
            ball_btn_in_buttons = int(b_str)
            break

    if ball_btn_in_buttons is not None:
        pointer["ball_scroll_enabled"] = True
        pointer["ball_scroll_button"] = ball_btn_in_buttons
    elif pointer.get("ball_scroll_enabled"):
        target = str(pointer.get("ball_scroll_button", 12))
        if target in buttons and buttons[target].get("type") == "default":
            buttons[target] = {"type": "ball_scroll"}


def normalize_profile(name: str, raw: Any) -> dict[str, Any]:
    if not isinstance(raw, dict):
        return make_profile(name)
    buttons = make_default_buttons()
    raw_buttons = raw.get("buttons", {})
    if isinstance(raw_buttons, dict):
        seen_ball_scroll = False
        for btn_id in BUTTON_ORDER:
            key = str(btn_id)
            if key in raw_buttons:
                act = normalize_action(raw_buttons[key])
                if act["type"] == "ball_scroll":
                    if seen_ball_scroll:
                        act = {"type": "default"}
                    else:
                        seen_ball_scroll = True
                buttons[key] = act

    profile = {
        "name": str(raw.get("name") or name),
        "app_match": str(raw.get("app_match") or "").strip(),
        "buttons": buttons,
        "pointer": normalize_pointer(raw.get("pointer")),
    }
    sync_ball_scroll_button(profile)
    return profile


def normalize_config(raw: Any, live_pointer: dict[str, Any] | None = None) -> dict[str, Any]:
    if not isinstance(raw, dict):
        return make_default_config(live_pointer=live_pointer)

    cfg = make_default_config(live_pointer=live_pointer)
    cfg["enabled"] = bool(raw.get("enabled", True))
    cfg["auto_switch_profiles"] = bool(raw.get("auto_switch_profiles", True))
    cfg["start_minimized"] = bool(raw.get("start_minimized", False))
    cfg["minimize_to_tray"] = bool(raw.get("minimize_to_tray", True))
    cfg["autostart"] = bool(raw.get("autostart", True))
    cfg["fixes"] = normalize_fixes(raw.get("fixes"))

    raw_profiles = raw.get("profiles")
    if isinstance(raw_profiles, dict) and raw_profiles:
        profiles: dict[str, Any] = {}
        for pname, pdata in raw_profiles.items():
            clean_name = str(pname).strip() or "Profile"
            profiles[clean_name] = normalize_profile(clean_name, pdata)
        cfg["profiles"] = profiles

    if "Default" not in cfg["profiles"]:
        cfg["profiles"]["Default"] = make_profile("Default", base_pointer=live_pointer)

    active = str(raw.get("active_profile", "Default"))
    cfg["active_profile"] = active if active in cfg["profiles"] else "Default"
    return cfg


def load_config(live_pointer: dict[str, Any] | None = None) -> dict[str, Any]:
    if not CONFIG_PATH.exists():
        cfg = make_default_config(live_pointer=live_pointer)
        save_config(cfg)
        return cfg
    try:
        with CONFIG_PATH.open("r", encoding="utf-8") as f:
            raw = json.load(f)
        return normalize_config(raw, live_pointer=live_pointer)
    except Exception:
        return make_default_config(live_pointer=live_pointer)


def save_config(cfg: dict[str, Any]) -> dict[str, Any]:
    clean = normalize_config(cfg)
    CONFIG_DIR.mkdir(parents=True, exist_ok=True)
    tmp_path = CONFIG_PATH.with_suffix(".json.tmp")
    with tmp_path.open("w", encoding="utf-8") as f:
        json.dump(clean, f, indent=2)
        f.write("\n")
    os.replace(tmp_path, CONFIG_PATH)
    return clean


def format_action_summary(action: dict[str, Any], btn_id: int | None = None) -> str:
    atype = action.get("type", "default")
    if atype == "default":
        if btn_id is not None and btn_id in BUTTONS:
            return BUTTONS[btn_id]["default_label"]
        return "Default"
    if atype == "mouse_button":
        target = int(action.get("button", 1))
        for b, label in MOUSE_TARGET_BUTTONS:
            if b == target:
                return label.split(" (")[0]
        return f"Mouse Button {target}"
    if atype == "double_click":
        return "Double Click"
    if atype == "triple_click":
        return "Triple Click"
    if atype == "drag_lock":
        return "Drag Lock"
    if atype == "ball_scroll":
        return "Ball Scroll"
    if atype == "precision_hold":
        return "Precision (Hold)"
    if atype == "precision_toggle":
        return "Precision (Toggle)"
    if atype == "shortcut":
        val = action.get("value", "")
        return val if val else "Shortcut (Unset)"
    if atype == "hold_key":
        val = action.get("value", "")
        if not val:
            return "Hold Key (Unset)"
        pretty = val.replace("_L", "").replace("_R", "").replace("Control", "Ctrl")
        return f"Hold {pretty}"
    if atype == "media":
        key = action.get("value", "")
        return MEDIA_ACTIONS.get(key, ("Media Action", ""))[0]
    if atype == "command":
        cmd = action.get("value", "")
        if not cmd:
            return "Command (Unset)"
        return f"Run: {cmd[:22]}..." if len(cmd) > 22 else f"Run: {cmd}"
    if atype == "disabled":
        return "Disabled"
    return "Custom"


def resolve_profile_for_window(cfg: dict[str, Any], wm_class: str) -> str:
    """Return matching profile name if auto-switch is enabled, else active_profile."""
    if not cfg.get("auto_switch_profiles", True) or not wm_class:
        return cfg["active_profile"]

    wm_lower = wm_class.lower()
    for name, prof in cfg["profiles"].items():
        if name == "Default":
            continue
        pattern_str = prof.get("app_match", "").strip()
        if not pattern_str:
            continue
        tokens = [t.strip().lower() for t in pattern_str.split(",") if t.strip()]
        if any(tok in wm_lower for tok in tokens):
            return name
    return cfg["active_profile"]


def deep_copy_profile(profile: dict[str, Any]) -> dict[str, Any]:
    return copy.deepcopy(profile)
