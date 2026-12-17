"""Virtual /dev/uinput mouse proxy for filtered pointer, scroll, and click events."""

from __future__ import annotations

import fcntl
import os
import struct
import time

from .constants import VIRTUAL_DEVICE_NAME

# Linux <linux/uinput.h> and <linux/input-event-codes.h> constants (x86_64)
UI_SET_EVBIT = 0x40045564
UI_SET_KEYBIT = 0x40045565
UI_SET_RELBIT = 0x40045566
UI_DEV_CREATE = 0x5501
UI_DEV_DESTROY = 0x5502

EV_SYN = 0x00
EV_KEY = 0x01
EV_REL = 0x02

SYN_REPORT = 0x00

REL_X = 0x00
REL_Y = 0x01
REL_HWHEEL = 0x06
REL_WHEEL = 0x08
REL_WHEEL_HI_RES = 0x0B
REL_HWHEEL_HI_RES = 0x0C

X11_TO_EVDEV_BUTTON = {
    1: 0x110,   # BTN_LEFT
    2: 0x112,   # BTN_MIDDLE
    3: 0x111,   # BTN_RIGHT
    8: 0x113,   # BTN_SIDE
    9: 0x114,   # BTN_EXTRA
    10: 0x115,  # BTN_FORWARD
    11: 0x116,  # BTN_BACK
    12: 0x117,  # BTN_TASK
}


def is_uinput_available() -> bool:
    return os.path.exists("/dev/uinput") and os.access("/dev/uinput", os.W_OK)


class UInputTrackballProxy:
    """Emits filtered motion, scroll, and mouse click events via /dev/uinput."""

    def __init__(self, name: str = VIRTUAL_DEVICE_NAME) -> None:
        self.name = name
        self.fd = os.open("/dev/uinput", os.O_WRONLY | os.O_NONBLOCK)
        self.button_state: dict[int, bool] = {btn: False for btn in X11_TO_EVDEV_BUTTON}
        try:
            fcntl.ioctl(self.fd, UI_SET_EVBIT, EV_KEY)
            fcntl.ioctl(self.fd, UI_SET_EVBIT, EV_REL)
            for rel_code in (REL_X, REL_Y, REL_HWHEEL, REL_WHEEL, REL_WHEEL_HI_RES, REL_HWHEEL_HI_RES):
                fcntl.ioctl(self.fd, UI_SET_RELBIT, rel_code)
            for key_code in X11_TO_EVDEV_BUTTON.values():
                fcntl.ioctl(self.fd, UI_SET_KEYBIT, key_code)

            name_bytes = name.encode("utf-8")[:79]
            uinput_user_dev = struct.pack(
                "80sHHHH" + "i" + "64i" * 4,
                name_bytes,
                0x03,    # BUS_USB
                0x1209,  # Generic FOSS USB VID
                0x4847,  # 'HG'
                1,
                0,
                *([0] * 256),
            )
            os.write(self.fd, uinput_user_dev)
            fcntl.ioctl(self.fd, UI_DEV_CREATE)
        except Exception:
            try:
                os.close(self.fd)
            except OSError:
                pass
            self.fd = -1
            raise

    def _emit(self, ev_type: int, code: int, value: int) -> None:
        if self.fd < 0:
            return
        os.write(self.fd, struct.pack("llHHi", 0, 0, ev_type, code, int(value)))

    def _syn(self) -> None:
        self._emit(EV_SYN, SYN_REPORT, 0)

    def move(self, dx: int, dy: int) -> None:
        if self.fd < 0 or (dx == 0 and dy == 0):
            return
        if dx != 0:
            self._emit(EV_REL, REL_X, dx)
        if dy != 0:
            self._emit(EV_REL, REL_Y, dy)
        self._syn()

    def scroll_vert(self, steps: int) -> None:
        if self.fd < 0 or steps == 0:
            return
        self._emit(EV_REL, REL_WHEEL, steps)
        self._emit(EV_REL, REL_WHEEL_HI_RES, steps * 120)
        self._syn()

    def scroll_horiz(self, steps: int) -> None:
        if self.fd < 0 or steps == 0:
            return
        self._emit(EV_REL, REL_HWHEEL, steps)
        self._emit(EV_REL, REL_HWHEEL_HI_RES, steps * 120)
        self._syn()

    def set_button(self, x11_btn: int, down: bool) -> None:
        code = X11_TO_EVDEV_BUTTON.get(x11_btn)
        if code is None or self.fd < 0:
            return
        down_b = bool(down)
        if self.button_state.get(x11_btn) == down_b:
            return
        self.button_state[x11_btn] = down_b
        self._emit(EV_KEY, code, 1 if down_b else 0)
        self._syn()

    def click(self, x11_btn: int, count: int = 1) -> None:
        for i in range(count):
            self.set_button(x11_btn, True)
            time.sleep(0.015)
            self.set_button(x11_btn, False)
            if i < count - 1:
                time.sleep(0.045)

    def release_all(self) -> None:
        if self.fd < 0:
            return
        released = False
        for btn, is_down in list(self.button_state.items()):
            if is_down:
                code = X11_TO_EVDEV_BUTTON[btn]
                self.button_state[btn] = False
                self._emit(EV_KEY, code, 0)
                released = True
        if released:
            self._syn()

    def close(self) -> None:
        if self.fd < 0:
            return
        try:
            self.release_all()
        except Exception:
            pass
        try:
            fcntl.ioctl(self.fd, UI_DEV_DESTROY)
        except Exception:
            pass
        try:
            os.close(self.fd)
        except OSError:
            pass
        self.fd = -1
