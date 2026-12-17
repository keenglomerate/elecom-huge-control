"""Unit tests for config persistence, normalization, clamping, and window rules."""

import json
from pathlib import Path

from elecom_huge_control import config as cfg_mod
from elecom_huge_control import constants as const_mod


def _patch_config_paths(monkeypatch, tmp_path: Path) -> Path:
    cfg_dir = tmp_path / "cfg"
    cfg_file = cfg_dir / "config.json"
    monkeypatch.setattr(const_mod, "CONFIG_DIR", cfg_dir)
    monkeypatch.setattr(const_mod, "CONFIG_PATH", cfg_file)
    monkeypatch.setattr(cfg_mod, "CONFIG_DIR", cfg_dir)
    monkeypatch.setattr(cfg_mod, "CONFIG_PATH", cfg_file)
    return cfg_file


def test_load_creates_default_with_live_pointer_and_round_trips(monkeypatch, tmp_path: Path) -> None:
    cfg_file = _patch_config_paths(monkeypatch, tmp_path)
    cfg = cfg_mod.load_config(live_pointer={"accel_speed": -0.555, "natural_scrolling": True})
    assert cfg_file.exists()
    assert cfg["profiles"]["Default"]["pointer"]["accel_speed"] == -0.555
    assert cfg["profiles"]["Default"]["pointer"]["natural_scrolling"] is True
    assert cfg["fixes"]["scroll_antijitter_enabled"] is True
    assert cfg["fixes"]["left_debounce_enabled"] is True

    cfg["profiles"]["Blender"] = cfg_mod.make_profile("Blender", app_match="blender, orcaslicer")
    cfg["profiles"]["Blender"]["buttons"]["11"] = {"type": "drag_lock"}
    cfg["profiles"]["Blender"]["buttons"]["12"] = {"type": "ball_scroll"}
    saved = cfg_mod.save_config(cfg)
    assert saved["profiles"]["Blender"]["pointer"]["ball_scroll_enabled"] is True
    assert saved["profiles"]["Blender"]["pointer"]["ball_scroll_button"] == 12

    reloaded = cfg_mod.load_config()
    assert reloaded["profiles"]["Blender"]["buttons"]["11"] == {"type": "drag_lock"}
    assert reloaded["profiles"]["Blender"]["pointer"]["ball_scroll_enabled"] is True


def test_legacy_config_migration_and_clamping(monkeypatch, tmp_path: Path) -> None:
    cfg_file = _patch_config_paths(monkeypatch, tmp_path)
    cfg_file.parent.mkdir(parents=True, exist_ok=True)
    # Legacy config lacking "fixes" and containing out-of-range numeric values
    cfg_file.write_text(
        json.dumps(
            {
                "enabled": True,
                "active_profile": "MissingProfile",
                "profiles": {
                    "Default": {
                        "buttons": {"10": {"type": "ball_scroll"}, "12": {"type": "ball_scroll"}},
                        "pointer": {"accel_speed": 9.9, "precision_speed": 2.0, "rotation_angle": -999.0, "scroll_distance": 2},
                    }
                },
            }
        ),
        encoding="utf-8",
    )

    cfg = cfg_mod.load_config()
    assert cfg["active_profile"] == "Default"
    assert cfg["fixes"] == const_mod.make_default_fixes()
    ptr = cfg["profiles"]["Default"]["pointer"]
    assert ptr["accel_speed"] == 1.0
    assert ptr["precision_speed"] == 0.0
    assert ptr["rotation_angle"] == -180.0
    assert ptr["scroll_distance"] == 10
    # Only one button may own ball_scroll
    assert cfg["profiles"]["Default"]["buttons"]["10"]["type"] == "ball_scroll"
    assert cfg["profiles"]["Default"]["buttons"]["12"]["type"] == "default"


def test_resolve_profile_for_window_and_action_summaries() -> None:
    cfg = cfg_mod.normalize_config(
        {
            "active_profile": "Default",
            "auto_switch_profiles": True,
            "profiles": {
                "Default": {},
                "CAD": {"app_match": "blender, OrcaSlicer"},
                "Browser": {"app_match": "firefox, google-chrome"},
            },
        }
    )
    assert cfg_mod.resolve_profile_for_window(cfg, "blender Blender") == "CAD"
    assert cfg_mod.resolve_profile_for_window(cfg, "google-chrome Google-chrome") == "Browser"
    assert cfg_mod.resolve_profile_for_window(cfg, "Gnome-terminal") == "Default"

    cfg["auto_switch_profiles"] = False
    assert cfg_mod.resolve_profile_for_window(cfg, "blender Blender") == "Default"

    assert cfg_mod.format_action_summary({"type": "drag_lock"}) == "Drag Lock"
    assert cfg_mod.format_action_summary({"type": "shortcut", "value": "Ctrl+C"}) == "Ctrl+C"
    assert cfg_mod.format_action_summary({"type": "hold_key", "value": "Shift_L"}) == "Hold Shift"
    assert cfg_mod.format_action_summary({"type": "disabled"}) == "Disabled"
    assert cfg_mod.format_action_summary({"type": "default"}, 10) == "Unassigned (Btn 10)"
