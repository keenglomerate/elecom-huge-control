"""Isolated /dev/uinput virtual mouse creation & lifecycle test."""

import pytest

from elecom_huge_control.uinput_proxy import UInputTrackballProxy, is_uinput_available


def test_uinput_proxy_lifecycle() -> None:
    if not is_uinput_available():
        pytest.skip("/dev/uinput is not writable in this environment")

    proxy = UInputTrackballProxy(name="ELECOM_HUGE_PYTEST_VIRTUAL")
    try:
        assert proxy.fd >= 0
        proxy.move(0, 0)
        proxy.set_button(10, True)
        assert proxy.button_state[10] is True
        proxy.set_button(10, False)
        assert proxy.button_state[10] is False
        proxy.set_button(11, True)
        assert proxy.button_state[11] is True
        proxy.release_all()
        assert proxy.button_state[11] is False
    finally:
        proxy.close()
        assert proxy.fd == -1
