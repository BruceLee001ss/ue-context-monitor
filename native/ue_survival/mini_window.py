"""Always-on-top native Mini pill (no Tk, no WebView)."""
from __future__ import annotations

from typing import Any

from PySide6.QtCore import QPoint, QRectF, QSettings, Qt, Signal
from PySide6.QtGui import QColor, QFont, QPainter, QPainterPath, QPen, QPixmap
from PySide6.QtWidgets import QApplication, QMenu, QWidget

from . import theme
from .paths import APP_ID, ORG_NAME, asset
from .theme import format_int


class MiniWindow(QWidget):
    open_requested = Signal()

    def __init__(self) -> None:
        super().__init__(None)
        self.setWindowTitle("UE 续航 悬浮条")
        self.setWindowFlags(Qt.FramelessWindowHint | Qt.WindowStaysOnTopHint | Qt.Tool)
        self.setAttribute(Qt.WA_TranslucentBackground, True)
        self.setAttribute(Qt.WA_ShowWithoutActivating, True)
        self.setFixedSize(392, 86)
        self.setCursor(Qt.PointingHandCursor)
        self.setToolTip("UE 续航 · 点击打开完整仪表盘，拖动可移动")
        self._settings = QSettings(ORG_NAME, APP_ID)
        self._status: dict[str, Any] = {}
        self._drag_origin: QPoint | None = None
        self._window_origin: QPoint | None = None
        self._dragged = False
        self._placed = False
        self._hover = False
        icon = QPixmap(str(asset("icon-128.png")))
        self._icon = icon.scaled(40, 40, Qt.KeepAspectRatio, Qt.SmoothTransformation) if not icon.isNull() else QPixmap()

    def update_status(self, status: dict[str, Any]) -> None:
        self._status = status or {}
        self.update()

    def showEvent(self, event) -> None:
        super().showEvent(event)
        if not self._placed:
            self._placed = True
            saved = self._settings.value("miniPos", None)
            target = None
            if isinstance(saved, QPoint):
                target = saved
            if target is None:
                screen = QApplication.primaryScreen()
                geo = screen.availableGeometry() if screen else None
                if geo is not None:
                    target = QPoint(geo.right() - self.width() - 24, geo.bottom() - self.height() - 80)
            if target is not None:
                self.move(self._clamp_position(target))

    def _clamp_position(self, point: QPoint) -> QPoint:
        screen = QApplication.screenAt(point + QPoint(self.width() // 2, self.height() // 2))
        if screen is None:
            screen = QApplication.primaryScreen()
        if screen is None:
            return point
        geo = screen.availableGeometry()
        x = max(geo.left(), min(point.x(), geo.right() - self.width() + 1))
        y = max(geo.top(), min(point.y(), geo.bottom() - self.height() + 1))
        return QPoint(x, y)

    def _save_position(self) -> None:
        self._settings.setValue("miniPos", self.pos())

    # -- interaction -----------------------------------------------------
    def mousePressEvent(self, event) -> None:
        if event.button() == Qt.LeftButton:
            self._drag_origin = event.globalPosition().toPoint()
            self._window_origin = self.pos()
            self._dragged = False
            event.accept()

    def mouseMoveEvent(self, event) -> None:
        if self._drag_origin is not None and event.buttons() & Qt.LeftButton:
            delta = event.globalPosition().toPoint() - self._drag_origin
            if abs(delta.x()) + abs(delta.y()) > 3:
                self._dragged = True
            if self._window_origin is not None:
                self.move(self._clamp_position(self._window_origin + delta))
            event.accept()

    def mouseReleaseEvent(self, event) -> None:
        if event.button() == Qt.LeftButton:
            was_dragged = self._dragged
            self._drag_origin = None
            self._window_origin = None
            self._dragged = False
            if was_dragged:
                self._save_position()
            elif self.rect().contains(event.position().toPoint()):
                self.open_requested.emit()
            event.accept()

    def contextMenuEvent(self, event) -> None:
        menu = QMenu(self)
        open_action = menu.addAction("打开完整窗口")
        open_action.triggered.connect(self.open_requested.emit)
        menu.addSeparator()
        hide_action = menu.addAction("隐藏悬浮条")
        hide_action.triggered.connect(self.hide)
        menu.exec(event.globalPos())

    def enterEvent(self, event) -> None:
        self._hover = True
        self.update()
        super().enterEvent(event)

    def leaveEvent(self, event) -> None:
        self._hover = False
        self.update()
        super().leaveEvent(event)

    # -- rendering -------------------------------------------------------
    def paintEvent(self, _event) -> None:
        painter = QPainter(self)
        painter.setRenderHint(QPainter.Antialiasing, True)
        w, h = self.width(), self.height()
        card = QRectF(8, 6, w - 16, h - 13)
        radius = 20.0
        # Soft fake shadow (keeps the translucent window light and dependency-free).
        painter.setPen(Qt.NoPen)
        for spread, alpha, dy in ((5, 9, 4), (3, 14, 3), (1, 22, 2)):
            shadow = card.adjusted(-spread, -spread + dy, spread, spread + dy)
            painter.setBrush(QColor(0, 0, 0, alpha))
            painter.drawRoundedRect(shadow, radius + spread, radius + spread)
        border = QColor("#C3D5F1") if self._hover else QColor("#DFE3EA")
        painter.setBrush(QColor("#FFFFFF"))
        painter.setPen(QPen(border, 1))
        painter.drawRoundedRect(card, radius, radius)

        status = self._status or {}
        ok = bool(status.get("ok"))
        usage = status.get("usage") or {}
        tokens = int(usage.get("tokens") or 0) if ok else None
        window = int(usage.get("window") or 0) if ok else 0
        pct = float(usage.get("usedPct") or 0) if ok else None
        color = QColor(theme.level_color(usage.get("level") if ok else "neutral"))
        level_text = "ok" if ok else "neutral"

        icon_x, icon_y = 20.0, 23.0
        if not self._icon.isNull():
            painter.drawPixmap(int(icon_x), int(icon_y), self._icon)

        text_x = 72.0
        font = QFont(self.font())
        font.setPixelSize(22)
        font.setWeight(QFont.Bold)
        painter.setFont(font)
        painter.setPen(QColor(theme.INK))
        tokens_text = format_int(tokens) if tokens is not None else "—"
        painter.drawText(QPoint(int(text_x), int(42)), tokens_text)
        tokens_width = painter.fontMetrics().horizontalAdvance(tokens_text)
        small = QFont(self.font())
        small.setPixelSize(10)
        small.setWeight(QFont.Medium)
        painter.setFont(small)
        painter.setPen(QColor(theme.FAINT))
        if window:
            painter.drawText(QPoint(int(text_x + tokens_width + 7), int(41)), f"/ {format_int(window)}")

        # Right-hand percentage.
        pct_font = QFont(self.font())
        pct_font.setPixelSize(24)
        pct_font.setWeight(QFont.Bold)
        painter.setFont(pct_font)
        right_x = w - 22
        pct_text = f"{pct:.1f}%" if pct is not None else "—"
        metrics = painter.fontMetrics()
        painter.setPen(color if ok else QColor(theme.FAINT))
        painter.drawText(QPoint(int(right_x - metrics.horizontalAdvance(pct_text)), 43), pct_text)

        painter.setFont(small)
        painter.setPen(QColor(theme.SECONDARY))
        if ok:
            remaining = window - (tokens or 0) if window else None
            if usage.get("untilThreshold") is not None:
                sub = f"距自动压缩线 {format_int(usage.get('untilThreshold'))}"
            elif remaining is not None:
                sub = f"剩余 {format_int(remaining)} tokens"
            else:
                sub = "只读本机会话"
        else:
            sub = "等待 Codex 会话"
        painter.drawText(QPoint(int(text_x), int(57)), sub)

        # Progress bar.
        bar = QRectF(text_x, 65, w - 22 - text_x, 6)
        painter.setPen(Qt.NoPen)
        painter.setBrush(QColor("#E7E9ED"))
        painter.drawRoundedRect(bar, 3, 3)
        if window and tokens:
            frac = max(0.0, min(1.0, tokens / window))
            fill = QRectF(bar.x(), bar.y(), max(6.0, bar.width() * frac), bar.height())
            painter.setBrush(color)
            painter.drawRoundedRect(fill, 3, 3)
        threshold = usage.get("threshold") if ok else None
        if window and threshold:
            frac = max(0.0, min(1.0, float(threshold) / window))
            tx = bar.x() + bar.width() * frac
            painter.setPen(QPen(QColor(theme.ORANGE), 1.2))
            painter.drawLine(QPoint(int(tx), 62), QPoint(int(tx), 74))
        painter.end()
