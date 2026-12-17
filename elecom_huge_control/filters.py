"""Signal-processing filters for sticky/jittery scroll wheels and worn click switches."""

from __future__ import annotations

from dataclasses import dataclass


@dataclass
class ScrollFilterStats:
    passed_ticks: int = 0
    glitches_blocked: int = 0


class ScrollAntiJitterFilter:
    """Filters mechanical encoder reversal jitter, micro-bounces, and sticky twitch ticks."""

    def __init__(
        self,
        enabled: bool = True,
        mute_wheel: bool = False,
        reversal_lock_ms: int = 180,
        debounce_ms: int = 25,
        require_confirm: bool = False,
    ) -> None:
        self.enabled = bool(enabled)
        self.mute_wheel = bool(mute_wheel)
        self.reversal_lock_ms = max(0, int(reversal_lock_ms))
        self.debounce_ms = max(0, int(debounce_ms))
        self.require_confirm = bool(require_confirm)

        self.accum_raw: float = 0.0
        self.last_raw_ms: float = 0.0
        self.last_dir: int = 0  # +1 = up, -1 = down, 0 = none
        self.last_accepted_ms: float = -1e9
        self.pending_opposite_count: int = 0
        self.pending_start_dir: int = 0
        self.pending_start_ms: float = -1e9
        self.stats = ScrollFilterStats()

    def configure(
        self,
        enabled: bool,
        mute_wheel: bool,
        reversal_lock_ms: int,
        debounce_ms: int,
        require_confirm: bool,
    ) -> None:
        self.enabled = bool(enabled)
        self.mute_wheel = bool(mute_wheel)
        self.reversal_lock_ms = max(0, int(reversal_lock_ms))
        self.debounce_ms = max(0, int(debounce_ms))
        self.require_confirm = bool(require_confirm)

    def reset(self) -> None:
        self.accum_raw = 0.0
        self.last_raw_ms = 0.0
        self.last_dir = 0
        self.last_accepted_ms = -1e9
        self.pending_opposite_count = 0
        self.pending_start_dir = 0
        self.pending_start_ms = -1e9

    def reset_stats(self) -> None:
        self.stats = ScrollFilterStats()

    def feed_raw_valuator(self, raw_delta: float, now_ms: float) -> int:
        """Convert X11 Rel Vert Scroll valuator deltas (120 per detent) into filtered wheel steps.

        X11 convention: raw_delta > 0 means Scroll Down (-1 step), raw_delta < 0 means Scroll Up (+1 step).
        """
        if self.last_raw_ms > 0.0 and (now_ms - self.last_raw_ms) > 250.0:
            self.accum_raw = 0.0
        self.last_raw_ms = now_ms
        self.accum_raw += float(raw_delta)

        emitted = 0
        while self.accum_raw >= 120.0:
            self.accum_raw -= 120.0
            emitted += self.feed_step(-1, now_ms)
        while self.accum_raw <= -120.0:
            self.accum_raw += 120.0
            emitted += self.feed_step(+1, now_ms)
        return emitted

    def feed_step(self, direction: int, now_ms: float) -> int:
        if direction not in (-1, 1):
            return 0

        if self.mute_wheel:
            self.stats.glitches_blocked += 1
            return 0

        if not self.enabled:
            self.last_dir = direction
            self.last_accepted_ms = now_ms
            self.stats.passed_ticks += 1
            return direction

        dt_since_accept = now_ms - self.last_accepted_ms

        # 1. Rapid duplicate contact bounce check
        if self.last_accepted_ms > -1e8 and dt_since_accept < self.debounce_ms and direction == self.last_dir:
            self.stats.glitches_blocked += 1
            return 0

        # 2. Reversal-jitter lock: require 2 consecutive opposite ticks inside lock window
        if self.last_dir != 0 and direction == -self.last_dir and dt_since_accept < self.reversal_lock_ms:
            self.pending_opposite_count += 1
            if self.pending_opposite_count < 2:
                self.stats.glitches_blocked += 1
                return 0
            # Second consecutive opposite tick confirms real direction reversal
            self.pending_opposite_count = 0
            self.pending_start_dir = 0
            self.last_dir = direction
            self.last_accepted_ms = now_ms
            self.stats.passed_ticks += 1
            return direction

        # Reset opposite counter once we see non-opposite or move past the reversal window
        self.pending_opposite_count = 0

        # 3. Optional strict start confirm: require 2 same-dir ticks within 350ms from idle
        idle_threshold = max(self.reversal_lock_ms, 260)
        if self.require_confirm and dt_since_accept >= idle_threshold:
            if self.pending_start_dir == direction and (now_ms - self.pending_start_ms) <= 350.0:
                self.pending_start_dir = 0
                self.last_dir = direction
                self.last_accepted_ms = now_ms
                self.stats.passed_ticks += 1
                return direction
            self.pending_start_dir = direction
            self.pending_start_ms = now_ms
            self.stats.glitches_blocked += 1
            return 0

        self.pending_start_dir = 0
        self.last_dir = direction
        self.last_accepted_ms = now_ms
        self.stats.passed_ticks += 1
        return direction


@dataclass
class DebouncerStats:
    bounces_blocked: int = 0
    dropouts_bridged: int = 0


class ButtonDebouncer:
    """Eager-press button debouncer that bridges hold dropouts and blocks release chatter."""

    def __init__(
        self,
        enabled: bool = True,
        release_debounce_ms: int = 55,
        chatter_guard_ms: int = 50,
    ) -> None:
        self.enabled = bool(enabled)
        self.release_debounce_ms = max(0, int(release_debounce_ms))
        self.chatter_guard_ms = max(0, int(chatter_guard_ms))

        self.logical_down: bool = False
        self.pending_release_at_ms: float | None = None
        self.last_logical_release_ms: float = -1e9
        self.suppressed_press: bool = False
        self.stats = DebouncerStats()

    def configure(self, enabled: bool, release_debounce_ms: int, chatter_guard_ms: int) -> None:
        self.enabled = bool(enabled)
        self.release_debounce_ms = max(0, int(release_debounce_ms))
        self.chatter_guard_ms = max(0, int(chatter_guard_ms))
        if not self.enabled:
            self.pending_release_at_ms = None
            self.suppressed_press = False

    def reset_stats(self) -> None:
        self.stats = DebouncerStats()

    def on_raw_event(self, pressed: bool, now_ms: float) -> bool | None:
        """Process a raw press/release. Returns True (emit down), False (emit up), or None."""
        if not self.enabled:
            self.pending_release_at_ms = None
            self.suppressed_press = False
            if pressed == self.logical_down:
                return None
            self.logical_down = pressed
            if not pressed:
                self.last_logical_release_ms = now_ms
            return pressed

        if pressed:
            if self.logical_down:
                if self.pending_release_at_ms is not None:
                    self.pending_release_at_ms = None
                    self.stats.dropouts_bridged += 1
                return None

            if (now_ms - self.last_logical_release_ms) < self.chatter_guard_ms:
                self.suppressed_press = True
                self.stats.bounces_blocked += 1
                return None

            self.logical_down = True
            self.suppressed_press = False
            return True

        # Raw release
        if self.suppressed_press:
            self.suppressed_press = False
            return None

        if not self.logical_down:
            return None

        if self.release_debounce_ms <= 0:
            self.logical_down = False
            self.last_logical_release_ms = now_ms
            return False

        self.pending_release_at_ms = now_ms + self.release_debounce_ms
        return None

    def poll(self, now_ms: float) -> bool | None:
        """Check if a pending release debounce timer expired. Returns False if released."""
        if self.pending_release_at_ms is not None and now_ms >= self.pending_release_at_ms:
            self.pending_release_at_ms = None
            self.logical_down = False
            self.last_logical_release_ms = now_ms
            return False
        return None

    def next_deadline_ms(self) -> float | None:
        return self.pending_release_at_ms

    def force_release(self) -> bool:
        """Force logical state up (returns True if caller should emit release)."""
        was_down = self.logical_down
        self.logical_down = False
        self.pending_release_at_ms = None
        self.suppressed_press = False
        return was_down
