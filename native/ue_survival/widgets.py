"""Reusable native Qt widgets for the UE 续航 dashboard."""
from __future__ import annotations

import math
from datetime import datetime
from typing import Iterable

from PySide6.QtCore import QPointF, QRectF, QSize, Qt, Signal
from PySide6.QtGui import QColor, QFont, QLinearGradient, QPainter, QPainterPath, QPen
from PySide6.QtWidgets import (
    QFrame,
    QHBoxLayout,
    QLabel,
    QPushButton,
    QScrollArea,
    QSizePolicy,
    QToolButton,
    QVBoxLayout,
    QWidget,
)

from . import theme
from .theme import format_int


def label(text: str = "", object_name: str | None = None, *, wrap: bool = False, selectable: bool = False) -> QLabel:
    widget = QLabel(text)
    if object_name:
        widget.setObjectName(object_name)
    widget.setWordWrap(wrap)
    if selectable:
        widget.setTextInteractionFlags(Qt.TextSelectableByMouse)
    return widget


def clear_layout(layout) -> None:
    while layout.count():
        item = layout.takeAt(0)
        widget = item.widget()
        child = item.layout()
        if widget is not None:
            widget.deleteLater()
        elif child is not None:
            clear_layout(child)


class Card(QFrame):
    def __init__(self, parent: QWidget | None = None, margins=(24, 22, 24, 22), spacing: int = 12) -> None:
        super().__init__(parent)
        self.setObjectName("card")
        self.body = QVBoxLayout(self)
        self.body.setContentsMargins(*margins)
        self.body.setSpacing(spacing)


def hline() -> QFrame:
    line = QFrame()
    line.setFixedHeight(1)
    line.setStyleSheet(f"background: {theme.LINE}; border: 0;")
    return line


def vline() -> QFrame:
    line = QFrame()
    line.setFixedWidth(1)
    line.setStyleSheet(f"background: {theme.LINE}; border: 0;")
    return line


class Pill(QLabel):
    TONES = {
        "ok": ("#E9F7EF", "#1C7C44"),
        "warn": ("#FFF4E1", "#A96505"),
        "danger": ("#FDECEC", "#B23A32"),
        "neutral": ("#F0F1F4", theme.SECONDARY),
        "blue": ("#EAF3FF", "#0064D1"),
    }

    def __init__(self, text: str = "", tone: str = "neutral", parent: QWidget | None = None) -> None:
        super().__init__(parent)
        self._tone = "neutral"
        self.setAlignment(Qt.AlignCenter)
        self.set_tone(tone)
        self.set_text(text)

    def set_tone(self, tone: str) -> None:
        tone = tone if tone in self.TONES else "neutral"
        if tone == self._tone:
            return
        self._tone = tone
        bg, fg = self.TONES[tone]
        self.setStyleSheet(
            f"background: {bg}; color: {fg}; border-radius: 10px; padding: 4px 9px;"
            " font-size: 11px; font-weight: 600;"
        )

    def set_text(self, text: str) -> None:
        self.setText(text)

    def set_state(self, text: str, tone: str) -> None:
        self.set_tone(tone)
        self.set_text(text)


class SelectorButton(QToolButton):
    def __init__(self, text: str = "选择…", parent: QWidget | None = None) -> None:
        super().__init__(parent)
        self.setObjectName("selector")
        self.setText(text + "  ▾")
        self.setPopupMode(QToolButton.InstantPopup)
        self.setToolButtonStyle(Qt.ToolButtonTextOnly)
        self.setCursor(Qt.PointingHandCursor)
        self.setSizePolicy(QSizePolicy.Maximum, QSizePolicy.Fixed)


class IconButton(QToolButton):
    def __init__(self, icon_name: str, tooltip: str = "", parent: QWidget | None = None) -> None:
        super().__init__(parent)
        self.setObjectName("iconBtn")
        self.setIcon(theme.icon(icon_name, theme.SECONDARY, 19))
        self.setIconSize(QSize(19, 19))
        self.setToolTip(tooltip)
        self.setCursor(Qt.PointingHandCursor)
        self.setFixedSize(34, 34)

    def set_icon_name(self, name: str, color: str = theme.SECONDARY) -> None:
        self.setIcon(theme.icon(name, color, 19))


class ScrollPage(QScrollArea):
    """A vertical, frameless scroll area with an inner layout for page content."""

    def __init__(self, parent: QWidget | None = None) -> None:
        super().__init__(parent)
        self.setWidgetResizable(True)
        self.setFrameShape(QFrame.NoFrame)
        self.setHorizontalScrollBarPolicy(Qt.ScrollBarAlwaysOff)
        # Do not put a stylesheet on the viewport: it cascades into every
        # descendant and would wipe the blue primary-button backgrounds.
        self.viewport().setObjectName("scrollViewport")
        self.inner = QWidget()
        self.inner.setObjectName("pageInner")
        self.body = QVBoxLayout(self.inner)
        self.body.setContentsMargins(2, 0, 10, 24)
        self.body.setSpacing(16)
        self.setWidget(self.inner)


def page_header(title: str, subtitle: str = "") -> QWidget:
    box = QWidget()
    layout = QHBoxLayout(box)
    layout.setContentsMargins(0, 2, 0, 2)
    layout.setSpacing(12)
    left = QVBoxLayout()
    left.setSpacing(4)
    left.addWidget(label(title, "pageTitle"))
    sub = label(subtitle, "pageSub")
    sub.setVisible(bool(subtitle))
    left.addWidget(sub)
    layout.addLayout(left)
    layout.addStretch(1)
    return box


def section_header(title: str, subtitle: str = "") -> QWidget:
    box = QWidget()
    layout = QVBoxLayout(box)
    layout.setContentsMargins(0, 0, 0, 0)
    layout.setSpacing(3)
    layout.addWidget(label(title, "sectionTitle"))
    if subtitle:
        layout.addWidget(label(subtitle, "sectionSub", wrap=True))
    return box


class ThresholdBar(QWidget):
    """Rounded usage bar with the amber auto-compaction threshold marker."""

    def __init__(self, parent: QWidget | None = None) -> None:
        super().__init__(parent)
        self._tokens = 0
        self._window = 0
        self._threshold = None
        self._level = "ok"
        self.setMinimumHeight(52)
        self.setSizePolicy(QSizePolicy.Expanding, QSizePolicy.Fixed)

    def set_values(self, tokens, window, threshold, level: str | None) -> None:
        self._tokens = float(tokens or 0)
        self._window = float(window or 0)
        self._threshold = float(threshold) if threshold not in (None, "", 0) else None
        self._level = level or "ok"
        self.update()

    def paintEvent(self, _event) -> None:
        painter = QPainter(self)
        painter.setRenderHint(QPainter.Antialiasing, True)
        w, h = self.width(), self.height()
        bar_y, bar_h = 30, 9
        pct = max(0.0, min(1.0, self._tokens / self._window)) if self._window > 0 else 0.0
        fill = QColor(theme.level_color(self._level))
        painter.setPen(Qt.NoPen)
        painter.setBrush(QColor("#E6E8EC"))
        painter.drawRoundedRect(QRectF(0, bar_y, w, bar_h), bar_h / 2, bar_h / 2)
        if pct > 0:
            painter.setBrush(fill)
            painter.drawRoundedRect(QRectF(0, bar_y, max(bar_h, w * pct), bar_h), bar_h / 2, bar_h / 2)
        if self._threshold is not None and self._window > 0:
            ratio = max(0.0, min(1.0, self._threshold / self._window))
            x = ratio * w
            painter.setPen(QPen(QColor(theme.ORANGE), 1.4))
            painter.drawLine(QPointF(x, 18), QPointF(x, bar_y + bar_h + 7))
            font = QFont(self.font())
            font.setPixelSize(10)
            font.setWeight(QFont.DemiBold)
            painter.setFont(font)
            painter.setPen(QColor("#A96505"))
            text = f"自动压缩线 {format_int(self._threshold)}"
            metrics = painter.fontMetrics()
            tw = metrics.horizontalAdvance(text)
            tx = max(0.0, min(w - tw, x - tw / 2))
            painter.drawText(QPointF(tx, 12), text)
        painter.end()


class Sparkline(QWidget):
    """Native painted token history, threshold line and compaction marker."""

    def __init__(self, parent: QWidget | None = None) -> None:
        super().__init__(parent)
        self._history: list[list[float]] = []
        self._threshold = None
        self._level = "ok"
        self._compacted_at = None
        self.setMinimumHeight(142)
        self.setSizePolicy(QSizePolicy.Expanding, QSizePolicy.Expanding)

    def set_data(self, history, threshold, level: str | None, compacted_at) -> None:
        data: list[list[float]] = []
        if isinstance(history, (list, tuple)):
            for item in history:
                try:
                    data.append([float(item[0]), float(item[1])])
                except (TypeError, ValueError, IndexError):
                    continue
        self._history = data
        try:
            self._threshold = float(threshold) if threshold not in (None, "", 0) else None
        except (TypeError, ValueError):
            self._threshold = None
        self._level = level or "ok"
        try:
            self._compacted_at = float(compacted_at) if compacted_at else None
        except (TypeError, ValueError):
            self._compacted_at = None
        self.update()

    def paintEvent(self, _event) -> None:
        painter = QPainter(self)
        painter.setRenderHint(QPainter.Antialiasing, True)
        w, h = self.width(), self.height()
        if len(self._history) < 2:
            font = QFont(self.font())
            font.setPixelSize(11)
            painter.setFont(font)
            painter.setPen(QColor(theme.FAINT))
            painter.drawText(self.rect(), Qt.AlignCenter, "还没有足够的 token 记录来画走势。")
            painter.end()
            return
        left, right, top, bottom = 2, 48, 10, 28
        plot_w = max(1.0, w - left - right)
        plot_h = max(1.0, h - top - bottom)
        history = self._history
        max_val = max([v for _t, v in history] + ([self._threshold] if self._threshold else [0]) + [1.0])
        ymax = max_val * 1.06
        bottom_y = top + plot_h

        def xy(index: int, value: float) -> QPointF:
            x = left + (index / (len(history) - 1)) * plot_w
            y = top + (1.0 - min(value, ymax) / ymax) * plot_h
            return QPointF(x, y)

        points = [xy(i, value) for i, (_t, value) in enumerate(history)]
        line_path = QPainterPath()
        line_path.moveTo(points[0])
        for i in range(len(points) - 1):
            p0 = points[i]
            p1 = points[i + 1]
            dx = (p1.x() - p0.x()) / 3.0
            line_path.cubicTo(QPointF(p0.x() + dx, p0.y()), QPointF(p1.x() - dx, p1.y()), p1)
        area = QPainterPath(line_path)
        area.lineTo(points[-1].x(), bottom_y)
        area.lineTo(points[0].x(), bottom_y)
        area.closeSubpath()
        color = QColor(theme.level_color(self._level))
        gradient = QLinearGradient(0, top, 0, bottom_y)
        fill_top = QColor(color)
        fill_top.setAlpha(68)
        fill_bottom = QColor(color)
        fill_bottom.setAlpha(0)
        gradient.setColorAt(0.0, fill_top)
        gradient.setColorAt(1.0, fill_bottom)
        painter.fillPath(area, gradient)
        pen = QPen(color, 1.8)
        painter.setPen(pen)
        painter.setBrush(Qt.NoBrush)
        painter.drawPath(line_path)

        tiny_font = QFont(self.font())
        tiny_font.setPixelSize(9)
        painter.setFont(tiny_font)
        metrics = painter.fontMetrics()
        # Threshold line.
        if self._threshold is not None and self._threshold <= ymax:
            ty = top + (1.0 - self._threshold / ymax) * plot_h
            painter.setPen(QPen(QColor(theme.ORANGE), 1, Qt.DashLine))
            painter.drawLine(QPointF(left, ty), QPointF(left + plot_w, ty))
            text = format_int(self._threshold)
            painter.setPen(QColor("#A96505"))
            painter.drawText(QPointF(left + plot_w + 5, ty + metrics.ascent() / 2 - 1), text)
        # Compaction marker.
        if self._compacted_at:
            comp_index = next((i for i, (t, _v) in enumerate(history) if t >= self._compacted_at), None)
            if comp_index is not None:
                cx = left + (comp_index / (len(history) - 1)) * plot_w
                painter.setPen(QPen(QColor(theme.ORANGE), 1, Qt.DotLine))
                painter.drawLine(QPointF(cx, top), QPointF(cx, bottom_y))
                label = "压缩"
                tw = metrics.horizontalAdvance(label)
                painter.setPen(QColor("#A96505"))
                painter.drawText(QPointF(max(left, min(left + plot_w - tw, cx - tw / 2)), top + 10), label)
        # Time labels (start / middle / end).
        painter.setPen(QColor(theme.FAINT))
        starts = [
            (0, history[0][0], Qt.AlignLeft),
            (len(history) // 2, history[len(history) // 2][0], Qt.AlignHCenter),
            (len(history) - 1, history[-1][0], Qt.AlignRight),
        ]
        for index, stamp, align in starts:
            try:
                text = datetime.fromtimestamp(stamp).strftime("%m-%d %H:%M")
            except (OverflowError, OSError, ValueError):
                continue
            x = left + (index / (len(history) - 1)) * plot_w
            tw = metrics.horizontalAdvance(text)
            if align == Qt.AlignLeft:
                tx = x
            elif align == Qt.AlignRight:
                tx = x - tw
            else:
                tx = x - tw / 2
            painter.drawText(QPointF(max(0, tx), h - 5), text)
        painter.end()


class CompositionBar(QWidget):
    def __init__(self, parent: QWidget | None = None) -> None:
        super().__init__(parent)
        self._groups: list[dict] = []
        self.setFixedHeight(12)
        self.setSizePolicy(QSizePolicy.Expanding, QSizePolicy.Fixed)

    def set_groups(self, groups: Iterable[dict]) -> None:
        self._groups = list(groups or [])
        self.update()

    def paintEvent(self, _event) -> None:
        painter = QPainter(self)
        painter.setRenderHint(QPainter.Antialiasing, True)
        w, h = self.width(), self.height()
        radius = h / 2.0
        clip = QPainterPath()
        clip.addRoundedRect(QRectF(0, 0, w, h), radius, radius)
        painter.setClipPath(clip)
        painter.fillRect(0, 0, w, h, QColor("#EEF0F3"))
        share_sum = sum(max(0.0, float(g.get("share") or 0)) for g in self._groups)
        if share_sum <= 0:
            painter.end()
            return
        x = 0.0
        for group in self._groups:
            share = max(0.0, float(group.get("share") or 0)) / share_sum
            color = theme.GROUP_COLORS.get(str(group.get("id") or ""), theme.FAINT)
            width = w * share
            painter.fillRect(QRectF(x, 0, width + 0.5, h), QColor(color))
            x += width
        painter.end()


def metric_column(value: str, caption: str = "", note: str = "") -> QWidget:
    box = QWidget()
    layout = QVBoxLayout(box)
    layout.setContentsMargins(0, 0, 0, 0)
    layout.setSpacing(3)
    layout.addWidget(label(value, "metricValue"))
    if caption:
        layout.addWidget(label(caption, "metricLabel"))
    if note:
        layout.addWidget(label(note, "metricNote", wrap=True))
    return box


def make_selector(text: str = "选择…", icon_name: str | None = None, color: str = theme.INK) -> SelectorButton:
    button = SelectorButton(text)
    if icon_name:
        button.setIcon(theme.icon(icon_name, color, 17))
        button.setIconSize(QSize(17, 17))
    return button


def clickable_label_widget(text: str = "", object_name: str = "card") -> QLabel:
    widget = label(text, object_name)
    widget.setCursor(Qt.PointingHandCursor)
    return widget
