"""Unit tests for X11 raw binary decoding, button maps, Xorg export, and shortcut parsing."""

import os
import struct
from types import SimpleNamespace

import pytest
import Xlib.display

from elecom_huge_control.x11_backend import (
    X11InputSynthesizer,
    compute_button_map,
    generate_xorg_conf,
    parse_raw_xi_event,
)


def _pack_raw_event(
    dev_id: int,
    ts_ms: int,
    detail: int,
    src_id: int,
    flags: int,
    valuators: dict[int, tuple[float, float]] | None = None,
) -> bytes:
    """Build wire xXIRawEvent body (post-10-byte GenericEvent header)."""
    vals = valuators or {}
    max_bit = max(vals.keys(), default=-1)
    vlen = (max_bit // 32) + 1 if max_bit >= 0 else 0
    hdr = struct.pack("<HIIHHI4x", dev_id, ts_ms, detail, src_id, vlen, flags)
    if vlen == 0:
        return hdr
    mask = 0
    ordered_bits = sorted(vals.keys())
    for bit in ordered_bits:
        mask |= 1 << bit
    mask_bytes = mask.to_bytes(vlen * 4, "little")

    def fp3232(v: float) -> bytes:
        integ = int(v // 1)
        frac = int((v - integ) * (1 << 32)) & 0xFFFFFFFF
        return struct.pack("<iI", integ, frac)

    trans_bytes = b"".join(fp3232(vals[b][0]) for b in ordered_bits)
    raw_bytes = b"".join(fp3232(vals[b][1]) for b in ordered_bits)
    return hdr + mask_bytes + trans_bytes + raw_bytes


def test_parse_raw_xi_event_button_and_motion_valuators() -> None:
    btn_raw = _pack_raw_event(15, 12345, 10, 15, 0)
    dev_id, detail, flags, ts_ms, rvals = parse_raw_xi_event(SimpleNamespace(data=btn_raw))
    assert (dev_id, detail, flags, ts_ms, rvals) == (15, 10, 0, 12345, {})

    motion_raw = _pack_raw_event(15, 999, 0, 15, 0, {0: (2.5, 7.0), 1: (-1.25, -3.0), 3: (120.0, 120.0)})
    dev_id, detail, flags, ts_ms, rvals = parse_raw_xi_event(SimpleNamespace(data=motion_raw))
    assert dev_id == 15
    assert rvals[0] == pytest.approx(7.0)
    assert rvals[1] == pytest.approx(-3.0)
    assert rvals[3] == pytest.approx(120.0)

    # Short/malformed bytes and object-style fallback must not raise
    assert parse_raw_xi_event(SimpleNamespace(data=b"\x01\x02")) == (0, 0, 0, 0, {})
    obj_ev = SimpleNamespace(data=SimpleNamespace(deviceid=15, detail=11, flags=0, time=50))
    assert parse_raw_xi_event(obj_ev) == (15, 11, 0, 50, {})


def test_compute_button_map_and_xorg_conf() -> None:
    profile = {
        "buttons": {
            "1": {"type": "default"},
            "2": {"type": "default"},
            "3": {"type": "default"},
            "8": {"type": "mouse_button", "button": 9},
            "9": {"type": "mouse_button", "button": 8},
            "10": {"type": "shortcut", "value": "Ctrl+C"},
            "11": {"type": "drag_lock"},
            "12": {"type": "ball_scroll"},
        },
        "pointer": {
            "accel_speed": -0.5,
            "accel_profile": "flat",
            "natural_scrolling": True,
            "horizontal_scroll": True,
            "left_handed": False,
            "ball_scroll_enabled": True,
            "ball_scroll_button": 12,
            "ball_scroll_lock": True,
        },
    }
    bmap = compute_button_map(profile, 12)
    assert bmap == [1, 2, 3, 4, 5, 6, 7, 9, 8, 0, 0, 12]

    conf = generate_xorg_conf(profile)
    assert 'Option "ButtonMapping" "1 2 3 4 5 6 7 9 8 10 11 12"' in conf
    assert 'Option "AccelProfile" "flat"' in conf
    assert 'Option "ScrollMethod" "button"' in conf
    assert 'Option "ScrollButton" "12"' in conf
    assert 'Option "ScrollButtonLock" "true"' in conf


def test_x11_shortcut_parsing() -> None:
    if not os.environ.get("DISPLAY"):
        pytest.skip("No X11 DISPLAY available")
    disp = Xlib.display.Display()
    try:
        synth = X11InputSynthesizer(disp)
        ctrl_c = synth.parse_shortcut("Ctrl+C")
        ctrl_shift_c = synth.parse_shortcut("Ctrl+Shift+C")
        # Ctrl+C must NOT inject Shift
        assert len(ctrl_c) == 2
        assert len(ctrl_shift_c) == 3
        assert ctrl_c[0] == ctrl_shift_c[0] and ctrl_c[1] == ctrl_shift_c[2]
        assert all(c > 0 for c in synth.parse_shortcut("Ctrl+Shift+T"))
        assert all(c > 0 for c in synth.parse_shortcut("Super+D"))
        assert all(c > 0 for c in synth.parse_shortcut("Shift+Tab"))
        assert all(c > 0 for c in synth.parse_shortcut("Escape"))
        assert all(c > 0 for c in synth.parse_shortcut("Ctrl+-"))
    finally:
        disp.close()
