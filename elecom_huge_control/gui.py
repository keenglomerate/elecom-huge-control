"""PyQt5 GUI and System Tray application for ELECOM HUGE Control."""

from __future__ import annotations

import copy
import os
import select
import shutil
import signal
import subprocess
import sys
import time
from typing import Any

from PyQt5.QtCore import QPointF, QRectF, Qt, QThread, QTimer, pyqtSignal
from PyQt5.QtGui import (
    QBrush,
    QColor,
    QFont,
    QKeyEvent,
    QPainter,
    QPainterPath,
    QPen,
    QPixmap,
    QRadialGradient,
)
from PyQt5.QtNetwork import QLocalServer, QLocalSocket
from PyQt5.QtWidgets import (
    QApplication,
    QCheckBox,
    QComboBox,
    QDialog,
    QDialogButtonBox,
    QFrame,
    QGridLayout,
    QGroupBox,
    QHBoxLayout,
    QInputDialog,
    QLabel,
    QLineEdit,
    QListWidget,
    QListWidgetItem,
    QMainWindow,
    QMenu,
    QMessageBox,
    QPushButton,
    QScrollArea,
    QSlider,
    QSplitter,
    QStackedWidget,
    QSystemTrayIcon,
    QTabWidget,
    QTextEdit,
    QVBoxLayout,
    QWidget,
)

import Xlib.XK
import Xlib.display
import Xlib.ext.xinput as xi

from .config import (
    deep_copy_profile,
    format_action_summary,
    load_config,
    make_profile,
    save_config,
    sync_ball_scroll_button,
)
from .constants import (
    ACTION_TYPES,
    APP_NAME,
    ASSET_MOUSE_PNG,
    AUTOSTART_PATH,
    BUTTON_ORDER,
    BUTTONS,
    HOLD_KEY_PRESETS,
    MEDIA_ACTIONS,
    MOUSE_TARGET_BUTTONS,
    PROFILE_TEMPLATES,
    SHORTCUT_PRESETS,
    make_default_buttons,
    make_default_fixes,
)
from .daemon import is_daemon_running, send_ipc_command
from .icons import ensure_checkmark_icon_file, ensure_desktop_icon_file, make_app_icon
from .x11_backend import (
    ElecomDevice,
    find_elecom_devices,
    find_virtual_proxy_device,
    generate_xorg_conf,
    get_device_props,
    init_xi2,
    list_open_window_classes,
    parse_raw_xi_event,
    read_live_pointer_settings,
    recover_all_elecom_devices,
)

GUI_SOCKET_NAME = "elecom-huge-control-gui"

DARK_STYLESHEET = """
QMainWindow, QDialog {
    background-color: #13161d;
    color: #e6ebf5;
}
QWidget {
    color: #e6ebf5;
    font-family: "Ubuntu", "Noto Sans", "Segoe UI", sans-serif;
    font-size: 10pt;
}
QFrame#HeaderBar {
    background-color: #191d27;
    border-bottom: 1px solid #2a3040;
}
QFrame#Card, QGroupBox {
    background-color: #1a1f29;
    border: 1px solid #2b3242;
    border-radius: 10px;
}
QFrame#StatTile {
    background-color: #131822;
    border: 1px solid #2a3446;
    border-radius: 8px;
    padding: 8px;
}
QGroupBox {
    margin-top: 14px;
    padding: 14px 12px 12px 12px;
    font-weight: 600;
}
QGroupBox::title {
    subcontrol-origin: margin;
    subcontrol-position: top left;
    left: 12px;
    padding: 0 6px;
    color: #f2f5fa;
}
QTabWidget::pane {
    border: none;
    background: transparent;
}
QTabBar::tab {
    background: #1a1f29;
    color: #9ba5b8;
    padding: 9px 18px;
    margin-right: 6px;
    border-top-left-radius: 8px;
    border-top-right-radius: 8px;
    border: 1px solid #262c3a;
    border-bottom: none;
}
QTabBar::tab:selected {
    background: #232936;
    color: #ffffff;
    border-color: #3a4358;
}
QTabBar::tab:hover:!selected {
    background: #202531;
    color: #d8e0ef;
}
QPushButton {
    background-color: #252b38;
    border: 1px solid #353d50;
    border-radius: 6px;
    padding: 7px 13px;
    font-weight: 600;
}
QPushButton:hover {
    background-color: #2e3647;
    border-color: #4a5570;
}
QPushButton:pressed {
    background-color: #1d222d;
}
QPushButton#PrimaryBtn {
    background-color: #c82337;
    border-color: #e0374c;
    color: #ffffff;
}
QPushButton#PrimaryBtn:hover {
    background-color: #da2b41;
}
QPushButton#RescueBtn {
    background-color: #1d3548;
    border: 1px solid #35678e;
    color: #bfe4ff;
}
QPushButton#RescueBtn:hover {
    background-color: #25445c;
    border-color: #4b8bbc;
}
QPushButton#RecordBtn {
    background-color: #1f2b3d;
    border: 1px solid #3a547a;
    color: #9ec5ff;
}
QPushButton#RecordBtn:checked {
    background-color: #b42336;
    border-color: #ff5c72;
    color: #ffffff;
}
QComboBox, QLineEdit, QListWidget, QTextEdit {
    background-color: #12151c;
    border: 1px solid #2f3647;
    border-radius: 6px;
    padding: 6px 9px;
    selection-background-color: #c82337;
}
QComboBox:hover, QLineEdit:focus, QTextEdit:focus {
    border-color: #c82337;
}
QComboBox::drop-down {
    border: none;
    width: 24px;
}
QListWidget::item {
    padding: 5px 8px;
    border-radius: 5px;
}
QListWidget::item:selected {
    background-color: #c82337;
    color: #ffffff;
}
QSlider::groove:horizontal {
    height: 6px;
    background: #272d3b;
    border-radius: 3px;
}
QSlider::handle:horizontal {
    background: #e13248;
    border: 2px solid #ffffff;
    width: 16px;
    height: 16px;
    margin: -6px 0;
    border-radius: 9px;
}
QSlider::sub-page:horizontal {
    background: #c82337;
    border-radius: 3px;
}
QCheckBox {
    spacing: 8px;
}
QCheckBox::indicator {
    width: 17px;
    height: 17px;
    border-radius: 4px;
    border: 1px solid #434c63;
    background: #12151c;
}
QCheckBox::indicator:checked {
    background: #c82337;
    border-color: #e6495d;
}
QLabel#Muted {
    color: #8f99ad;
    font-size: 9pt;
}
QLabel#PillConnected {
    background-color: #173324;
    border: 1px solid #2b6f4a;
    color: #6ce89f;
    border-radius: 12px;
    padding: 4px 12px;
    font-weight: 600;
    font-size: 9pt;
}
QLabel#PillDisconnected {
    background-color: #362516;
    border: 1px solid #754922;
    color: #ffc078;
    border-radius: 12px;
    padding: 4px 12px;
    font-weight: 600;
    font-size: 9pt;
}
QFrame#WarningBanner {
    background-color: #382217;
    border: 1px solid #8a4b25;
    border-radius: 8px;
    padding: 8px;
}
"""


def _resolve_bin(name: str) -> str:
    local_bin = os.path.expanduser(f"~/.local/bin/{name}")
    if os.path.isfile(local_bin) and os.access(local_bin, os.X_OK):
        return local_bin
    found = shutil.which(name)
    if found:
        return found
    return f"/usr/bin/{name}"


def sync_autostart_file(enabled: bool, start_minimized: bool) -> None:
    if enabled:
        AUTOSTART_PATH.parent.mkdir(parents=True, exist_ok=True)
        icon_path = ensure_desktop_icon_file()
        exec_cmd = (
            f"{_resolve_bin('elecom-huge-control')} --tray"
            if start_minimized
            else _resolve_bin("elecom-huge-daemon")
        )
        desktop = (
            "[Desktop Entry]\n"
            "Type=Application\n"
            f"Name={APP_NAME}\n"
            "Comment=Customize ELECOM HUGE TrackBall buttons, ball-scroll, and hardware fixes\n"
            f"Exec={exec_cmd}\n"
            f"Icon={icon_path}\n"
            "Terminal=false\n"
            "Categories=Utility;Settings;HardwareSettings;\n"
            "X-GNOME-Autostart-enabled=true\n"
        )
        AUTOSTART_PATH.write_text(desktop, encoding="utf-8")
    else:
        if AUTOSTART_PATH.exists():
            try:
                AUTOSTART_PATH.unlink()
            except OSError:
                pass


def ensure_daemon_started() -> None:
    if is_daemon_running():
        return
    daemon_bin = _resolve_bin("elecom-huge-daemon")
    if os.path.isfile(daemon_bin) and os.access(daemon_bin, os.X_OK):
        cmd = [daemon_bin]
    else:
        cmd = ["/usr/bin/python3", "-m", "elecom_huge_control.daemon"]
    subprocess.Popen(
        cmd,
        start_new_session=True,
        stdout=subprocess.DEVNULL,
        stderr=subprocess.DEVNULL,
    )
    for _ in range(25):
        time.sleep(0.1)
        if is_daemon_running():
            break


class LiveButtonListener(QThread):
    """Watches XInput2 XI_RawButtonPress on Elecom Huge devices for live button testing."""

    buttonDetected = pyqtSignal(int)

    def __init__(self, parent: QWidget | None = None) -> None:
        super().__init__(parent)
        self.target_ids: set[int] = set()

    def set_target_ids(self, dev_ids: list[int]) -> None:
        self.target_ids = set(dev_ids)

    def run(self) -> None:
        try:
            disp = Xlib.display.Display()
            init_xi2(disp)
            root = disp.screen().root
            root.xinput_select_events([(xi.AllDevices, xi.RawButtonPressMask)])
            disp.sync()
        except Exception:
            return

        x_fd = disp.fileno()
        try:
            while not self.isInterruptionRequested():
                while disp.pending_events():
                    ev = disp.next_event()
                    if hasattr(ev, "evtype") and ev.evtype == xi.RawButtonPress:
                        dev_id, btn, flags, _ts, _rv = parse_raw_xi_event(ev)
                        if (flags & (1 << 16)) or btn in (4, 5, 6, 7):
                            continue
                        if dev_id in self.target_ids and btn in BUTTON_ORDER:
                            self.buttonDetected.emit(btn)
                try:
                    select.select([x_fd], [], [], 0.2)
                except (InterruptedError, ValueError):
                    break
        finally:
            try:
                disp.close()
            except Exception:
                pass


class ShortcutCaptureButton(QPushButton):
    """Interactive key combination recorder supporting Ctrl/Shift/Alt/Super + key."""

    shortcutRecorded = pyqtSignal(str)

    _MODIFIER_KEYS = {
        Qt.Key_Control,
        Qt.Key_Shift,
        Qt.Key_Alt,
        Qt.Key_AltGr,
        Qt.Key_Meta,
        Qt.Key_Super_L,
        Qt.Key_Super_R,
    }

    _QT_KEY_NAMES = {
        Qt.Key_Return: "Return",
        Qt.Key_Enter: "Return",
        Qt.Key_Escape: "Escape",
        Qt.Key_Tab: "Tab",
        Qt.Key_Backtab: "Tab",
        Qt.Key_Backspace: "BackSpace",
        Qt.Key_Delete: "Delete",
        Qt.Key_Insert: "Insert",
        Qt.Key_Home: "Home",
        Qt.Key_End: "End",
        Qt.Key_PageUp: "Page_Up",
        Qt.Key_PageDown: "Page_Down",
        Qt.Key_Left: "Left",
        Qt.Key_Right: "Right",
        Qt.Key_Up: "Up",
        Qt.Key_Down: "Down",
        Qt.Key_Space: "space",
        Qt.Key_Print: "Print",
        Qt.Key_Menu: "Menu",
        Qt.Key_Minus: "-",
        Qt.Key_Equal: "=",
        Qt.Key_Plus: "+",
        Qt.Key_Slash: "/",
        Qt.Key_Backslash: "\\",
        Qt.Key_BracketLeft: "[",
        Qt.Key_BracketRight: "]",
        Qt.Key_Comma: ",",
        Qt.Key_Period: ".",
        Qt.Key_Semicolon: ";",
        Qt.Key_Apostrophe: "'",
        Qt.Key_QuoteLeft: "`",
    }

    def __init__(self, parent: QWidget | None = None) -> None:
        super().__init__("Click to Record Shortcut...", parent)
        self.setObjectName("RecordBtn")
        self.setCheckable(True)
        self.toggled.connect(self._on_toggled)

    def _on_toggled(self, checked: bool) -> None:
        if checked:
            self.setText("Press Keys Now (Click again to cancel)...")
            self.setFocus(Qt.OtherFocusReason)
        else:
            self.setText("Click to Record Shortcut...")

    def focusOutEvent(self, event: Any) -> None:
        if self.isChecked():
            self.setChecked(False)
        super().focusOutEvent(event)

    def keyPressEvent(self, event: QKeyEvent) -> None:
        if not self.isChecked():
            super().keyPressEvent(event)
            return

        key = event.key()
        if key in self._MODIFIER_KEYS:
            return

        mods = event.modifiers()
        parts: list[str] = []
        if mods & Qt.ControlModifier:
            parts.append("Ctrl")
        if mods & Qt.AltModifier:
            parts.append("Alt")
        if (mods & Qt.ShiftModifier) or key == Qt.Key_Backtab:
            parts.append("Shift")
        if mods & Qt.MetaModifier:
            parts.append("Super")

        key_name = self._resolve_key_name(event)
        if key_name:
            parts.append(key_name)
            combo = "+".join(parts)
            self.setChecked(False)
            self.shortcutRecorded.emit(combo)
        event.accept()

    def _resolve_key_name(self, event: QKeyEvent) -> str:
        key = event.key()
        if key in self._QT_KEY_NAMES:
            return self._QT_KEY_NAMES[key]
        if Qt.Key_F1 <= key <= Qt.Key_F24:
            return f"F{key - Qt.Key_F1 + 1}"
        if Qt.Key_A <= key <= Qt.Key_Z:
            return chr(ord("A") + (key - Qt.Key_A))
        if Qt.Key_0 <= key <= Qt.Key_9:
            return chr(ord("0") + (key - Qt.Key_0))

        vk = event.nativeVirtualKey()
        if vk:
            name = Xlib.XK.keysym_to_string(vk)
            if name:
                return name
        text = event.text()
        if text and len(text) == 1 and text.isprintable():
            return text.upper() if text.isalpha() else text
        return ""


class ElecomHugeDiagramWidget(QWidget):
    """Real ELECOM HUGE photo diagram with clickable pins, leader lines, and callout cards."""

    buttonSelected = pyqtSignal(int)

    # Exact normalized (x, y) pin coordinates on assets/elecom_huge.png (546 x 838)
    PHOTO_PINS = {
        10: (0.114, 0.267),  # Fn1
        11: (0.194, 0.339),  # Fn2
        9: (0.187, 0.406),   # Fwd (upper thumb button above wheel)
        8: (0.242, 0.434),   # Back (thumb button beside wheel)
        2: (0.190, 0.480),   # Middle / Scroll Wheel press
        1: (0.297, 0.561),   # Left Click (L)
        3: (0.645, 0.177),   # Right Click (R)
        12: (0.751, 0.206),  # Fn3
    }

    LEFT_RAIL_ORDER = [10, 11, 9, 8, 2, 1]
    RIGHT_RAIL_ORDER = [3, 12]

    def __init__(self, parent: QWidget | None = None) -> None:
        super().__init__(parent)
        self.setMinimumSize(460, 490)
        self.setMouseTracking(True)
        self.selected_btn = 10
        self.hover_btn: int | None = None
        self.flashed_btn: int | None = None
        self.profile: dict[str, Any] = {}
        self.fixes: dict[str, Any] = {}

        self.photo_pixmap = QPixmap(str(ASSET_MOUSE_PNG)) if ASSET_MOUSE_PNG.exists() else QPixmap()
        self._scaled_cache_key: tuple[int, int] | None = None
        self._scaled_photo: QPixmap | None = None

        self._flash_timer = QTimer(self)
        self._flash_timer.setSingleShot(True)
        self._flash_timer.timeout.connect(self._clear_flash)

    def set_profile(self, profile: dict[str, Any], fixes: dict[str, Any] | None = None) -> None:
        self.profile = profile
        if fixes is not None:
            self.fixes = fixes
        self.update()

    def set_selected_button(self, btn_id: int) -> None:
        if btn_id in BUTTONS:
            self.selected_btn = btn_id
            self.update()

    def flash_button(self, btn_id: int) -> None:
        self.flashed_btn = btn_id
        self.update()
        self._flash_timer.start(750)

    def _clear_flash(self) -> None:
        self.flashed_btn = None
        self.update()

    def _compute_layout(self) -> tuple[QRectF, dict[int, QRectF], dict[int, QPointF]]:
        w = float(self.width())
        h = float(self.height())
        pad_x = 12.0
        pad_y = 14.0

        left_w = max(124.0, min(148.0, w * 0.275))
        right_w = max(116.0, min(138.0, w * 0.255))

        # Center box for the real photo
        center_x = pad_x + left_w + 16.0
        center_w = max(140.0, w - (pad_x * 2 + left_w + right_w + 32.0))
        center_h = max(180.0, h - 2 * pad_y)

        if not self.photo_pixmap.isNull():
            pw = float(self.photo_pixmap.width())
            ph = float(self.photo_pixmap.height())
            aspect = pw / ph
        else:
            aspect = 546.0 / 838.0

        if center_w / center_h > aspect:
            img_h = center_h
            img_w = img_h * aspect
        else:
            img_w = center_w
            img_h = img_w / aspect

        img_x = center_x + (center_w - img_w) / 2.0
        img_y = pad_y + (center_h - img_h) / 2.0
        photo_rect = QRectF(img_x, img_y, img_w, img_h)

        # Callout card rects on left rail (6 items) & right rail (2 items)
        card_rects: dict[int, QRectF] = {}
        card_h = min(56.0, max(44.0, (h - 2 * pad_y - 5 * 10.0) / 6.0))
        total_left_h = 6 * card_h + 5 * 10.0
        left_top = (h - total_left_h) / 2.0
        for idx, btn_id in enumerate(self.LEFT_RAIL_ORDER):
            cy = left_top + idx * (card_h + 10.0)
            card_rects[btn_id] = QRectF(pad_x, cy, left_w, card_h)

        right_x = w - pad_x - right_w
        right_top = img_y + img_h * 0.08
        for idx, btn_id in enumerate(self.RIGHT_RAIL_ORDER):
            cy = right_top + idx * (card_h + 14.0)
            card_rects[btn_id] = QRectF(right_x, cy, right_w, card_h)

        pin_pts: dict[int, QPointF] = {}
        for btn_id, (nx, ny) in self.PHOTO_PINS.items():
            pin_pts[btn_id] = QPointF(photo_rect.x() + nx * photo_rect.width(), photo_rect.y() + ny * photo_rect.height())

        return photo_rect, card_rects, pin_pts

    def _hit_test(self, pos: QPointF) -> int | None:
        _photo_rect, card_rects, pin_pts = self._compute_layout()
        for btn_id, rect in card_rects.items():
            if rect.contains(pos):
                return btn_id
        best_id: int | None = None
        best_dist2 = 18.0 * 18.0
        for btn_id, pt in pin_pts.items():
            dx = pos.x() - pt.x()
            dy = pos.y() - pt.y()
            d2 = dx * dx + dy * dy
            if d2 <= best_dist2:
                best_dist2 = d2
                best_id = btn_id
        return best_id

    def mouseMoveEvent(self, event: Any) -> None:
        hit = self._hit_test(QPointF(event.pos()))
        if hit != self.hover_btn:
            self.hover_btn = hit
            self.setCursor(Qt.PointingHandCursor if hit else Qt.ArrowCursor)
            if hit:
                info = BUTTONS[hit]
                act = self.profile.get("buttons", {}).get(str(hit), {"type": "default"})
                self.setToolTip(f"{info['name']} (Btn {hit}): {format_action_summary(act, hit)}")
            else:
                self.setToolTip("")
            self.update()

    def mousePressEvent(self, event: Any) -> None:
        if event.button() == Qt.LeftButton:
            hit = self._hit_test(QPointF(event.pos()))
            if hit is not None:
                self.selected_btn = hit
                self.buttonSelected.emit(hit)
                self.update()

    def paintEvent(self, _event: Any) -> None:
        p = QPainter(self)
        p.setRenderHint(QPainter.Antialiasing, True)
        p.setRenderHint(QPainter.SmoothPixmapTransform, True)

        p.fillRect(self.rect(), QColor("#151922"))
        photo_rect, card_rects, pin_pts = self._compute_layout()

        # Subtle radial backdrop glow behind the real mouse photo
        glow = QRadialGradient(photo_rect.center(), max(photo_rect.width(), photo_rect.height()) * 0.62)
        glow.setColorAt(0.0, QColor(95, 28, 40, 75))
        glow.setColorAt(0.55, QColor(34, 42, 58, 85))
        glow.setColorAt(1.0, QColor(21, 25, 34, 0))
        p.setBrush(QBrush(glow))
        p.setPen(Qt.NoPen)
        p.drawEllipse(photo_rect.center(), photo_rect.width() * 0.85, photo_rect.height() * 0.56)

        # Draw crisp high-DPI scaled mouse cutout
        if not self.photo_pixmap.isNull():
            tw = max(1, int(round(photo_rect.width())))
            th = max(1, int(round(photo_rect.height())))
            if self._scaled_cache_key != (tw, th) or self._scaled_photo is None:
                self._scaled_cache_key = (tw, th)
                self._scaled_photo = self.photo_pixmap.scaled(tw, th, Qt.KeepAspectRatio, Qt.SmoothTransformation)
            p.drawPixmap(int(round(photo_rect.x())), int(round(photo_rect.y())), self._scaled_photo)

        buttons_cfg = self.profile.get("buttons", {})

        # Draw leader lines first (behind pins & cards)
        for btn_id in BUTTON_ORDER:
            rect = card_rects[btn_id]
            pin = pin_pts[btn_id]
            is_selected = btn_id == self.selected_btn
            is_hover = btn_id == self.hover_btn
            is_flashed = btn_id == self.flashed_btn
            atype = buttons_cfg.get(str(btn_id), {}).get("type", "default")
            is_custom = atype != "default"

            if is_flashed:
                line_color = QColor("#4cf2ff")
                lw = 2.4
            elif is_selected:
                line_color = QColor("#ff546a")
                lw = 2.2
            elif is_hover:
                line_color = QColor("#8ea2c4")
                lw = 1.8
            elif is_custom:
                line_color = QColor("#c84457")
                lw = 1.4
            else:
                line_color = QColor("#49556e")
                lw = 1.2

            is_left_rail = btn_id in self.LEFT_RAIL_ORDER
            start = QPointF(rect.right(), rect.center().y()) if is_left_rail else QPointF(rect.left(), rect.center().y())
            elbow_x = start.x() + (12.0 if is_left_rail else -12.0)
            path = QPainterPath()
            path.moveTo(start)
            path.lineTo(elbow_x, start.y())
            path.lineTo(pin)
            p.setPen(QPen(line_color, lw))
            p.setBrush(Qt.NoBrush)
            p.drawPath(path)

        # Draw glowing pins on real mouse buttons & clickable callout cards
        for btn_id in BUTTON_ORDER:
            rect = card_rects[btn_id]
            pin = pin_pts[btn_id]
            info = BUTTONS[btn_id]
            act = buttons_cfg.get(str(btn_id), {"type": "default"})
            atype = act.get("type", "default")
            is_selected = btn_id == self.selected_btn
            is_hover = btn_id == self.hover_btn
            is_flashed = btn_id == self.flashed_btn
            is_custom = atype != "default"

            if is_flashed:
                fill = QColor("#17565e")
                border = QColor("#4cf2ff")
                pin_fill = QColor("#4cf2ff")
                bw = 2.5
            elif is_selected:
                fill = QColor("#471923")
                border = QColor("#ff4d64")
                pin_fill = QColor("#ff4d64")
                bw = 2.2
            elif is_hover:
                fill = QColor("#2a3244")
                border = QColor("#7c8fb2")
                pin_fill = QColor("#b8c8e6")
                bw = 1.7
            elif is_custom:
                fill = QColor("#232c3d")
                border = QColor("#d9485b")
                pin_fill = QColor("#e35d70")
                bw = 1.5
            else:
                fill = QColor("#1d2330")
                border = QColor("#3d475e")
                pin_fill = QColor("#92a1bd")
                bw = 1.2

            # Outer pin halo when selected or flashed
            if is_selected or is_flashed:
                p.setBrush(QBrush(QColor(76, 242, 255, 65) if is_flashed else QColor(255, 77, 100, 65)))
                p.setPen(Qt.NoPen)
                p.drawEllipse(pin, 10.5, 10.5)

            p.setBrush(QBrush(pin_fill))
            p.setPen(QPen(QColor("#11151d"), 2.0))
            p.drawEllipse(pin, 5.5 if (is_selected or is_flashed) else 4.6, 5.5 if (is_selected or is_flashed) else 4.6)

            # Callout card
            p.setBrush(QBrush(fill))
            p.setPen(QPen(border, bw))
            p.drawRoundedRect(rect, 8, 8)

            summary = info["name"] if atype == "default" else format_action_summary(act, btn_id)
            title_rect = QRectF(rect.x() + 8, rect.y() + 4, rect.width() - 16, rect.height() * 0.44)
            sub_rect = QRectF(rect.x() + 8, rect.y() + rect.height() * 0.46, rect.width() - 16, rect.height() * 0.48)

            p.setPen(QColor("#ffffff") if (is_selected or is_flashed) else QColor("#e4eaf5"))
            p.setFont(QFont("Ubuntu", 9, QFont.Bold))
            p.drawText(title_rect, Qt.AlignLeft | Qt.AlignVCenter, f"{info['code']}  ·  Btn {btn_id}")

            p.setPen(QColor("#8ff4ff") if is_flashed else (QColor("#ffb6c0") if is_custom else QColor("#9aa6bc")))
            p.setFont(QFont("Ubuntu", 8, QFont.Medium))
            fm = p.fontMetrics()
            elided = fm.elidedText(summary, Qt.ElideRight, int(sub_rect.width()))
            p.drawText(sub_rect, Qt.AlignLeft | Qt.AlignVCenter, elided)

        # Mini hardware protection badge under right rail
        if card_rects:
            r_ref = card_rects[12]
            badge_y = r_ref.bottom() + 22.0
            badge_rect = QRectF(r_ref.x(), badge_y, r_ref.width(), 54.0)
            scroll_on = self.fixes.get("scroll_antijitter_enabled", True) or self.fixes.get("scroll_mute_wheel", False)
            left_on = self.fixes.get("left_debounce_enabled", True)
            p.setBrush(QBrush(QColor("#131822")))
            p.setPen(QPen(QColor("#2c374c"), 1.1))
            p.drawRoundedRect(badge_rect, 8, 8)
            p.setPen(QColor("#92a1bd"))
            p.setFont(QFont("Ubuntu", 7, QFont.Bold))
            p.drawText(QRectF(badge_rect.x() + 8, badge_rect.y() + 4, badge_rect.width() - 16, 16), Qt.AlignLeft | Qt.AlignVCenter, "HARDWARE FIXES")
            p.setPen(QColor("#6ce89f") if scroll_on else QColor("#8c97ad"))
            p.setFont(QFont("Ubuntu", 8, QFont.Medium))
            s_txt = "Wheel: Muted" if self.fixes.get("scroll_mute_wheel") else ("Wheel Filter: ON" if scroll_on else "Wheel Filter: OFF")
            p.drawText(QRectF(badge_rect.x() + 8, badge_rect.y() + 20, badge_rect.width() - 16, 15), Qt.AlignLeft | Qt.AlignVCenter, s_txt)
            p.setPen(QColor("#6ce89f") if left_on else QColor("#8c97ad"))
            p.drawText(QRectF(badge_rect.x() + 8, badge_rect.y() + 35, badge_rect.width() - 16, 15), Qt.AlignLeft | Qt.AlignVCenter, "Left Debounce: ON" if left_on else "Left Debounce: OFF")

        p.end()


class WindowPickerDialog(QDialog):
    """Lets the user pick a running application WM_CLASS for auto-profile switching."""

    def __init__(self, windows: list[tuple[str, str]], parent: QWidget | None = None) -> None:
        super().__init__(parent)
        self.setWindowTitle("Select Running Application")
        self.resize(460, 340)
        self.selected_class = ""

        layout = QVBoxLayout(self)
        layout.addWidget(QLabel("Double-click an open application to auto-switch to this profile:"))

        self.list_widget = QListWidget()
        for wm_cls, title in windows:
            label = f"{wm_cls}  —  {title[:48]}" if title else wm_cls
            item = QListWidgetItem(label)
            item.setData(Qt.UserRole, wm_cls)
            self.list_widget.addItem(item)
        self.list_widget.itemDoubleClicked.connect(self._accept_item)
        layout.addWidget(self.list_widget)

        btns = QDialogButtonBox(QDialogButtonBox.Ok | QDialogButtonBox.Cancel)
        btns.accepted.connect(self._on_ok)
        btns.rejected.connect(self.reject)
        layout.addWidget(btns)

    def _accept_item(self, item: QListWidgetItem) -> None:
        self.selected_class = item.data(Qt.UserRole)
        self.accept()

    def _on_ok(self) -> None:
        item = self.list_widget.currentItem()
        if item:
            self.selected_class = item.data(Qt.UserRole)
            self.accept()
        else:
            self.reject()


class ElecomHugeWindow(QMainWindow):
    def __init__(self, start_minimized: bool = False) -> None:
        super().__init__()
        self.setWindowTitle(APP_NAME)
        self.resize(1100, 755)
        self.setMinimumSize(940, 630)

        self.icon_active = make_app_icon("active")
        self.icon_precision = make_app_icon("precision")
        self.icon_paused = make_app_icon("paused")
        self.setWindowIcon(self.icon_active)

        initial_devs = find_elecom_devices()
        live_ptr = read_live_pointer_settings(initial_devs[0].device_id) if initial_devs else None
        self.cfg = load_config(live_pointer=live_ptr)
        sync_autostart_file(self.cfg.get("autostart", True), self.cfg.get("start_minimized", False))
        ensure_daemon_started()

        self.devices: list[ElecomDevice] = initial_devs
        self.selected_btn = 10
        self._loading_ui = False

        self._apply_timer = QTimer(self)
        self._apply_timer.setSingleShot(True)
        self._apply_timer.timeout.connect(self._flush_save_and_reload)

        self._status_timer = QTimer(self)
        self._status_timer.timeout.connect(self._refresh_status)
        self._status_timer.start(1500)

        self.listener = LiveButtonListener(self)
        self.listener.set_target_ids([d.device_id for d in self.devices])
        self.listener.buttonDetected.connect(self._on_live_button_detected)

        self._build_ui()
        self._setup_tray()
        self._load_state_into_ui()

        self.listener.start()

        if start_minimized and QSystemTrayIcon.isSystemTrayAvailable():
            self.hide()
        else:
            self.show()

    def _current_profile_name(self) -> str:
        name = self.cfg["active_profile"]
        if name not in self.cfg["profiles"]:
            name = "Default"
            self.cfg["active_profile"] = name
        return name

    def _current_profile(self) -> dict[str, Any]:
        return self.cfg["profiles"][self._current_profile_name()]

    def _build_ui(self) -> None:
        central = QWidget()
        self.setCentralWidget(central)
        root_layout = QVBoxLayout(central)
        root_layout.setContentsMargins(0, 0, 0, 0)
        root_layout.setSpacing(0)

        # Header bar
        header = QFrame()
        header.setObjectName("HeaderBar")
        hbox = QHBoxLayout(header)
        hbox.setContentsMargins(18, 12, 18, 12)
        hbox.setSpacing(12)

        title_col = QVBoxLayout()
        title_col.setSpacing(2)
        title_lbl = QLabel(APP_NAME)
        title_lbl.setStyleSheet("font-size: 13pt; font-weight: 700; color: #ffffff;")
        sub_lbl = QLabel("Linux Native Configurator & Hardware Fix Suite for ELECOM HUGE")
        sub_lbl.setObjectName("Muted")
        title_col.addWidget(title_lbl)
        title_col.addWidget(sub_lbl)
        hbox.addLayout(title_col)

        hbox.addStretch()

        self.device_pill = QLabel("Checking device...")
        self.device_pill.setObjectName("PillDisconnected")
        hbox.addWidget(self.device_pill)

        hbox.addWidget(QLabel("Profile:"))
        self.header_profile_combo = QComboBox()
        self.header_profile_combo.setMinimumWidth(160)
        self.header_profile_combo.currentTextChanged.connect(self._on_header_profile_changed)
        hbox.addWidget(self.header_profile_combo)

        self.master_enable_chk = QCheckBox("Active")
        self.master_enable_chk.setStyleSheet("font-weight: 700;")
        self.master_enable_chk.toggled.connect(self._on_master_enable_toggled)
        hbox.addWidget(self.master_enable_chk)

        root_layout.addWidget(header)

        body = QWidget()
        body_layout = QVBoxLayout(body)
        body_layout.setContentsMargins(16, 14, 16, 14)

        self.tabs = QTabWidget()
        tab_font = self.tabs.tabBar().font()
        tab_font.setWeight(QFont.DemiBold)
        self.tabs.tabBar().setFont(tab_font)
        self.tabs.tabBar().setElideMode(Qt.ElideNone)
        self.tabs.tabBar().setExpanding(False)
        self.tabs.addTab(self._build_buttons_tab(), "Buttons")
        self.tabs.addTab(self._build_fixes_tab(), "Scroll && Click Fixes")
        self.tabs.addTab(self._build_pointer_tab(), "Ball && Pointer")
        self.tabs.addTab(self._build_profiles_tab(), "Profiles && Apps")
        self.tabs.addTab(self._build_settings_tab(), "Settings && Info")
        body_layout.addWidget(self.tabs)
        root_layout.addWidget(body)

    def _build_buttons_tab(self) -> QWidget:
        tab = QWidget()
        layout = QHBoxLayout(tab)
        layout.setSpacing(16)

        # Left: Real Photo Trackball Layout + Live Detector
        left_card = QFrame()
        left_card.setObjectName("Card")
        left_layout = QVBoxLayout(left_card)
        left_layout.setContentsMargins(14, 12, 14, 12)
        left_layout.setSpacing(8)

        diag_hdr = QHBoxLayout()
        lbl = QLabel("ELECOM HUGE Layout (Click any pin or card)")
        lbl.setStyleSheet("font-weight: 700;")
        diag_hdr.addWidget(lbl)
        diag_hdr.addStretch()
        self.auto_select_chk = QCheckBox("Auto-select pressed")
        self.auto_select_chk.setChecked(True)
        diag_hdr.addWidget(self.auto_select_chk)
        left_layout.addLayout(diag_hdr)

        self.diagram = ElecomHugeDiagramWidget()
        self.diagram.buttonSelected.connect(self._select_button)
        left_layout.addWidget(self.diagram, 1)

        self.live_detector_lbl = QLabel("Live Tester: Press any button on your ELECOM HUGE to test & identify it.")
        self.live_detector_lbl.setStyleSheet(
            "background-color: #121720; border: 1px solid #283447; border-radius: 6px; padding: 7px 10px; color: #9ec5ff;"
        )
        left_layout.addWidget(self.live_detector_lbl)

        # Right: Button Selector List + Action Editor
        right_col = QVBoxLayout()
        right_col.setSpacing(12)

        list_group = QGroupBox("All Programmable Buttons")
        list_layout = QVBoxLayout(list_group)
        self.button_list = QListWidget()
        self.button_list.setMinimumHeight(238)
        self.button_list.setMaximumHeight(275)
        self.button_list.currentRowChanged.connect(self._on_button_list_row_changed)
        list_layout.addWidget(self.button_list)
        right_col.addWidget(list_group)

        editor_group = QGroupBox("Button Action Assignment")
        ed_layout = QVBoxLayout(editor_group)
        ed_layout.setSpacing(10)

        self.selected_btn_title = QLabel("Fn1 (Physical Button 10)")
        self.selected_btn_title.setStyleSheet("font-size: 11.5pt; font-weight: 700; color: #ffffff;")
        self.selected_btn_desc = QLabel("Ball Rim Outer-Left • Outer-left angled button along the trackball rim")
        self.selected_btn_desc.setObjectName("Muted")
        ed_layout.addWidget(self.selected_btn_title)
        ed_layout.addWidget(self.selected_btn_desc)

        self.left_click_warning = QFrame()
        self.left_click_warning.setObjectName("WarningBanner")
        warn_lay = QHBoxLayout(self.left_click_warning)
        warn_lay.setContentsMargins(8, 6, 8, 6)
        warn_lbl = QLabel("Heads up: No button is currently mapped to Left Click!")
        warn_lbl.setStyleSheet("color: #ffd0a6; font-weight: 600;")
        fix_btn = QPushButton("Restore Left Click")
        fix_btn.clicked.connect(self._restore_left_click)
        warn_lay.addWidget(warn_lbl, 1)
        warn_lay.addWidget(fix_btn)
        self.left_click_warning.hide()
        ed_layout.addWidget(self.left_click_warning)

        type_row = QHBoxLayout()
        type_row.addWidget(QLabel("Action Type:"))
        self.action_type_combo = QComboBox()
        for key, label in ACTION_TYPES:
            self.action_type_combo.addItem(label, key)
        self.action_type_combo.currentIndexChanged.connect(self._on_action_type_changed)
        type_row.addWidget(self.action_type_combo, 1)
        ed_layout.addLayout(type_row)

        self.action_stack = QStackedWidget()

        info_page = QWidget()
        info_lay = QVBoxLayout(info_page)
        info_lay.setContentsMargins(0, 4, 0, 4)
        self.action_info_lbl = QLabel("")
        self.action_info_lbl.setWordWrap(True)
        self.action_info_lbl.setStyleSheet("color: #b4bfd4; padding: 6px 2px;")
        info_lay.addWidget(self.action_info_lbl)
        info_lay.addStretch()
        self.action_stack.addWidget(info_page)

        mouse_page = QWidget()
        mouse_lay = QVBoxLayout(mouse_page)
        mouse_lay.setContentsMargins(0, 4, 0, 4)
        mouse_lay.addWidget(QLabel("Target Mouse Button:"))
        self.mouse_target_combo = QComboBox()
        for b_num, b_label in MOUSE_TARGET_BUTTONS:
            self.mouse_target_combo.addItem(b_label, b_num)
        self.mouse_target_combo.currentIndexChanged.connect(self._on_action_param_changed)
        mouse_lay.addWidget(self.mouse_target_combo)
        mouse_lay.addStretch()
        self.action_stack.addWidget(mouse_page)

        sc_page = QWidget()
        sc_lay = QVBoxLayout(sc_page)
        sc_lay.setContentsMargins(0, 4, 0, 4)
        sc_lay.setSpacing(8)
        self.shortcut_recorder = ShortcutCaptureButton()
        self.shortcut_recorder.shortcutRecorded.connect(self._on_shortcut_recorded)
        sc_lay.addWidget(self.shortcut_recorder)

        preset_row = QHBoxLayout()
        preset_row.addWidget(QLabel("Preset:"))
        self.shortcut_preset_combo = QComboBox()
        self.shortcut_preset_combo.addItem("Choose a common shortcut...", "")
        for label, combo in SHORTCUT_PRESETS:
            self.shortcut_preset_combo.addItem(label, combo)
        self.shortcut_preset_combo.currentIndexChanged.connect(self._on_shortcut_preset_picked)
        preset_row.addWidget(self.shortcut_preset_combo, 1)
        sc_lay.addLayout(preset_row)

        custom_row = QHBoxLayout()
        custom_row.addWidget(QLabel("Key Combo:"))
        self.shortcut_edit = QLineEdit()
        self.shortcut_edit.setPlaceholderText("e.g. Ctrl+C, Ctrl+Shift+T, Alt+Tab, Escape")
        self.shortcut_edit.textEdited.connect(self._on_action_param_changed)
        custom_row.addWidget(self.shortcut_edit, 1)
        sc_lay.addLayout(custom_row)
        self.action_stack.addWidget(sc_page)

        hold_page = QWidget()
        hold_lay = QVBoxLayout(hold_page)
        hold_lay.setContentsMargins(0, 4, 0, 4)
        hold_lay.setSpacing(8)
        hold_lay.addWidget(QLabel("Key held down while holding this trackball button (great for Blender/CAD):"))
        self.hold_preset_combo = QComboBox()
        self.hold_preset_combo.addItem("Choose a modifier or key...", "")
        for label, sym in HOLD_KEY_PRESETS:
            self.hold_preset_combo.addItem(label, sym)
        self.hold_preset_combo.currentIndexChanged.connect(self._on_hold_preset_picked)
        hold_lay.addWidget(self.hold_preset_combo)
        self.hold_key_edit = QLineEdit()
        self.hold_key_edit.setPlaceholderText("e.g. Shift_L, Control_L, Alt_L, space")
        self.hold_key_edit.textEdited.connect(self._on_action_param_changed)
        hold_lay.addWidget(self.hold_key_edit)
        hold_lay.addStretch()
        self.action_stack.addWidget(hold_page)

        media_page = QWidget()
        media_lay = QVBoxLayout(media_page)
        media_lay.setContentsMargins(0, 4, 0, 4)
        media_lay.addWidget(QLabel("Media or System Action:"))
        self.media_combo = QComboBox()
        for mid, (mlabel, _) in MEDIA_ACTIONS.items():
            self.media_combo.addItem(mlabel, mid)
        self.media_combo.currentIndexChanged.connect(self._on_action_param_changed)
        media_lay.addWidget(self.media_combo)
        media_lay.addStretch()
        self.action_stack.addWidget(media_page)

        cmd_page = QWidget()
        cmd_lay = QVBoxLayout(cmd_page)
        cmd_lay.setContentsMargins(0, 4, 0, 4)
        cmd_lay.addWidget(QLabel("Shell Command / Application to Launch:"))
        self.command_edit = QLineEdit()
        self.command_edit.setPlaceholderText("e.g. gnome-terminal  or  xfce4-screenshooter")
        self.command_edit.textEdited.connect(self._on_action_param_changed)
        cmd_lay.addWidget(self.command_edit)
        cmd_lay.addStretch()
        self.action_stack.addWidget(cmd_page)

        ed_layout.addWidget(self.action_stack, 1)

        btn_footer = QHBoxLayout()
        reset_btn = QPushButton("Reset This Button")
        reset_btn.clicked.connect(self._reset_selected_button)
        reset_all_btn = QPushButton("Reset All Buttons")
        reset_all_btn.clicked.connect(self._reset_all_buttons)
        apply_btn = QPushButton("Apply Now")
        apply_btn.setObjectName("PrimaryBtn")
        apply_btn.clicked.connect(self._flush_save_and_reload)
        btn_footer.addWidget(reset_btn)
        btn_footer.addWidget(reset_all_btn)
        btn_footer.addStretch()
        btn_footer.addWidget(apply_btn)
        ed_layout.addLayout(btn_footer)

        right_col.addWidget(editor_group, 1)

        splitter = QSplitter(Qt.Horizontal)
        splitter.addWidget(left_card)
        right_holder = QWidget()
        right_holder.setLayout(right_col)
        splitter.addWidget(right_holder)
        splitter.setSizes([520, 520])
        layout.addWidget(splitter)
        return tab

    def _build_fixes_tab(self) -> QWidget:
        scroll = QScrollArea()
        scroll.setWidgetResizable(True)
        scroll.setFrameShape(QFrame.NoFrame)

        container = QWidget()
        layout = QVBoxLayout(container)
        layout.setSpacing(8)
        layout.setContentsMargins(2, 2, 6, 2)

        # Card 1: Sticky / Jittery Scroll Wheel Fix
        scroll_grp = QGroupBox("Sticky && Jittery Scroll Wheel Fix (Optical / Mechanical Encoder Filter)")
        sg = QGridLayout(scroll_grp)
        sg.setVerticalSpacing(5)

        self.fix_scroll_chk = QCheckBox("Enable Scroll Wheel Anti-Jitter Filter")
        self.fix_scroll_chk.toggled.connect(self._on_fixes_changed)
        sg.addWidget(self.fix_scroll_chk, 0, 0, 1, 3)

        sg.addWidget(QLabel("Direction Reversal Lock:"), 1, 0)
        self.fix_rev_slider = QSlider(Qt.Horizontal)
        self.fix_rev_slider.setRange(0, 400)
        self.fix_rev_slider.setSingleStep(5)
        self.fix_rev_slider.valueChanged.connect(self._on_fixes_changed)
        sg.addWidget(self.fix_rev_slider, 1, 1)
        self.fix_rev_lbl = QLabel("180 ms")
        self.fix_rev_lbl.setMinimumWidth(64)
        sg.addWidget(self.fix_rev_lbl, 1, 2)

        rev_hint = QLabel("Ignores single opposite-direction encoder glitches while scrolling (2 rapid opposite ticks still reverse smoothly).")
        rev_hint.setObjectName("Muted")
        rev_hint.setWordWrap(True)
        sg.addWidget(rev_hint, 2, 1, 1, 2)

        sg.addWidget(QLabel("Bounce Debounce:"), 3, 0)
        self.fix_sdeb_slider = QSlider(Qt.Horizontal)
        self.fix_sdeb_slider.setRange(0, 120)
        self.fix_sdeb_slider.setSingleStep(5)
        self.fix_sdeb_slider.valueChanged.connect(self._on_fixes_changed)
        sg.addWidget(self.fix_sdeb_slider, 3, 1)
        self.fix_sdeb_lbl = QLabel("25 ms")
        self.fix_sdeb_lbl.setMinimumWidth(64)
        sg.addWidget(self.fix_sdeb_lbl, 3, 2)

        self.fix_confirm_chk = QCheckBox("Strict Start Mode (require 2 same-direction ticks to start scrolling — stops idle twitch jumps)")
        self.fix_confirm_chk.toggled.connect(self._on_fixes_changed)
        sg.addWidget(self.fix_confirm_chk, 4, 0, 1, 3)

        mute_row = QHBoxLayout()
        self.fix_mute_wheel_chk = QCheckBox("Mute Broken Physical Wheel Completely (use Ball-to-Scroll instead)")
        self.fix_mute_wheel_chk.toggled.connect(self._on_fixes_changed)
        mute_row.addWidget(self.fix_mute_wheel_chk, 1)
        fn3_ball_btn = QPushButton("Assign Fn3 to Smooth Ball-to-Scroll")
        fn3_ball_btn.setObjectName("RescueBtn")
        fn3_ball_btn.clicked.connect(self._rescue_fn3_ball_scroll)
        mute_row.addWidget(fn3_ball_btn)
        sg.addLayout(mute_row, 5, 0, 1, 3)

        layout.addWidget(scroll_grp)

        # Card 2: Hit-or-Miss Left Click Fix
        click_grp = QGroupBox("Hit-or-Miss Left Click Fix (Switch Debounce, Drag Stabilizer && Backup Click)")
        cg = QGridLayout(click_grp)
        cg.setVerticalSpacing(5)

        self.fix_left_chk = QCheckBox("Enable Left-Click Switch Debouncer && Drag Stabilizer")
        self.fix_left_chk.toggled.connect(self._on_fixes_changed)
        cg.addWidget(self.fix_left_chk, 0, 0, 1, 3)

        cg.addWidget(QLabel("Drag / Hold Dropout Bridge:"), 1, 0)
        self.fix_lrel_slider = QSlider(Qt.Horizontal)
        self.fix_lrel_slider.setRange(0, 150)
        self.fix_lrel_slider.setSingleStep(5)
        self.fix_lrel_slider.valueChanged.connect(self._on_fixes_changed)
        cg.addWidget(self.fix_lrel_slider, 1, 1)
        self.fix_lrel_lbl = QLabel("55 ms")
        self.fix_lrel_lbl.setMinimumWidth(64)
        cg.addWidget(self.fix_lrel_lbl, 1, 2)

        rel_hint = QLabel("Keeps drag-and-drop and text selection alive across brief worn-switch contact dropouts.")
        rel_hint.setObjectName("Muted")
        cg.addWidget(rel_hint, 2, 1, 1, 2)

        cg.addWidget(QLabel("Double-Click Chatter Guard:"), 3, 0)
        self.fix_lchat_slider = QSlider(Qt.Horizontal)
        self.fix_lchat_slider.setRange(0, 150)
        self.fix_lchat_slider.setSingleStep(5)
        self.fix_lchat_slider.valueChanged.connect(self._on_fixes_changed)
        cg.addWidget(self.fix_lchat_slider, 3, 1)
        self.fix_lchat_lbl = QLabel("50 ms")
        self.fix_lchat_lbl.setMinimumWidth(64)
        cg.addWidget(self.fix_lchat_lbl, 3, 2)

        extra_chk_row = QHBoxLayout()
        extra_chk_row.setSpacing(18)
        self.fix_right_chk = QCheckBox("Also debounce Right Click")
        self.fix_right_chk.toggled.connect(self._on_fixes_changed)
        self.fix_mid_chk = QCheckBox("Also debounce Middle Click")
        self.fix_mid_chk.toggled.connect(self._on_fixes_changed)
        extra_chk_row.addWidget(self.fix_right_chk)
        extra_chk_row.addWidget(self.fix_mid_chk)
        extra_chk_row.addStretch()
        cg.addLayout(extra_chk_row, 4, 0, 1, 3)

        rescue_row = QHBoxLayout()
        fn1_left_btn = QPushButton("Use Fn1 as Backup Left Click")
        fn1_left_btn.setObjectName("RescueBtn")
        fn1_left_btn.clicked.connect(self._rescue_fn1_left_click)
        fn2_drag_btn = QPushButton("Use Fn2 as Drag Lock (Click-to-Hold Left)")
        fn2_drag_btn.setObjectName("RescueBtn")
        fn2_drag_btn.clicked.connect(self._rescue_fn2_drag_lock)
        rescue_row.addWidget(fn1_left_btn)
        rescue_row.addWidget(fn2_drag_btn)
        cg.addLayout(rescue_row, 5, 0, 1, 3)

        layout.addWidget(click_grp)

        # Card 3: Live Filter Telemetry
        tel_grp = QGroupBox("Live Filter Telemetry && Recovery")
        tl = QVBoxLayout(tel_grp)
        tl.setSpacing(6)

        self.proxy_status_lbl = QLabel("Filtered Proxy: Checking...")
        self.proxy_status_lbl.setStyleSheet("font-weight: 700; color: #bfe4ff;")
        tl.addWidget(self.proxy_status_lbl)

        tiles = QHBoxLayout()
        self.stat_scroll_lbl = self._make_stat_tile("Scroll Glitches Blocked", "0", tiles)
        self.stat_bounce_lbl = self._make_stat_tile("Left Bounces Blocked", "0", tiles)
        self.stat_dropout_lbl = self._make_stat_tile("Drag Dropouts Bridged", "0", tiles)
        tl.addLayout(tiles)

        tel_btns = QHBoxLayout()
        reset_stats_btn = QPushButton("Reset Counters")
        reset_stats_btn.clicked.connect(self._reset_filter_stats)
        reset_fixes_btn = QPushButton("Reset Fixes to Recommended")
        reset_fixes_btn.clicked.connect(self._reset_fixes_defaults)
        recover_btn = QPushButton("Emergency Reattach / Reset Device")
        recover_btn.clicked.connect(self._emergency_recover)
        tel_btns.addWidget(reset_stats_btn)
        tel_btns.addWidget(reset_fixes_btn)
        tel_btns.addStretch()
        tel_btns.addWidget(recover_btn)
        tl.addLayout(tel_btns)

        layout.addWidget(tel_grp)
        layout.addStretch()

        scroll.setWidget(container)
        return scroll

    def _make_stat_tile(self, title: str, initial: str, parent_layout: QHBoxLayout) -> QLabel:
        tile = QFrame()
        tile.setObjectName("StatTile")
        lay = QVBoxLayout(tile)
        lay.setContentsMargins(10, 5, 10, 5)
        lay.setSpacing(1)
        val_lbl = QLabel(initial)
        val_lbl.setStyleSheet("font-size: 13pt; font-weight: 700; color: #6ce89f;")
        tit_lbl = QLabel(title)
        tit_lbl.setObjectName("Muted")
        lay.addWidget(val_lbl)
        lay.addWidget(tit_lbl)
        parent_layout.addWidget(tile)
        return val_lbl

    def _build_pointer_tab(self) -> QWidget:
        scroll = QScrollArea()
        scroll.setWidgetResizable(True)
        scroll.setFrameShape(QFrame.NoFrame)

        container = QWidget()
        layout = QVBoxLayout(container)
        layout.setSpacing(14)

        cursor_grp = QGroupBox("Trackball Cursor Speed && Precision")
        cg = QGridLayout(cursor_grp)
        cg.setVerticalSpacing(9)

        cg.addWidget(QLabel("Pointer Speed:"), 0, 0)
        self.accel_slider = QSlider(Qt.Horizontal)
        self.accel_slider.setRange(-100, 100)
        self.accel_slider.valueChanged.connect(self._on_pointer_changed)
        cg.addWidget(self.accel_slider, 0, 1)
        self.accel_val_lbl = QLabel("0.00")
        self.accel_val_lbl.setMinimumWidth(52)
        cg.addWidget(self.accel_val_lbl, 0, 2)
        reset_spd_btn = QPushButton("Reset 0.0")
        reset_spd_btn.clicked.connect(lambda: self.accel_slider.setValue(0))
        cg.addWidget(reset_spd_btn, 0, 3)

        cg.addWidget(QLabel("Acceleration Profile:"), 1, 0)
        self.accel_profile_combo = QComboBox()
        self.accel_profile_combo.addItem("Adaptive (Pointer speeds up on fast flicks)", "adaptive")
        self.accel_profile_combo.addItem("Flat (1:1 linear movement, no acceleration)", "flat")
        self.accel_profile_combo.currentIndexChanged.connect(self._on_pointer_changed)
        cg.addWidget(self.accel_profile_combo, 1, 1, 1, 3)

        cg.addWidget(QLabel("Precision Slow Speed:"), 2, 0)
        self.prec_slider = QSlider(Qt.Horizontal)
        self.prec_slider.setRange(-98, 0)
        self.prec_slider.valueChanged.connect(self._on_pointer_changed)
        cg.addWidget(self.prec_slider, 2, 1)
        self.prec_val_lbl = QLabel("-0.85")
        self.prec_val_lbl.setMinimumWidth(52)
        cg.addWidget(self.prec_val_lbl, 2, 2)
        prec_hint = QLabel("Used when Precision Mode button is held/toggled")
        prec_hint.setObjectName("Muted")
        cg.addWidget(prec_hint, 2, 3)

        cg.addWidget(QLabel("Ball Rotation Angle:"), 3, 0)
        self.rot_slider = QSlider(Qt.Horizontal)
        self.rot_slider.setRange(-180, 180)
        self.rot_slider.valueChanged.connect(self._on_pointer_changed)
        cg.addWidget(self.rot_slider, 3, 1)
        self.rot_val_lbl = QLabel("0°")
        self.rot_val_lbl.setMinimumWidth(52)
        cg.addWidget(self.rot_val_lbl, 3, 2)
        reset_rot_btn = QPushButton("Reset 0°")
        reset_rot_btn.clicked.connect(lambda: self.rot_slider.setValue(0))
        cg.addWidget(reset_rot_btn, 3, 3)

        layout.addWidget(cursor_grp)

        ball_grp = QGroupBox("Ball-to-Scroll (Turn the 52mm Trackball into a 2D Scroll Wheel)")
        bg = QGridLayout(ball_grp)
        bg.setVerticalSpacing(8)

        self.ball_scroll_chk = QCheckBox("Enable Ball-to-Scroll")
        self.ball_scroll_chk.toggled.connect(self._on_ball_scroll_toggled)
        bg.addWidget(self.ball_scroll_chk, 0, 0, 1, 2)

        bg.addWidget(QLabel("Activation Button:"), 1, 0)
        self.ball_scroll_btn_combo = QComboBox()
        for b_id in [12, 2, 10, 11, 8, 9, 3, 1]:
            self.ball_scroll_btn_combo.addItem(f"{BUTTONS[b_id]['name']} (Button {b_id})", b_id)
        self.ball_scroll_btn_combo.currentIndexChanged.connect(self._on_ball_scroll_btn_changed)
        bg.addWidget(self.ball_scroll_btn_combo, 1, 1)

        self.ball_scroll_lock_chk = QCheckBox("Toggle Lock Mode (Click once to start scrolling, click again to stop)")
        self.ball_scroll_lock_chk.toggled.connect(self._on_pointer_changed)
        bg.addWidget(self.ball_scroll_lock_chk, 2, 0, 1, 2)

        layout.addWidget(ball_grp)

        wheel_grp = QGroupBox("Scroll Wheel, Tilt && Ergonomics")
        wg = QGridLayout(wheel_grp)
        wg.setVerticalSpacing(8)

        self.natural_scroll_chk = QCheckBox("Natural Scrolling (Reverse vertical && horizontal scroll direction)")
        self.natural_scroll_chk.toggled.connect(self._on_pointer_changed)
        wg.addWidget(self.natural_scroll_chk, 0, 0, 1, 3)

        self.horiz_scroll_chk = QCheckBox("Enable Scroll Wheel Tilt Left / Right (Horizontal Scroll)")
        self.horiz_scroll_chk.toggled.connect(self._on_pointer_changed)
        wg.addWidget(self.horiz_scroll_chk, 1, 0, 1, 3)

        wg.addWidget(QLabel("Wheel Step Distance:"), 2, 0)
        self.scroll_dist_slider = QSlider(Qt.Horizontal)
        self.scroll_dist_slider.setRange(10, 50)
        self.scroll_dist_slider.valueChanged.connect(self._on_pointer_changed)
        wg.addWidget(self.scroll_dist_slider, 2, 1)
        self.scroll_dist_lbl = QLabel("15 px")
        self.scroll_dist_lbl.setMinimumWidth(52)
        wg.addWidget(self.scroll_dist_lbl, 2, 2)

        self.left_handed_chk = QCheckBox("Left-Handed Button Swap (Swaps Left && Right click)")
        self.left_handed_chk.toggled.connect(self._on_pointer_changed)
        wg.addWidget(self.left_handed_chk, 3, 0, 1, 3)

        self.mid_emul_chk = QCheckBox("Middle-Click Emulation (Press Left + Right simultaneously for Middle Click)")
        self.mid_emul_chk.toggled.connect(self._on_pointer_changed)
        wg.addWidget(self.mid_emul_chk, 4, 0, 1, 3)

        layout.addWidget(wheel_grp)
        layout.addStretch()

        scroll.setWidget(container)
        return scroll

    def _build_profiles_tab(self) -> QWidget:
        tab = QWidget()
        layout = QHBoxLayout(tab)
        layout.setSpacing(16)

        left_grp = QGroupBox("Profiles")
        ll = QVBoxLayout(left_grp)
        self.profile_list = QListWidget()
        self.profile_list.currentTextChanged.connect(self._on_profile_list_selected)
        ll.addWidget(self.profile_list, 1)

        btn_grid = QGridLayout()
        new_btn = QPushButton("+ New Profile")
        new_btn.clicked.connect(self._create_profile)
        dup_btn = QPushButton("Duplicate")
        dup_btn.clicked.connect(self._duplicate_profile)
        ren_btn = QPushButton("Rename")
        ren_btn.clicked.connect(self._rename_profile)
        del_btn = QPushButton("Delete")
        del_btn.clicked.connect(self._delete_profile)
        btn_grid.addWidget(new_btn, 0, 0)
        btn_grid.addWidget(dup_btn, 0, 1)
        btn_grid.addWidget(ren_btn, 1, 0)
        btn_grid.addWidget(del_btn, 1, 1)
        ll.addLayout(btn_grid)

        right_col = QVBoxLayout()
        right_col.setSpacing(14)

        auto_grp = QGroupBox("Automatic Application Switching")
        al = QVBoxLayout(auto_grp)
        self.auto_switch_chk = QCheckBox("Automatically switch profiles based on the active focused window")
        self.auto_switch_chk.toggled.connect(self._on_app_settings_changed)
        al.addWidget(self.auto_switch_chk)

        al.addWidget(QLabel("Match Application WM_CLASS (comma-separated, ignored for Default):"))
        match_row = QHBoxLayout()
        self.app_match_edit = QLineEdit()
        self.app_match_edit.setPlaceholderText("e.g. blender, OrcaSlicer, google-chrome, code")
        self.app_match_edit.textEdited.connect(self._on_app_match_edited)
        pick_btn = QPushButton("Pick Running Window...")
        pick_btn.clicked.connect(self._pick_running_window)
        match_row.addWidget(self.app_match_edit, 1)
        match_row.addWidget(pick_btn)
        al.addLayout(match_row)

        hint = QLabel(
            "When none of the custom profiles match the active window, ELECOM HUGE Control falls back to your selected Active Profile."
        )
        hint.setWordWrap(True)
        hint.setObjectName("Muted")
        al.addWidget(hint)
        right_col.addWidget(auto_grp)

        tmpl_grp = QGroupBox("Quick-Start Templates")
        tl = QVBoxLayout(tmpl_grp)
        tl.addWidget(QLabel("Apply a ready-made button layout to the currently selected profile:"))
        tmpl_row = QHBoxLayout()
        self.template_combo = QComboBox()
        for tname in PROFILE_TEMPLATES:
            self.template_combo.addItem(tname)
        apply_tmpl_btn = QPushButton("Apply Template")
        apply_tmpl_btn.setObjectName("PrimaryBtn")
        apply_tmpl_btn.clicked.connect(self._apply_template)
        tmpl_row.addWidget(self.template_combo, 1)
        tmpl_row.addWidget(apply_tmpl_btn)
        tl.addLayout(tmpl_row)
        right_col.addWidget(tmpl_grp)
        right_col.addStretch()

        layout.addWidget(left_grp, 2)
        right_holder = QWidget()
        right_holder.setLayout(right_col)
        layout.addWidget(right_holder, 3)
        return tab

    def _build_settings_tab(self) -> QWidget:
        tab = QWidget()
        layout = QVBoxLayout(tab)
        layout.setSpacing(14)

        startup_grp = QGroupBox("Startup, Tray && Background Service")
        sl = QVBoxLayout(startup_grp)
        self.autostart_chk = QCheckBox("Launch automatically when you log in")
        self.autostart_chk.toggled.connect(self._on_app_settings_changed)
        self.start_min_chk = QCheckBox("Start minimized in system tray on login")
        self.start_min_chk.toggled.connect(self._on_app_settings_changed)
        self.close_to_tray_chk = QCheckBox("Minimize to system tray when closing this window")
        self.close_to_tray_chk.toggled.connect(self._on_app_settings_changed)
        sl.addWidget(self.autostart_chk)
        sl.addWidget(self.start_min_chk)
        sl.addWidget(self.close_to_tray_chk)

        svc_row = QHBoxLayout()
        self.daemon_status_lbl = QLabel("Daemon: Checking...")
        restart_btn = QPushButton("Restart Background Daemon")
        restart_btn.clicked.connect(self._restart_daemon)
        svc_row.addWidget(self.daemon_status_lbl, 1)
        svc_row.addWidget(restart_btn)
        sl.addLayout(svc_row)
        layout.addWidget(startup_grp)

        diag_grp = QGroupBox("Hardware Diagnostics && Static Xorg Export")
        dl = QVBoxLayout(diag_grp)
        self.diag_text = QTextEdit()
        self.diag_text.setReadOnly(True)
        self.diag_text.setMaximumHeight(175)
        dl.addWidget(self.diag_text)

        diag_btns = QHBoxLayout()
        refresh_diag_btn = QPushButton("Refresh Hardware Info")
        refresh_diag_btn.clicked.connect(self._refresh_diagnostics)
        export_btn = QPushButton("View / Copy Xorg Config Snippet")
        export_btn.clicked.connect(self._show_xorg_export)
        diag_btns.addWidget(refresh_diag_btn)
        diag_btns.addWidget(export_btn)
        diag_btns.addStretch()
        dl.addLayout(diag_btns)
        layout.addWidget(diag_grp)

        about_lbl = QLabel(
            "Note: Official ELECOM Mouse Assistant only runs on Windows and macOS (its Windows kernel mouse hook cannot control Linux devices in Wine). "
            "ELECOM HUGE Control uses the Linux hid-elecom kernel driver, XInput2 raw interception, a filtered /dev/uinput pointer proxy for scroll anti-jitter "
            "and click debouncing, and XTEST — with no root privileges required."
        )
        about_lbl.setWordWrap(True)
        about_lbl.setObjectName("Muted")
        layout.addWidget(about_lbl)
        layout.addStretch()
        return tab

    def _setup_tray(self) -> None:
        self.tray = QSystemTrayIcon(self.icon_active, self)
        self.tray.setToolTip(APP_NAME)
        self.tray.activated.connect(self._on_tray_activated)

        self.tray_menu = QMenu()
        open_act = self.tray_menu.addAction("Open ELECOM HUGE Control")
        open_act.triggered.connect(self._show_and_raise)

        self.tray_enable_act = self.tray_menu.addAction("Remapping && Fixes Active")
        self.tray_enable_act.setCheckable(True)
        self.tray_enable_act.toggled.connect(self._on_tray_toggle_enabled)

        self.tray_profiles_menu = self.tray_menu.addMenu("Switch Profile")
        self.tray_menu.addSeparator()

        quit_gui_act = self.tray_menu.addAction("Close Tray && Window (Keep Daemon Running)")
        quit_gui_act.triggered.connect(self._quit_gui_keep_daemon)

        stop_all_act = self.tray_menu.addAction("Stop Daemon && Quit Completely")
        stop_all_act.triggered.connect(self._quit_completely)

        self.tray.setContextMenu(self.tray_menu)
        if QSystemTrayIcon.isSystemTrayAvailable():
            self.tray.show()

    def _load_state_into_ui(self) -> None:
        self._loading_ui = True
        try:
            self.master_enable_chk.setChecked(self.cfg.get("enabled", True))
            self.tray_enable_act.setChecked(self.cfg.get("enabled", True))

            self.header_profile_combo.clear()
            self.profile_list.clear()
            self.tray_profiles_menu.clear()

            active_name = self._current_profile_name()
            for pname in self.cfg["profiles"]:
                self.header_profile_combo.addItem(pname)
                self.profile_list.addItem(pname)
                act = self.tray_profiles_menu.addAction(pname)
                act.setCheckable(True)
                act.setChecked(pname == active_name)
                act.triggered.connect(lambda _c, n=pname: self._switch_profile_from_tray(n))

            self.header_profile_combo.setCurrentText(active_name)
            matches = self.profile_list.findItems(active_name, Qt.MatchExactly)
            if matches:
                self.profile_list.setCurrentItem(matches[0])

            self.auto_switch_chk.setChecked(self.cfg.get("auto_switch_profiles", True))
            self.autostart_chk.setChecked(self.cfg.get("autostart", True))
            self.start_min_chk.setChecked(self.cfg.get("start_minimized", False))
            self.close_to_tray_chk.setChecked(self.cfg.get("minimize_to_tray", True))

            self._load_fixes_into_ui()
            self._load_profile_into_ui()
            self._refresh_status()
            self._refresh_diagnostics()
        finally:
            self._loading_ui = False

    def _load_fixes_into_ui(self) -> None:
        fixes = self.cfg.get("fixes", make_default_fixes())
        self.fix_scroll_chk.setChecked(bool(fixes.get("scroll_antijitter_enabled", True)))
        self.fix_rev_slider.setValue(int(fixes.get("scroll_reversal_lock_ms", 180)))
        self.fix_rev_lbl.setText(f"{self.fix_rev_slider.value()} ms")
        self.fix_sdeb_slider.setValue(int(fixes.get("scroll_debounce_ms", 25)))
        self.fix_sdeb_lbl.setText(f"{self.fix_sdeb_slider.value()} ms")
        self.fix_confirm_chk.setChecked(bool(fixes.get("scroll_require_confirm", False)))
        self.fix_mute_wheel_chk.setChecked(bool(fixes.get("scroll_mute_wheel", False)))

        self.fix_left_chk.setChecked(bool(fixes.get("left_debounce_enabled", True)))
        self.fix_lrel_slider.setValue(int(fixes.get("left_release_debounce_ms", 55)))
        self.fix_lrel_lbl.setText(f"{self.fix_lrel_slider.value()} ms")
        self.fix_lchat_slider.setValue(int(fixes.get("left_chatter_guard_ms", 50)))
        self.fix_lchat_lbl.setText(f"{self.fix_lchat_slider.value()} ms")
        self.fix_right_chk.setChecked(bool(fixes.get("right_debounce_enabled", False)))
        self.fix_mid_chk.setChecked(bool(fixes.get("middle_debounce_enabled", False)))

    def _load_profile_into_ui(self) -> None:
        prof = self._current_profile()
        self.diagram.set_profile(prof, self.cfg.get("fixes"))
        self._refresh_button_list()
        self._load_selected_button_editor()
        self._check_left_click_safety()

        ptr = prof["pointer"]
        self.accel_slider.setValue(int(round(ptr["accel_speed"] * 100)))
        self.accel_val_lbl.setText(f"{ptr['accel_speed']:+.2f}")
        idx = self.accel_profile_combo.findData(ptr["accel_profile"])
        if idx >= 0:
            self.accel_profile_combo.setCurrentIndex(idx)

        self.prec_slider.setValue(int(round(ptr["precision_speed"] * 100)))
        self.prec_val_lbl.setText(f"{ptr['precision_speed']:.2f}")

        self.rot_slider.setValue(int(round(ptr["rotation_angle"])))
        self.rot_val_lbl.setText(f"{int(round(ptr['rotation_angle']))}°")

        self.ball_scroll_chk.setChecked(bool(ptr["ball_scroll_enabled"]))
        bs_idx = self.ball_scroll_btn_combo.findData(int(ptr["ball_scroll_button"]))
        if bs_idx >= 0:
            self.ball_scroll_btn_combo.setCurrentIndex(bs_idx)
        self.ball_scroll_btn_combo.setEnabled(bool(ptr["ball_scroll_enabled"]))
        self.ball_scroll_lock_chk.setChecked(bool(ptr["ball_scroll_lock"]))
        self.ball_scroll_lock_chk.setEnabled(bool(ptr["ball_scroll_enabled"]))

        self.natural_scroll_chk.setChecked(bool(ptr["natural_scrolling"]))
        self.horiz_scroll_chk.setChecked(bool(ptr["horizontal_scroll"]))
        self.scroll_dist_slider.setValue(int(ptr["scroll_distance"]))
        self.scroll_dist_lbl.setText(f"{int(ptr['scroll_distance'])} px")
        self.left_handed_chk.setChecked(bool(ptr["left_handed"]))
        self.mid_emul_chk.setChecked(bool(ptr["middle_emulation"]))

        is_default = self._current_profile_name() == "Default"
        self.app_match_edit.setEnabled(not is_default)
        self.app_match_edit.setText("" if is_default else prof.get("app_match", ""))

    def _refresh_button_list(self) -> None:
        prof = self._current_profile()
        self.button_list.blockSignals(True)
        self.button_list.clear()
        sel_row = 0
        for row, btn_id in enumerate(BUTTON_ORDER):
            info = BUTTONS[btn_id]
            act = prof["buttons"].get(str(btn_id), {"type": "default"})
            summary = format_action_summary(act, btn_id)
            item = QListWidgetItem(f"{info['name']} (Btn {btn_id})  →  {summary}")
            item.setData(Qt.UserRole, btn_id)
            self.button_list.addItem(item)
            if btn_id == self.selected_btn:
                sel_row = row
        self.button_list.setCurrentRow(sel_row)
        self.button_list.blockSignals(False)

    def _load_selected_button_editor(self) -> None:
        was_loading = self._loading_ui
        self._loading_ui = True
        try:
            btn_id = self.selected_btn
            info = BUTTONS[btn_id]
            self.selected_btn_title.setText(f"{info['name']} (Physical Button {btn_id})")
            self.selected_btn_desc.setText(f"{info['zone']} • {info['description']}")

            prof = self._current_profile()
            act = prof["buttons"].get(str(btn_id), {"type": "default"})
            atype = act.get("type", "default")

            t_idx = self.action_type_combo.findData(atype)
            if t_idx >= 0:
                self.action_type_combo.setCurrentIndex(t_idx)

            self._sync_action_stack_page(atype, act)
        finally:
            self._loading_ui = was_loading

    def _sync_action_stack_page(self, atype: str, act: dict[str, Any]) -> None:
        if atype == "mouse_button":
            self.action_stack.setCurrentIndex(1)
            idx = self.mouse_target_combo.findData(int(act.get("button", self.selected_btn)))
            if idx >= 0:
                self.mouse_target_combo.setCurrentIndex(idx)
        elif atype == "shortcut":
            self.action_stack.setCurrentIndex(2)
            self.shortcut_edit.setText(act.get("value", ""))
            self.shortcut_preset_combo.setCurrentIndex(0)
        elif atype == "hold_key":
            self.action_stack.setCurrentIndex(3)
            self.hold_key_edit.setText(act.get("value", "Shift_L"))
            self.hold_preset_combo.setCurrentIndex(0)
        elif atype == "media":
            self.action_stack.setCurrentIndex(4)
            idx = self.media_combo.findData(act.get("value", "vol_up"))
            if idx >= 0:
                self.media_combo.setCurrentIndex(idx)
        elif atype == "command":
            self.action_stack.setCurrentIndex(5)
            self.command_edit.setText(act.get("value", ""))
        else:
            self.action_stack.setCurrentIndex(0)
            descriptions = {
                "default": f"Uses the default native hardware function ({BUTTONS[self.selected_btn]['default_label']}).",
                "double_click": "Sends a rapid Left Double-Click when this button is pressed.",
                "triple_click": "Sends a Left Triple-Click (select line/paragraph) when pressed.",
                "drag_lock": "Click once to hold Left Click down for easy dragging; click again (or click Left) to release.",
                "ball_scroll": "Hold (or toggle in Ball & Pointer) this button and roll the 52mm ball to scroll smoothly in 2D.",
                "precision_hold": "Slows cursor speed while holding this button for pixel-accurate CAD/photo control.",
                "precision_toggle": "Press once to toggle Precision Slow Mode ON/OFF.",
                "disabled": "Ignores clicks on this button completely (prevents accidental presses).",
            }
            self.action_info_lbl.setText(descriptions.get(atype, ""))

    def _check_left_click_safety(self) -> None:
        prof = self._current_profile()
        has_left = False
        for btn_id in BUTTON_ORDER:
            act = prof["buttons"].get(str(btn_id), {"type": "default"})
            atype = act.get("type", "default")
            if (btn_id == 1 and atype == "default") or (atype == "mouse_button" and act.get("button") == 1):
                has_left = True
                break
        self.left_click_warning.setVisible(not has_left)

    def _restore_left_click(self) -> None:
        prof = self._current_profile()
        prof["buttons"]["1"] = {"type": "default"}
        self.diagram.set_profile(prof, self.cfg.get("fixes"))
        self._refresh_button_list()
        self._load_selected_button_editor()
        self._check_left_click_safety()
        self._schedule_save_and_reload()

    def _select_button(self, btn_id: int) -> None:
        if btn_id not in BUTTONS:
            return
        self.selected_btn = btn_id
        self.diagram.set_selected_button(btn_id)
        self._refresh_button_list()
        self._load_selected_button_editor()

    def _on_button_list_row_changed(self, row: int) -> None:
        if row < 0 or self._loading_ui:
            return
        item = self.button_list.item(row)
        if item:
            self._select_button(int(item.data(Qt.UserRole)))

    def _on_live_button_detected(self, btn_id: int) -> None:
        info = BUTTONS.get(btn_id)
        if not info:
            return
        self.diagram.flash_button(btn_id)
        self.live_detector_lbl.setText(
            f"Detected press: {info['name']} (Physical Button {btn_id} • {info['zone']})"
        )
        if self.auto_select_chk.isChecked():
            self._select_button(btn_id)

    def _on_action_type_changed(self) -> None:
        if self._loading_ui:
            return
        atype = self.action_type_combo.currentData()
        prof = self._current_profile()
        new_act: dict[str, Any] = {"type": atype}
        if atype == "mouse_button":
            new_act["button"] = int(self.mouse_target_combo.currentData() or 1)
        elif atype == "shortcut":
            new_act["value"] = self.shortcut_edit.text().strip() or "Ctrl+C"
        elif atype == "hold_key":
            new_act["value"] = self.hold_key_edit.text().strip() or "Shift_L"
        elif atype == "media":
            new_act["value"] = self.media_combo.currentData() or "vol_up"
        elif atype == "command":
            new_act["value"] = self.command_edit.text().strip()
        elif atype == "ball_scroll":
            for b_str, existing in prof["buttons"].items():
                if existing.get("type") == "ball_scroll":
                    prof["buttons"][b_str] = {"type": "default"}
            prof["pointer"]["ball_scroll_enabled"] = True
            prof["pointer"]["ball_scroll_button"] = self.selected_btn

        old_type = prof["buttons"].get(str(self.selected_btn), {}).get("type")
        if old_type == "ball_scroll" and atype != "ball_scroll":
            prof["pointer"]["ball_scroll_enabled"] = False

        prof["buttons"][str(self.selected_btn)] = new_act
        sync_ball_scroll_button(prof)
        self._loading_ui = True
        try:
            self._sync_action_stack_page(atype, new_act)
            self._load_profile_into_ui()
        finally:
            self._loading_ui = False
        self._schedule_save_and_reload()

    def _on_action_param_changed(self) -> None:
        if self._loading_ui:
            return
        prof = self._current_profile()
        atype = self.action_type_combo.currentData()
        act: dict[str, Any] = {"type": atype}
        if atype == "mouse_button":
            act["button"] = int(self.mouse_target_combo.currentData() or 1)
        elif atype == "shortcut":
            act["value"] = self.shortcut_edit.text().strip()
        elif atype == "hold_key":
            act["value"] = self.hold_key_edit.text().strip()
        elif atype == "media":
            act["value"] = self.media_combo.currentData() or "vol_up"
        elif atype == "command":
            act["value"] = self.command_edit.text().strip()

        prof["buttons"][str(self.selected_btn)] = act
        self.diagram.set_profile(prof, self.cfg.get("fixes"))
        self._refresh_button_list()
        self._check_left_click_safety()
        self._schedule_save_and_reload()

    def _on_shortcut_recorded(self, combo: str) -> None:
        self.shortcut_edit.setText(combo)
        self._on_action_param_changed()

    def _on_shortcut_preset_picked(self) -> None:
        combo = self.shortcut_preset_combo.currentData()
        if combo:
            self.shortcut_edit.setText(combo)
            self._on_action_param_changed()

    def _on_hold_preset_picked(self) -> None:
        sym = self.hold_preset_combo.currentData()
        if sym:
            self.hold_key_edit.setText(sym)
            self._on_action_param_changed()

    def _reset_selected_button(self) -> None:
        prof = self._current_profile()
        if prof["buttons"].get(str(self.selected_btn), {}).get("type") == "ball_scroll":
            prof["pointer"]["ball_scroll_enabled"] = False
        prof["buttons"][str(self.selected_btn)] = {"type": "default"}
        self._loading_ui = True
        try:
            self._load_profile_into_ui()
        finally:
            self._loading_ui = False
        self._schedule_save_and_reload()

    def _reset_all_buttons(self) -> None:
        prof = self._current_profile()
        prof["buttons"] = make_default_buttons()
        prof["pointer"]["ball_scroll_enabled"] = False
        self._loading_ui = True
        try:
            self._load_profile_into_ui()
        finally:
            self._loading_ui = False
        self._schedule_save_and_reload()

    def _on_fixes_changed(self) -> None:
        if self._loading_ui:
            return
        fixes = self.cfg.setdefault("fixes", make_default_fixes())
        fixes["scroll_antijitter_enabled"] = self.fix_scroll_chk.isChecked()
        fixes["scroll_reversal_lock_ms"] = int(self.fix_rev_slider.value())
        self.fix_rev_lbl.setText(f"{fixes['scroll_reversal_lock_ms']} ms")
        fixes["scroll_debounce_ms"] = int(self.fix_sdeb_slider.value())
        self.fix_sdeb_lbl.setText(f"{fixes['scroll_debounce_ms']} ms")
        fixes["scroll_require_confirm"] = self.fix_confirm_chk.isChecked()
        fixes["scroll_mute_wheel"] = self.fix_mute_wheel_chk.isChecked()

        fixes["left_debounce_enabled"] = self.fix_left_chk.isChecked()
        fixes["left_release_debounce_ms"] = int(self.fix_lrel_slider.value())
        self.fix_lrel_lbl.setText(f"{fixes['left_release_debounce_ms']} ms")
        fixes["left_chatter_guard_ms"] = int(self.fix_lchat_slider.value())
        self.fix_lchat_lbl.setText(f"{fixes['left_chatter_guard_ms']} ms")
        fixes["right_debounce_enabled"] = self.fix_right_chk.isChecked()
        fixes["middle_debounce_enabled"] = self.fix_mid_chk.isChecked()

        self.diagram.set_profile(self._current_profile(), fixes)
        self._schedule_save_and_reload()

    def _rescue_fn3_ball_scroll(self) -> None:
        prof = self._current_profile()
        for b_str, act in prof["buttons"].items():
            if act.get("type") == "ball_scroll":
                prof["buttons"][b_str] = {"type": "default"}
        prof["buttons"]["12"] = {"type": "ball_scroll"}
        prof["pointer"]["ball_scroll_enabled"] = True
        prof["pointer"]["ball_scroll_button"] = 12
        sync_ball_scroll_button(prof)
        self._loading_ui = True
        try:
            self._load_profile_into_ui()
        finally:
            self._loading_ui = False
        self._flush_save_and_reload()

    def _rescue_fn1_left_click(self) -> None:
        prof = self._current_profile()
        prof["buttons"]["10"] = {"type": "mouse_button", "button": 1}
        self._loading_ui = True
        try:
            self._load_profile_into_ui()
        finally:
            self._loading_ui = False
        self._flush_save_and_reload()

    def _rescue_fn2_drag_lock(self) -> None:
        prof = self._current_profile()
        prof["buttons"]["11"] = {"type": "drag_lock"}
        self._loading_ui = True
        try:
            self._load_profile_into_ui()
        finally:
            self._loading_ui = False
        self._flush_save_and_reload()

    def _reset_filter_stats(self) -> None:
        send_ipc_command({"cmd": "reset_stats"})
        self._refresh_status()

    def _reset_fixes_defaults(self) -> None:
        self.cfg["fixes"] = make_default_fixes()
        self._loading_ui = True
        try:
            self._load_fixes_into_ui()
            self.diagram.set_profile(self._current_profile(), self.cfg["fixes"])
        finally:
            self._loading_ui = False
        self._flush_save_and_reload()

    def _emergency_recover(self) -> None:
        send_ipc_command({"cmd": "stop"})
        time.sleep(0.25)
        recover_all_elecom_devices()
        ensure_daemon_started()
        self._refresh_status()
        self._refresh_diagnostics()

    def _on_pointer_changed(self) -> None:
        if self._loading_ui:
            return
        prof = self._current_profile()
        ptr = prof["pointer"]
        ptr["accel_speed"] = round(self.accel_slider.value() / 100.0, 2)
        self.accel_val_lbl.setText(f"{ptr['accel_speed']:+.2f}")

        ptr["accel_profile"] = self.accel_profile_combo.currentData() or "adaptive"

        ptr["precision_speed"] = round(self.prec_slider.value() / 100.0, 2)
        self.prec_val_lbl.setText(f"{ptr['precision_speed']:.2f}")

        ptr["rotation_angle"] = float(self.rot_slider.value())
        self.rot_val_lbl.setText(f"{int(ptr['rotation_angle'])}°")

        ptr["ball_scroll_lock"] = self.ball_scroll_lock_chk.isChecked()
        ptr["natural_scrolling"] = self.natural_scroll_chk.isChecked()
        ptr["horizontal_scroll"] = self.horiz_scroll_chk.isChecked()

        ptr["scroll_distance"] = int(self.scroll_dist_slider.value())
        self.scroll_dist_lbl.setText(f"{ptr['scroll_distance']} px")

        ptr["left_handed"] = self.left_handed_chk.isChecked()
        ptr["middle_emulation"] = self.mid_emul_chk.isChecked()
        self._schedule_save_and_reload()

    def _on_ball_scroll_toggled(self, checked: bool) -> None:
        if self._loading_ui:
            return
        prof = self._current_profile()
        ptr = prof["pointer"]
        ptr["ball_scroll_enabled"] = checked
        target_btn = int(self.ball_scroll_btn_combo.currentData() or 12)
        ptr["ball_scroll_button"] = target_btn

        for b_str, act in prof["buttons"].items():
            if act.get("type") == "ball_scroll":
                prof["buttons"][b_str] = {"type": "default"}
        if checked:
            prof["buttons"][str(target_btn)] = {"type": "ball_scroll"}

        self._loading_ui = True
        try:
            self._load_profile_into_ui()
        finally:
            self._loading_ui = False
        self._schedule_save_and_reload()

    def _on_ball_scroll_btn_changed(self) -> None:
        if self._loading_ui or not self.ball_scroll_chk.isChecked():
            return
        self._on_ball_scroll_toggled(True)

    def _on_header_profile_changed(self, name: str) -> None:
        if self._loading_ui or not name or name not in self.cfg["profiles"]:
            return
        self.cfg["active_profile"] = name
        self._loading_ui = True
        try:
            self._load_state_into_ui()
        finally:
            self._loading_ui = False
        self._flush_save_and_reload()

    def _on_profile_list_selected(self, name: str) -> None:
        if self._loading_ui or not name or name not in self.cfg["profiles"]:
            return
        self._on_header_profile_changed(name)

    def _on_master_enable_toggled(self, checked: bool) -> None:
        if self._loading_ui:
            return
        self.cfg["enabled"] = checked
        self.tray_enable_act.blockSignals(True)
        self.tray_enable_act.setChecked(checked)
        self.tray_enable_act.blockSignals(False)
        self._flush_save_and_reload()

    def _on_tray_toggle_enabled(self, checked: bool) -> None:
        self.master_enable_chk.setChecked(checked)

    def _switch_profile_from_tray(self, name: str) -> None:
        if name in self.cfg["profiles"]:
            self.cfg["active_profile"] = name
            self._load_state_into_ui()
            self._flush_save_and_reload()

    def _create_profile(self) -> None:
        name, ok = QInputDialog.getText(self, "New Profile", "Profile name (e.g. Blender, Browser, Gaming):")
        if not ok or not name.strip():
            return
        clean = name.strip()
        if clean in self.cfg["profiles"]:
            QMessageBox.warning(self, "Profile Exists", f"A profile named '{clean}' already exists.")
            return
        base_ptr = self._current_profile().get("pointer")
        self.cfg["profiles"][clean] = make_profile(clean, base_pointer=base_ptr)
        self.cfg["active_profile"] = clean
        self._load_state_into_ui()
        self._flush_save_and_reload()

    def _duplicate_profile(self) -> None:
        src_name = self._current_profile_name()
        name, ok = QInputDialog.getText(self, "Duplicate Profile", "New profile name:", text=f"{src_name} Copy")
        if not ok or not name.strip():
            return
        clean = name.strip()
        if clean in self.cfg["profiles"]:
            QMessageBox.warning(self, "Profile Exists", f"A profile named '{clean}' already exists.")
            return
        cloned = deep_copy_profile(self._current_profile())
        cloned["name"] = clean
        cloned["app_match"] = ""
        self.cfg["profiles"][clean] = cloned
        self.cfg["active_profile"] = clean
        self._load_state_into_ui()
        self._flush_save_and_reload()

    def _rename_profile(self) -> None:
        old_name = self._current_profile_name()
        if old_name == "Default":
            QMessageBox.information(self, "Protected Profile", "The 'Default' profile cannot be renamed.")
            return
        new_name, ok = QInputDialog.getText(self, "Rename Profile", "New profile name:", text=old_name)
        if not ok or not new_name.strip():
            return
        clean = new_name.strip()
        if clean == old_name:
            return
        if clean in self.cfg["profiles"]:
            QMessageBox.warning(self, "Profile Exists", f"A profile named '{clean}' already exists.")
            return
        prof = self.cfg["profiles"].pop(old_name)
        prof["name"] = clean
        self.cfg["profiles"][clean] = prof
        self.cfg["active_profile"] = clean
        self._load_state_into_ui()
        self._flush_save_and_reload()

    def _delete_profile(self) -> None:
        name = self._current_profile_name()
        if name == "Default":
            QMessageBox.information(self, "Protected Profile", "The 'Default' profile cannot be deleted.")
            return
        ans = QMessageBox.question(self, "Delete Profile", f"Delete profile '{name}'?")
        if ans != QMessageBox.Yes:
            return
        self.cfg["profiles"].pop(name, None)
        self.cfg["active_profile"] = "Default"
        self._load_state_into_ui()
        self._flush_save_and_reload()

    def _on_app_match_edited(self) -> None:
        if self._loading_ui:
            return
        prof = self._current_profile()
        if self._current_profile_name() != "Default":
            prof["app_match"] = self.app_match_edit.text().strip()
            self._schedule_save_and_reload()

    def _pick_running_window(self) -> None:
        if self._current_profile_name() == "Default":
            QMessageBox.information(self, "Default Profile", "Create or select a custom profile to bind to specific apps.")
            return
        try:
            disp = Xlib.display.Display()
            windows = list_open_window_classes(disp)
            disp.close()
        except Exception:
            windows = []
        if not windows:
            QMessageBox.information(self, "No Windows Found", "Could not enumerate open application windows.")
            return
        dlg = WindowPickerDialog(windows, self)
        if dlg.exec_() == QDialog.Accepted and dlg.selected_class:
            existing = [t.strip() for t in self.app_match_edit.text().split(",") if t.strip()]
            if dlg.selected_class not in existing:
                existing.append(dlg.selected_class)
            self.app_match_edit.setText(", ".join(existing))
            self._on_app_match_edited()

    def _apply_template(self) -> None:
        tname = self.template_combo.currentText()
        tmpl = PROFILE_TEMPLATES.get(tname)
        if not tmpl:
            return
        prof = self._current_profile()
        prof["buttons"] = copy.deepcopy(tmpl["buttons"])
        prof["pointer"].update(copy.deepcopy(tmpl["pointer"]))
        if not tmpl["pointer"].get("ball_scroll_enabled"):
            prof["pointer"]["ball_scroll_enabled"] = False
        sync_ball_scroll_button(prof)
        self._loading_ui = True
        try:
            self._load_profile_into_ui()
        finally:
            self._loading_ui = False
        self._flush_save_and_reload()

    def _on_app_settings_changed(self) -> None:
        if self._loading_ui:
            return
        self.cfg["auto_switch_profiles"] = self.auto_switch_chk.isChecked()
        self.cfg["autostart"] = self.autostart_chk.isChecked()
        self.cfg["start_minimized"] = self.start_min_chk.isChecked()
        self.cfg["minimize_to_tray"] = self.close_to_tray_chk.isChecked()
        sync_autostart_file(self.cfg["autostart"], self.cfg["start_minimized"])
        self._schedule_save_and_reload()

    def _schedule_save_and_reload(self) -> None:
        self._apply_timer.start(140)

    def _flush_save_and_reload(self) -> None:
        self._apply_timer.stop()
        self.cfg = save_config(self.cfg)
        ensure_daemon_started()
        send_ipc_command({"cmd": "reload"})
        self._refresh_status()
        self._refresh_diagnostics()

    def _restart_daemon(self) -> None:
        send_ipc_command({"cmd": "stop"})
        time.sleep(0.25)
        ensure_daemon_started()
        self._refresh_status()

    def _refresh_status(self) -> None:
        self.devices = find_elecom_devices()
        if hasattr(self, "listener"):
            self.listener.set_target_ids([d.device_id for d in self.devices])
        status = send_ipc_command({"cmd": "status"}, timeout=0.4)

        if self.devices:
            dev = self.devices[0]
            vid_pid = f"{dev.vendor_id:04x}:{dev.product_id:04x}" if dev.vendor_id and dev.product_id else "USB"
            self.device_pill.setText(f"Connected: ELECOM HUGE ({vid_pid} • ID {dev.device_id})")
            self.device_pill.setObjectName("PillConnected")
        else:
            self.device_pill.setText("Waiting for ELECOM HUGE trackball...")
            self.device_pill.setObjectName("PillDisconnected")
        self.device_pill.style().unpolish(self.device_pill)
        self.device_pill.style().polish(self.device_pill)

        if status and status.get("ok"):
            prec = status.get("precision_active", False)
            eff = status.get("effective_profile", self._current_profile_name())
            enabled = status.get("enabled", True)
            proxy_on = status.get("proxy_active", False)
            vdev_id = status.get("virtual_device_id")
            drag_lock = status.get("drag_lock_active", False)

            self.daemon_status_lbl.setText(
                f"Daemon: Running (PID {status.get('pid')}) • Profile: {eff}"
                + (f" • Filtered Proxy ID {vdev_id}" if proxy_on else " • Direct Mode")
                + (" • PRECISION ON" if prec else "")
            )
            if proxy_on:
                self.proxy_status_lbl.setText(
                    f"Filtered Proxy: Active (Virtual Pointer ID {vdev_id})"
                    + ("  •  DRAG LOCK HELD" if drag_lock else "")
                )
                self.proxy_status_lbl.setStyleSheet("font-weight: 700; color: #6ce89f;")
            else:
                self.proxy_status_lbl.setText("Filtered Proxy: Inactive (enable a wheel or click fix above to engage)")
                self.proxy_status_lbl.setStyleSheet("font-weight: 700; color: #ffc078;")

            stats = status.get("stats", {})
            self.stat_scroll_lbl.setText(str(stats.get("scroll_glitches_blocked", 0)))
            self.stat_bounce_lbl.setText(str(stats.get("left_bounces_blocked", 0)))
            self.stat_dropout_lbl.setText(str(stats.get("left_dropouts_bridged", 0)))

            if not enabled:
                self.tray.setIcon(self.icon_paused)
                self.tray.setToolTip(f"{APP_NAME} (Paused)")
            elif prec:
                self.tray.setIcon(self.icon_precision)
                self.tray.setToolTip(f"{APP_NAME} — Precision Mode ({eff})")
            else:
                self.tray.setIcon(self.icon_active)
                self.tray.setToolTip(f"{APP_NAME} — {eff}")
        else:
            self.daemon_status_lbl.setText("Daemon: Not running (click Restart Background Daemon)")
            self.proxy_status_lbl.setText("Filtered Proxy: Daemon Offline")
            self.proxy_status_lbl.setStyleSheet("font-weight: 700; color: #ff8e8e;")
            self.tray.setIcon(self.icon_paused)

    def _refresh_diagnostics(self) -> None:
        lines: list[str] = []
        if not self.devices:
            lines.append("No ELECOM HUGE device detected via XInput.")
        else:
            for d in self.devices:
                vp = f"{d.vendor_id:04x}:{d.product_id:04x}" if d.vendor_id and d.product_id else "unknown"
                state = "Floating (Filtered via Virtual Proxy)" if d.is_floating else "Attached (Direct)"
                lines.append(f"Physical Device: {d.name} (ID: {d.device_id}, USB: {vp}, Node: {d.device_node}, State: {state})")
                if not d.is_floating:
                    try:
                        bmap = subprocess.check_output(["xinput", "get-button-map", str(d.device_id)], text=True).strip()
                        lines.append(f"Physical Button Map: {bmap}")
                    except Exception:
                        pass

        vdev = find_virtual_proxy_device()
        target_dev = vdev if vdev is not None else (self.devices[0] if self.devices else None)
        if vdev is not None:
            lines.append(f"Virtual Filtered Proxy: {vdev.name} (XInput ID: {vdev.device_id}, Node: {vdev.device_node})")
        if target_dev is not None:
            props = get_device_props(target_dev.device_id)
            for pkey in (
                "libinput Accel Speed",
                "libinput Accel Profile Enabled",
                "libinput Scroll Method Enabled",
                "libinput Button Scrolling Button",
                "libinput Natural Scrolling Enabled",
                "libinput Rotation Angle",
            ):
                if pkey in props:
                    lines.append(f"{pkey}: {props[pkey]}")
        self.diag_text.setPlainText("\n".join(lines))

    def _show_xorg_export(self) -> None:
        snippet = generate_xorg_conf(self._current_profile())
        dlg = QDialog(self)
        dlg.setWindowTitle("Static Xorg Configuration Snippet")
        dlg.resize(560, 380)
        lay = QVBoxLayout(dlg)
        lay.addWidget(QLabel("Optional system-wide Xorg snippet (/etc/X11/xorg.conf.d/20-elecom-huge.conf):"))
        txt = QTextEdit()
        txt.setReadOnly(True)
        txt.setPlainText(snippet)
        lay.addWidget(txt)
        btns = QHBoxLayout()
        copy_btn = QPushButton("Copy to Clipboard")
        copy_btn.clicked.connect(lambda: QApplication.clipboard().setText(snippet))
        close_btn = QPushButton("Close")
        close_btn.clicked.connect(dlg.accept)
        btns.addWidget(copy_btn)
        btns.addStretch()
        btns.addWidget(close_btn)
        lay.addLayout(btns)
        dlg.exec_()

    def _on_tray_activated(self, reason: QSystemTrayIcon.ActivationReason) -> None:
        if reason in (QSystemTrayIcon.Trigger, QSystemTrayIcon.DoubleClick):
            if self.isVisible():
                self.hide()
            else:
                self._show_and_raise()

    def _show_and_raise(self) -> None:
        self.showNormal()
        self.raise_()
        self.activateWindow()

    def closeEvent(self, event: Any) -> None:
        if self.cfg.get("minimize_to_tray", True) and QSystemTrayIcon.isSystemTrayAvailable():
            event.ignore()
            self.hide()
        else:
            self._shutdown_gui()
            event.accept()

    def _quit_gui_keep_daemon(self) -> None:
        self._shutdown_gui()
        QApplication.quit()

    def _quit_completely(self) -> None:
        send_ipc_command({"cmd": "stop"})
        self._shutdown_gui()
        QApplication.quit()

    def _shutdown_gui(self) -> None:
        self._status_timer.stop()
        if self.listener.isRunning():
            self.listener.requestInterruption()
            self.listener.wait(600)
        self.tray.hide()


def _notify_existing_instance() -> bool:
    sock = QLocalSocket()
    sock.connectToServer(GUI_SOCKET_NAME)
    if sock.waitForConnected(250):
        sock.write(b"raise\n")
        sock.waitForBytesWritten(250)
        sock.disconnectFromServer()
        return True
    return False


def main() -> int:
    start_minimized = "--tray" in sys.argv
    app = QApplication(sys.argv)
    app.setApplicationName(APP_NAME)
    app.setQuitOnLastWindowClosed(False)
    chk_path = ensure_checkmark_icon_file()
    app.setStyleSheet(
        DARK_STYLESHEET
        + f"\nQCheckBox::indicator:checked {{ image: url({chk_path}); }}\n"
    )

    if _notify_existing_instance():
        return 0

    QLocalServer.removeServer(GUI_SOCKET_NAME)
    ipc_server = QLocalServer(app)
    ipc_server.listen(GUI_SOCKET_NAME)

    win = ElecomHugeWindow(start_minimized=start_minimized)

    def _on_new_gui_conn() -> None:
        conn = ipc_server.nextPendingConnection()
        if conn:
            conn.close()
        win._show_and_raise()

    ipc_server.newConnection.connect(_on_new_gui_conn)

    signal.signal(signal.SIGINT, lambda *_: win._quit_gui_keep_daemon())
    return app.exec_()


if __name__ == "__main__":
    raise SystemExit(main())
