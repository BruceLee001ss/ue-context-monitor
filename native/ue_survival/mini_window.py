"""Always-on-top native Mini pill with hover details (no Tk, no WebView)."""
from __future__ import annotations

from typing import Any

from PySide6.QtCore import (
    QAbstractAnimation,
    QEasingCurve,
    QPoint,
    QPointF,
    QRectF,
    QSettings,
    Qt,
    QVariantAnimation,
    Signal,
)
from PySide6.QtGui import (
    QBrush,
    QColor,
    QCursor,
    QFont,
    QLinearGradient,
    QPainter,
    QPainterPath,
    QPen,
    QPixmap,
)
from PySide6.QtWidgets import QApplication, QMenu, QWidget

from . import theme
from .paths import APP_ID, ORG_NAME, asset
from .theme import format_duration_ms, format_int


class MiniWindow(QWidget):
    open_requested = Signal()

    WIDTH = 408
    COLLAPSED_H = 96
    EXPANDED_H = 244
    ANIM_MS = 170
    BAR_HEIGHT = 83
    FOLD_Y = 89.0

    def __init__(self) -> None:
        super().__init__(None)
        self.setWindowTitle("UE 续航 悬浮条")
        self.setWindowFlags(Qt.FramelessWindowHint | Qt.WindowStaysOnTopHint | Qt.Tool)
        self.setAttribute(Qt.WA_TranslucentBackground, True)
        self.setAttribute(Qt.WA_ShowWithoutActivating, True)
        self.setFixedWidth(self.WIDTH)
        self.resize(self.WIDTH, self.COLLAPSED_H)
        self.setCursor(Qt.PointingHandCursor)
        self._settings = QSettings(ORG_NAME, APP_ID)
        self._status: dict[str, Any] = {}
        self._drag_origin: QPoint | None = None
        self._window_origin: QPoint | None = None
        self._dragged = False
        self._placed = False
        self._hover = False
        self._expanded = False
        self._panel_above = False
        self._base_pos = QPoint(0, 0)
        self._anim = QVariantAnimation(self)
        self._anim.setDuration(self.ANIM_MS)
        self._anim.setEasingCurve(QEasingCurve.OutCubic)
        self._anim.valueChanged.connect(self._on_anim_value)
        self._anim_start = (0.0, 0.0, 0.0)
        self._anim_end = (0.0, 0.0, 0.0)
        # Use the 1024px source rather than the old 128px asset. It is downsampled
        # for the current screen's DPR on every paint, which keeps it sharp at 150%.
        self._icon_source = QPixmap(str(asset("icon.png")))
        if self._icon_source.isNull():
            self._icon_source = QPixmap(str(asset("icon-256.png")))
        self._icon = QPixmap()
        self._icon_dpr = 0.0

    def update_status(self, status: dict[str, Any]) -> None:
        self._status = status or {}
        self.update()

    # -- placement and expansion -----------------------------------------
    def _screen_geometry_for(self, point: QPoint):
        screen = QApplication.screenAt(point)
        if screen is None:
            screen = QApplication.primaryScreen()
        return screen.availableGeometry() if screen is not None else None

    def _clamp_base(self, point: QPoint) -> QPoint:
        geo = self._screen_geometry_for(point + QPoint(self.WIDTH // 2, self.COLLAPSED_H // 2))
        if geo is None:
            return point
        x = max(geo.left(), min(point.x(), geo.right() - self.WIDTH + 1))
        y = max(geo.top(), min(point.y(), geo.bottom() - self.COLLAPSED_H + 1))
        return QPoint(x, y)

    def _clamp_window(self, point: QPoint, height: int) -> QPoint:
        geo = self._screen_geometry_for(point + QPoint(self.WIDTH // 2, height // 2))
        if geo is None:
            return point
        x = max(geo.left(), min(point.x(), geo.right() - self.WIDTH + 1))
        y = max(geo.top(), min(point.y(), geo.bottom() - height + 1))
        return QPoint(x, y)

    def _default_base(self) -> QPoint:
        screen = QApplication.primaryScreen()
        geo = screen.availableGeometry() if screen is not None else None
        if geo is None:
            return QPoint(0, 0)
        # Leave room for the dropdown so the pill itself can stay put on hover.
        return QPoint(geo.right() - self.WIDTH - 24, geo.bottom() - self.EXPANDED_H - 24)

    def showEvent(self, event) -> None:
        super().showEvent(event)
        self._anim.stop()
        self._hover = False
        self._expanded = False
        if not self._placed:
            self._placed = True
            saved = self._settings.value("miniPos", None)
            self._base_pos = self._clamp_base(saved if isinstance(saved, QPoint) else self._default_base())
        self.setGeometry(self._base_pos.x(), self._base_pos.y(), self.WIDTH, self.COLLAPSED_H)
        # If the pointer already happens to sit on the pill when it is shown,
        # Qt may not send another Enter event; mirror the hover state ourselves.
        self._hover = self.rect().contains(self.mapFromGlobal(QCursor.pos()))
        if self._hover:
            self._set_expanded(True, animate=False)
        self.update()

    def hideEvent(self, event) -> None:
        self._anim.stop()
        super().hideEvent(event)

    def _target_geometry(self, expanded: bool) -> tuple[QPoint, int, int]:
        base = self._base_pos
        if not expanded:
            return base, self.WIDTH, self.COLLAPSED_H
        extra = self.EXPANDED_H - self.COLLAPSED_H
        geo = self._screen_geometry_for(base + QPoint(self.WIDTH // 2, self.COLLAPSED_H // 2))
        if geo is None:
            self._panel_above = False
            return base, self.WIDTH, self.EXPANDED_H
        space_below = geo.bottom() - base.y() + 1
        space_above = base.y() - geo.top()
        # Preferred: pull the details down from the fixed pill. If the pill is
        # parked at the bottom edge, keep it fixed and open the same attached
        # sheet upward as a fallback instead of pushing it off-screen.
        if space_below >= self.EXPANDED_H:
            self._panel_above = False
            return base, self.WIDTH, self.EXPANDED_H
        if space_above >= extra:
            self._panel_above = True
            return QPoint(base.x(), base.y() - extra), self.WIDTH, self.EXPANDED_H
        self._panel_above = space_above > space_below
        if self._panel_above:
            y = max(geo.top(), base.y() - extra)
        else:
            y = min(base.y(), geo.bottom() - self.EXPANDED_H + 1)
        x = max(geo.left(), min(base.x(), geo.right() - self.WIDTH + 1))
        return QPoint(x, y), self.WIDTH, self.EXPANDED_H

    def _animate_to(self, target: QPoint, height: int) -> None:
        if self.pos() == target and self.height() == height:
            self._anim.stop()
            return
        self._anim.stop()
        self._anim_start = (float(self.x()), float(self.y()), float(self.height()))
        self._anim_end = (float(target.x()), float(target.y()), float(height))
        self._anim.setStartValue(0.0)
        self._anim.setEndValue(1.0)
        self._anim.start()

    def _set_expanded(self, expanded: bool, *, animate: bool = True, force: bool = False) -> None:
        expanded = bool(expanded)
        if not force and expanded == self._expanded:
            return
        was_above = self._expanded and self._panel_above
        self._expanded = expanded
        target, _width, height = self._target_geometry(expanded)
        # Growing upward moves the window's top edge; use the above layout
        # without easing, and keep the usual smooth dropdown when growing down.
        animate_this = animate and not was_above and not (expanded and self._panel_above)
        if animate_this:
            self._animate_to(target, height)
        else:
            self._anim.stop()
            self.setGeometry(target.x(), target.y(), self.WIDTH, height)
        if not expanded:
            self._panel_above = False
        self.update()

    def _finish_animation(self) -> None:
        if self._anim.state() == QAbstractAnimation.Stopped:
            return
        self._anim.stop()
        target, _width, height = self._target_geometry(self._expanded)
        self.setGeometry(target.x(), target.y(), self.WIDTH, height)

    def _on_anim_value(self, value) -> None:
        try:
            t = max(0.0, min(1.0, float(value)))
        except (TypeError, ValueError):
            return
        sx, sy, sh = self._anim_start
        ex, ey, eh = self._anim_end
        self.setGeometry(
            int(round(sx + (ex - sx) * t)),
            int(round(sy + (ey - sy) * t)),
            self.WIDTH,
            max(self.COLLAPSED_H, int(round(sh + (eh - sh) * t))),
        )

    def _save_position(self) -> None:
        self._settings.setValue("miniPos", self._base_pos)

    # -- interaction -----------------------------------------------------
    def enterEvent(self, event) -> None:
        self._hover = True
        if self._drag_origin is None:
            self._set_expanded(True)
        super().enterEvent(event)

    def leaveEvent(self, event) -> None:
        self._hover = False
        if self._drag_origin is None:
            self._set_expanded(False)
        super().leaveEvent(event)

    def mousePressEvent(self, event) -> None:
        if event.button() == Qt.LeftButton:
            self._finish_animation()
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
                target = self._window_origin + delta
                self.move(self._clamp_window(target, self.height()))
            event.accept()

    def mouseReleaseEvent(self, event) -> None:
        if event.button() != Qt.LeftButton:
            return
        was_dragged = self._dragged
        self._drag_origin = None
        self._window_origin = None
        self._dragged = False
        if was_dragged:
            extra = self.EXPANDED_H - self.COLLAPSED_H
            base = self.pos() + QPoint(0, extra) if self._expanded and self._panel_above else self.pos()
            self._base_pos = self._clamp_base(base)
            self._hover = self.rect().contains(event.position().toPoint())
            self._set_expanded(self._hover, force=True)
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

    # -- rendering -------------------------------------------------------
    def _ensure_icon(self) -> None:
        if self._icon_source.isNull():
            return
        screen = self.screen() or QApplication.primaryScreen()
        dpr = max(1.0, float(screen.devicePixelRatio())) if screen is not None else 1.0
        pixels = max(2, int(round(40 * dpr)))
        if self._icon.isNull() or abs(dpr - self._icon_dpr) > 0.01 or self._icon.width() != pixels:
            scaled = self._icon_source.scaled(pixels, pixels, Qt.KeepAspectRatio, Qt.SmoothTransformation)
            scaled.setDevicePixelRatio(dpr)
            self._icon = scaled
            self._icon_dpr = dpr

    def paintEvent(self, _event) -> None:
        painter = QPainter(self)
        painter.setRenderHint(QPainter.Antialiasing, True)
        painter.setRenderHint(QPainter.SmoothPixmapTransform, True)
        w, h = self.width(), self.height()
        expanded = bool(self._expanded)
        above = expanded and self._panel_above
        extra = self.EXPANDED_H - self.COLLAPSED_H
        card = QRectF(8, 6, w - 16, h - 13)
        radius = 20.0

        # Soft fake shadow (keeps the translucent window light and dependency-free).
        painter.setPen(Qt.NoPen)
        shadows = ((6, 8, 5), (4, 12, 4), (2, 18, 3)) if expanded else ((5, 9, 4), (3, 14, 3), (1, 22, 2))
        for spread, alpha, dy in shadows:
            shadow = card.adjusted(-spread, -spread + dy, spread, spread + dy)
            painter.setBrush(QColor(0, 0, 0, alpha))
            painter.drawRoundedRect(shadow, radius + spread, radius + spread)

        # One shared card. The pill stays at the top and the dropdown surface is
        # painted below it, inside the same border and rounded corners.
        painter.setBrush(QColor("#FFFFFF"))
        painter.setPen(Qt.NoPen)
        painter.drawRoundedRect(card, radius, radius)
        bar_shift = 0.0
        region_top = self.FOLD_Y
        fold_y = self.FOLD_Y
        if expanded:
            clip = QPainterPath()
            clip.addRoundedRect(card, radius, radius)
            painter.save()
            painter.setClipPath(clip)
            if above:
                # Bottom-edge fallback: the pill stays fixed at the bottom and
                # the same attached sheet opens above it.
                fold_y = card.bottom() - self.BAR_HEIGHT
                region_top = card.top()
                painter.fillRect(
                    QRectF(card.left(), card.top(), card.width(), max(0.0, fold_y - card.top())),
                    QColor("#F5F7FB"),
                )
                fold_shadow = QLinearGradient(0.0, fold_y - 11.0, 0.0, fold_y)
                fold_shadow.setColorAt(0.0, QColor(26, 39, 61, 0))
                fold_shadow.setColorAt(1.0, QColor(26, 39, 61, 22))
                painter.fillRect(QRectF(card.left(), fold_y - 11.0, card.width(), 11.0), QBrush(fold_shadow))
                bar_shift = float(extra)
            else:
                painter.fillRect(
                    QRectF(card.left(), fold_y, card.width(), max(0.0, card.bottom() - fold_y)),
                    QColor("#F5F7FB"),
                )
                fold_shadow = QLinearGradient(0.0, fold_y, 0.0, fold_y + 11.0)
                fold_shadow.setColorAt(0.0, QColor(26, 39, 61, 24))
                fold_shadow.setColorAt(1.0, QColor(26, 39, 61, 0))
                painter.fillRect(QRectF(card.left(), fold_y, card.width(), 11.0), QBrush(fold_shadow))
            painter.restore()

        border = QColor("#C3D5F1") if self._hover else QColor("#DFE3EA")
        painter.setBrush(Qt.NoBrush)
        painter.setPen(QPen(border, 1))
        painter.drawRoundedRect(card, radius, radius)
        if expanded:
            # Inset hairline at the fold; it separates without splitting the card.
            painter.setPen(QPen(QColor("#CDD6E3"), 1))
            painter.drawLine(QPointF(card.left() + 16.0, fold_y), QPointF(card.right() - 16.0, fold_y))

        # Top pill content. It is translated in the bottom-edge fallback so the
        # pill can remain pinned while the window grows upward.
        painter.save()
        painter.translate(0.0, bar_shift)

        status = self._status or {}
        ok = bool(status.get("ok"))
        usage = status.get("usage") or {}
        session = status.get("session") or {}
        compaction = status.get("compaction") or {}
        tools = status.get("tools") or {}
        timing = status.get("timing") or {}
        mcp = status.get("mcp") or {}
        tokens = int(usage.get("tokens") or 0) if ok else None
        window = int(usage.get("window") or 0) if ok else 0
        pct = float(usage.get("usedPct") or 0) if ok else None
        color = QColor(theme.level_color(usage.get("level") if ok else "neutral"))
        icon_x, icon_y = 20.0, 22.0
        self._ensure_icon()
        if not self._icon.isNull():
            painter.drawPixmap(QPointF(icon_x, icon_y), self._icon)

        text_x = 72.0
        font = QFont(self.font())
        font.setPixelSize(22)
        font.setWeight(QFont.Bold)
        painter.setFont(font)
        painter.setPen(QColor(theme.INK))
        tokens_text = format_int(tokens) if tokens is not None else "—"
        painter.drawText(QPointF(text_x, 42.0), tokens_text)
        tokens_width = painter.fontMetrics().horizontalAdvance(tokens_text)
        small = QFont(self.font())
        small.setPixelSize(10)
        small.setWeight(QFont.Medium)
        painter.setFont(small)
        painter.setPen(QColor(theme.FAINT))
        if window:
            painter.drawText(QPointF(text_x + tokens_width + 7, 41.0), f"/ {format_int(window)}")

        # Right-hand percentage.
        pct_font = QFont(self.font())
        pct_font.setPixelSize(24)
        pct_font.setWeight(QFont.Bold)
        painter.setFont(pct_font)
        right_x = w - 22.0
        pct_text = f"{pct:.1f}%" if pct is not None else "—"
        metrics = painter.fontMetrics()
        painter.setPen(color if ok else QColor(theme.FAINT))
        painter.drawText(QPointF(right_x - metrics.horizontalAdvance(pct_text), 43.0), pct_text)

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
        painter.drawText(QPointF(text_x, 57.0), sub)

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
            painter.drawLine(QPointF(tx, 62), QPointF(tx, 74))

        # The hint stays on the fixed pill; the dropdown gets its own header.
        hint = "点击恢复主窗口" if expanded else "悬停看详情"
        painter.setFont(small)
        painter.setPen(QColor(theme.FAINT))
        metrics = painter.fontMetrics()
        if expanded:
            painter.drawText(QPointF(w - 22.0 - metrics.horizontalAdvance(hint), 84.0), hint)
        else:
            chevron_x = w - 26.0
            text_right = chevron_x - 8.0
            painter.drawText(QPointF(text_right - metrics.horizontalAdvance(hint), 84.0), hint)
            chevron = QPen(QColor(theme.FAINT), 1.3)
            chevron.setCapStyle(Qt.RoundCap)
            chevron.setJoinStyle(Qt.RoundJoin)
            painter.setPen(chevron)
            painter.drawLine(QPointF(chevron_x - 3.5, 80.0), QPointF(chevron_x, 83.5))
            painter.drawLine(QPointF(chevron_x, 83.5), QPointF(chevron_x + 3.5, 80.0))
        painter.restore()

        if expanded:
            # The attached details sheet shares the outer card, but its tinted
            # surface, inset hairline and fold shadow make it read as a pulled
            # down menu rather than a continuation of the token summary.
            header_font = QFont(self.font())
            header_font.setPixelSize(10)
            header_font.setWeight(QFont.DemiBold)
            painter.setPen(Qt.NoPen)
            painter.setBrush(QColor(theme.BLUE))
            painter.drawEllipse(QRectF(20.0, region_top + 16.0, 5.0, 5.0))
            painter.setFont(header_font)
            painter.setPen(QColor(theme.SECONDARY))
            painter.drawText(QPointF(31.0, region_top + 22.0), "会话详情")

            until = usage.get("untilThreshold") if ok else None
            count = compaction.get("count") if ok else None
            tool_count = tools.get("count") if tools.get("count") is not None else session.get("toolCalls")
            ttft = timing.get("lastTtftMs") if ok else None
            if not ok:
                threshold = None
                count = None
                tool_count = None
            threshold_text = format_int(threshold) if threshold not in (None, 0, "") else "未设置"
            until_text = format_int(until) if threshold not in (None, 0, "") and until is not None else "—"
            comp_text = f"{format_int(count)} 次" if count is not None else "—"
            tools_text = f"{format_int(tool_count)} 次" if tool_count is not None else "—"
            ttft_text = format_duration_ms(ttft) if ttft is not None else "—"
            mcp_name = str(mcp.get("name") or "EngineWire")
            if mcp.get("checking"):
                mcp_text = f"{mcp_name} 检测中…"
            elif mcp.get("online"):
                latency = mcp.get("latencyMs")
                mcp_text = f"{mcp_name} 在线" + (f" · {int(latency)} ms" if latency is not None else "")
            else:
                mcp_text = f"{mcp_name} 未连接"
            details = (
                (("自动压缩线", threshold_text), ("距压缩线", until_text)),
                (("自动压缩", comp_text), ("工具调用", tools_text)),
                (("UE 工具", mcp_text), ("首 token", ttft_text)),
            )
            label_font = QFont(self.font())
            label_font.setPixelSize(10)
            label_font.setWeight(QFont.Medium)
            value_font = QFont(self.font())
            value_font.setPixelSize(12)
            value_font.setWeight(QFont.DemiBold)
            for row, pairs in enumerate(details):
                label_y = region_top + 46.0 + row * 35.0
                value_y = region_top + 64.0 + row * 35.0
                for column, (label_text, value_text) in enumerate(pairs):
                    x = 22.0 if column == 0 else (w / 2.0 + 4.0)
                    painter.setFont(label_font)
                    painter.setPen(QColor(theme.FAINT))
                    painter.drawText(QPointF(x, label_y), label_text)
                    painter.setFont(value_font)
                    painter.setPen(QColor(theme.INK))
                    # Clip each value to its own column so long tool names cannot collide.
                    column_width = (w / 2.0 - 26.0) if column == 0 else (w - 22.0 - x)
                    value_metrics = painter.fontMetrics()
                    clipped = value_metrics.elidedText(value_text, Qt.ElideRight, int(column_width))
                    painter.drawText(QPointF(x, value_y), clipped)
        painter.end()
