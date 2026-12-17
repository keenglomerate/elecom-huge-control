"""Procedural high-DPI icon rendering and desktop cutout icon for ELECOM HUGE Control."""

from __future__ import annotations

from PyQt5.QtCore import QPointF, QRectF, Qt
from PyQt5.QtGui import (
    QBrush,
    QColor,
    QIcon,
    QLinearGradient,
    QPainter,
    QPainterPath,
    QPen,
    QPixmap,
    QRadialGradient,
)

from .constants import ASSET_MOUSE_PNG, CACHE_DIR, ICON_PATH


def render_trackball_pixmap(size: int = 128, state: str = "active") -> QPixmap:
    """Render a tray icon matching the real ELECOM HUGE silhouette (ball upper-left, palm rest lower-right)."""
    pm = QPixmap(size, size)
    pm.fill(Qt.transparent)
    p = QPainter(pm)
    p.setRenderHint(QPainter.Antialiasing, True)

    s = float(size)
    # Sculpted real ELECOM HUGE silhouette
    body = QPainterPath()
    body.moveTo(s * 0.22, s * 0.14)
    body.cubicTo(s * 0.42, s * 0.04, s * 0.72, s * 0.04, s * 0.84, s * 0.12)
    body.cubicTo(s * 0.92, s * 0.32, s * 0.93, s * 0.70, s * 0.74, s * 0.88)
    body.cubicTo(s * 0.56, s * 0.97, s * 0.30, s * 0.95, s * 0.20, s * 0.82)
    body.cubicTo(s * 0.10, s * 0.68, s * 0.08, s * 0.34, s * 0.22, s * 0.14)
    body.closeSubpath()

    body_grad = QLinearGradient(0, s * 0.06, s, s * 0.94)
    body_grad.setColorAt(0.0, QColor("#2f3644"))
    body_grad.setColorAt(1.0, QColor("#141820"))
    p.setBrush(QBrush(body_grad))
    p.setPen(QPen(QColor("#485266"), max(1.4, s * 0.025)))
    p.drawPath(body)

    # Trackball positioned in upper-left matching the real mouse
    cx, cy = s * 0.38, s * 0.28
    r_socket = s * 0.20
    p.setBrush(QBrush(QColor("#0d1016")))
    p.setPen(QPen(QColor("#384254"), max(1.0, s * 0.018)))
    p.drawEllipse(QPointF(cx, cy), r_socket, r_socket)

    r_ball = s * 0.175
    ball_grad = QRadialGradient(cx - r_ball * 0.32, cy - r_ball * 0.32, r_ball * 1.45)
    if state == "paused":
        ball_grad.setColorAt(0.0, QColor("#9aa3b2"))
        ball_grad.setColorAt(0.55, QColor("#5b6373"))
        ball_grad.setColorAt(1.0, QColor("#303642"))
    elif state == "precision":
        ball_grad.setColorAt(0.0, QColor("#ffd57e"))
        ball_grad.setColorAt(0.5, QColor("#e88f1e"))
        ball_grad.setColorAt(1.0, QColor("#7c3e06"))
    else:
        ball_grad.setColorAt(0.0, QColor("#ff7084"))
        ball_grad.setColorAt(0.45, QColor("#d61f38"))
        ball_grad.setColorAt(1.0, QColor("#5e0916"))

    p.setBrush(QBrush(ball_grad))
    p.setPen(Qt.NoPen)
    p.drawEllipse(QPointF(cx, cy), r_ball, r_ball)

    # Specular highlight
    p.setBrush(QBrush(QColor(255, 255, 255, 145)))
    p.drawEllipse(QPointF(cx - r_ball * 0.32, cy - r_ball * 0.32), r_ball * 0.24, r_ball * 0.16)

    # Right & Fn3 top vertical keys
    p.setPen(QPen(QColor("#4f5a70"), max(1.0, s * 0.015)))
    p.drawLine(QPointF(s * 0.65, s * 0.08), QPointF(s * 0.63, s * 0.31))
    p.drawLine(QPointF(s * 0.74, s * 0.09), QPointF(s * 0.73, s * 0.33))

    p.end()
    return pm


def make_app_icon(state: str = "active") -> QIcon:
    icon = QIcon()
    for sz in (16, 24, 32, 48, 64, 128):
        icon.addPixmap(render_trackball_pixmap(sz, state=state))
    return icon


def ensure_desktop_icon_file() -> str:
    ICON_PATH.parent.mkdir(parents=True, exist_ok=True)
    if ASSET_MOUSE_PNG.exists():
        pm = QPixmap(256, 256)
        pm.fill(Qt.transparent)
        p = QPainter(pm)
        p.setRenderHint(QPainter.Antialiasing, True)
        p.setRenderHint(QPainter.SmoothPixmapTransform, True)

        bg_grad = QLinearGradient(0, 0, 256, 256)
        bg_grad.setColorAt(0.0, QColor("#222836"))
        bg_grad.setColorAt(1.0, QColor("#12161f"))
        p.setBrush(QBrush(bg_grad))
        p.setPen(QPen(QColor("#3c465b"), 4))
        p.drawRoundedRect(QRectF(8, 8, 240, 240), 52, 52)

        cutout = QPixmap(str(ASSET_MOUSE_PNG))
        scaled = cutout.scaled(218, 218, Qt.KeepAspectRatio, Qt.SmoothTransformation)
        x = (256 - scaled.width()) / 2.0
        y = (256 - scaled.height()) / 2.0
        p.drawPixmap(int(round(x)), int(round(y)), scaled)
        p.end()
        pm.save(str(ICON_PATH), "PNG")
    else:
        render_trackball_pixmap(256, state="active").save(str(ICON_PATH), "PNG")
    return str(ICON_PATH)


def ensure_checkmark_icon_file() -> str:
    CACHE_DIR.mkdir(parents=True, exist_ok=True)
    chk_path = CACHE_DIR / "checkmark.png"
    pm = QPixmap(16, 16)
    pm.fill(Qt.transparent)
    p = QPainter(pm)
    p.setRenderHint(QPainter.Antialiasing, True)
    pen = QPen(QColor("#ffffff"), 2.3, Qt.SolidLine, Qt.RoundCap, Qt.RoundJoin)
    p.setPen(pen)
    p.drawLine(QPointF(3.5, 8.2), QPointF(6.6, 11.4))
    p.drawLine(QPointF(6.6, 11.4), QPointF(12.5, 4.6))
    p.end()
    pm.save(str(chk_path), "PNG")
    return str(chk_path)
