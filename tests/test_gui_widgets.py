"""Widget, layout hit-testing, shortcut capture, and icon rendering tests."""

import os

import pytest
from PyQt5.QtCore import QEvent, Qt
from PyQt5.QtGui import QKeyEvent
from PyQt5.QtWidgets import QApplication

from elecom_huge_control.constants import BUTTON_ORDER
from elecom_huge_control.gui import ElecomHugeDiagramWidget, ShortcutCaptureButton
from elecom_huge_control.icons import render_trackball_pixmap


@pytest.fixture(scope="session")
def qapp():
    if not os.environ.get("DISPLAY") and not os.environ.get("QT_QPA_PLATFORM"):
        os.environ["QT_QPA_PLATFORM"] = "offscreen"
    app = QApplication.instance() or QApplication([])
    yield app


def test_shortcut_capture_button(qapp) -> None:
    btn = ShortcutCaptureButton()
    captured: list[str] = []
    btn.shortcutRecorded.connect(captured.append)

    # Bare modifier must not emit
    btn.setChecked(True)
    btn.keyPressEvent(QKeyEvent(QEvent.KeyPress, Qt.Key_Control, Qt.ControlModifier))
    assert captured == []
    assert btn.isChecked()

    # Ctrl+C
    btn.keyPressEvent(QKeyEvent(QEvent.KeyPress, Qt.Key_C, Qt.ControlModifier))
    assert captured[-1] == "Ctrl+C"
    assert not btn.isChecked()

    # Shift+Tab via Key_Backtab
    btn.setChecked(True)
    btn.keyPressEvent(QKeyEvent(QEvent.KeyPress, Qt.Key_Backtab, Qt.ShiftModifier))
    assert captured[-1] == "Shift+Tab"

    # Escape recorded as shortcut
    btn.setChecked(True)
    btn.keyPressEvent(QKeyEvent(QEvent.KeyPress, Qt.Key_Escape, Qt.NoModifier))
    assert captured[-1] == "Escape"

    # F5
    btn.setChecked(True)
    btn.keyPressEvent(QKeyEvent(QEvent.KeyPress, Qt.Key_F5, Qt.NoModifier))
    assert captured[-1] == "F5"


def test_diagram_widget_real_photo_and_hit_testing(qapp) -> None:
    diag = ElecomHugeDiagramWidget()
    diag.resize(520, 560)
    assert not diag.photo_pixmap.isNull()

    photo_rect, card_rects, pin_pts = diag._compute_layout()
    assert photo_rect.width() > 150 and photo_rect.height() > 200
    assert set(card_rects.keys()) == set(BUTTON_ORDER)
    assert set(pin_pts.keys()) == set(BUTTON_ORDER)

    # Every callout card and photo pin resolves to its button ID without overlap
    rect_list = list(card_rects.values())
    for i in range(len(rect_list)):
        for j in range(i + 1, len(rect_list)):
            assert not rect_list[i].intersects(rect_list[j])

    for btn_id in BUTTON_ORDER:
        assert diag._hit_test(card_rects[btn_id].center()) == btn_id
        assert diag._hit_test(pin_pts[btn_id]) == btn_id
        assert photo_rect.contains(pin_pts[btn_id])


def test_render_tray_pixmaps(qapp) -> None:
    for state in ("active", "precision", "paused"):
        pm = render_trackball_pixmap(64, state=state)
        assert not pm.isNull()
        assert pm.width() == 64 and pm.height() == 64
