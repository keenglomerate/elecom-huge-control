"""Unit tests for scroll wheel anti-jitter and click switch debouncing filters."""

from elecom_huge_control.filters import ButtonDebouncer, ScrollAntiJitterFilter


def test_scroll_reversal_jitter_blocked_and_confirmed_reversal_allowed() -> None:
    sf = ScrollAntiJitterFilter(enabled=True, mute_wheel=False, reversal_lock_ms=180, debounce_ms=25)
    assert sf.feed_step(-1, 1000.0) == -1
    assert sf.feed_step(-1, 1060.0) == -1
    # Single opposite glitch within 180ms is suppressed
    assert sf.feed_step(+1, 1100.0) == 0
    assert sf.feed_step(-1, 1140.0) == -1
    assert sf.stats.glitches_blocked == 1

    # Two consecutive opposite ticks inside lock window confirm intentional reversal
    assert sf.feed_step(+1, 1190.0) == 0
    assert sf.feed_step(+1, 1230.0) == +1
    assert sf.stats.glitches_blocked == 2

    # Opposite tick after lock window expires passes immediately
    assert sf.feed_step(-1, 1500.0) == -1
    assert sf.stats.passed_ticks == 5


def test_scroll_micro_bounce_and_strict_start_confirm() -> None:
    sf = ScrollAntiJitterFilter(enabled=True, reversal_lock_ms=180, debounce_ms=25, require_confirm=False)
    assert sf.feed_step(-1, 1000.0) == -1
    assert sf.feed_step(-1, 1012.0) == 0  # < 25ms duplicate bounce blocked
    assert sf.stats.glitches_blocked == 1

    sf_strict = ScrollAntiJitterFilter(enabled=True, require_confirm=True)
    assert sf_strict.feed_step(-1, 1000.0) == 0   # First tick from idle held
    assert sf_strict.feed_step(-1, 1120.0) == -1  # Second same-dir tick within 350ms starts scroll
    assert sf_strict.feed_step(-1, 1170.0) == -1  # Subsequent scroll ticks pass directly


def test_scroll_raw_valuator_sign_decay_mute_and_disabled() -> None:
    sf = ScrollAntiJitterFilter(enabled=True, reversal_lock_ms=180, debounce_ms=25)
    # X11 Rel Vert Scroll: +120 = Down (-1), -120 = Up (+1)
    assert sf.feed_raw_valuator(120.0, 1000.0) == -1
    assert sf.feed_raw_valuator(-120.0, 1040.0) == 0
    assert sf.feed_raw_valuator(120.0, 1080.0) == -1

    # Partial valuator accumulation decays after >250ms idle gap
    assert sf.feed_raw_valuator(60.0, 2000.0) == 0
    assert sf.feed_raw_valuator(60.0, 2400.0) == 0  # Old +60 decayed; new +60 < 120

    # Mute blocks all ticks
    sf.configure(enabled=True, mute_wheel=True, reversal_lock_ms=180, debounce_ms=25, require_confirm=False)
    assert sf.feed_raw_valuator(120.0, 2500.0) == 0

    # Disabled passes every tick untouched
    sf.reset()
    sf.configure(enabled=False, mute_wheel=False, reversal_lock_ms=180, debounce_ms=25, require_confirm=False)
    assert sf.feed_step(-1, 3000.0) == -1
    assert sf.feed_step(+1, 3010.0) == +1


def test_button_debouncer_dropout_bridging_and_chatter_guard() -> None:
    db = ButtonDebouncer(enabled=True, release_debounce_ms=55, chatter_guard_ms=50)
    # Eager 0ms press
    assert db.on_raw_event(True, 0.0) is True
    assert db.logical_down is True

    # Brief dropout during drag: release at 100ms, re-contact at 125ms (< 55ms)
    assert db.on_raw_event(False, 100.0) is None
    assert db.next_deadline_ms() == 155.0
    assert db.on_raw_event(True, 125.0) is None
    assert db.next_deadline_ms() is None
    assert db.stats.dropouts_bridged == 1
    assert db.logical_down is True

    # Genuine release at 300ms completes after 55ms timer expires
    assert db.on_raw_event(False, 300.0) is None
    assert db.poll(340.0) is None
    assert db.poll(355.0) is False
    assert db.logical_down is False

    # Bounce press 25ms after logical release (< 50ms chatter guard) is suppressed
    assert db.on_raw_event(True, 380.0) is None
    assert db.on_raw_event(False, 390.0) is None
    assert db.stats.bounces_blocked == 1

    # Intentional second click after chatter guard window succeeds immediately
    assert db.on_raw_event(True, 450.0) is True


def test_button_debouncer_disabled_and_force_release() -> None:
    db = ButtonDebouncer(enabled=False, release_debounce_ms=55, chatter_guard_ms=50)
    assert db.on_raw_event(True, 0.0) is True
    assert db.on_raw_event(False, 10.0) is False
    assert db.on_raw_event(True, 20.0) is True
    assert db.force_release() is True
    assert db.force_release() is False
