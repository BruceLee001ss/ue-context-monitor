"""Native pages: overview, details and settings."""
from __future__ import annotations

from datetime import datetime
from typing import Any

from PySide6.QtCore import Qt, Signal
from PySide6.QtWidgets import (
    QCheckBox,
    QGridLayout,
    QHBoxLayout,
    QLabel,
    QPushButton,
    QSizePolicy,
    QSpinBox,
    QToolButton,
    QVBoxLayout,
    QWidget,
)

from . import theme
from .theme import format_bytes, format_duration_ms, format_int
from .widgets import (
    Card,
    CompositionBar,
    ScrollPage,
    Sparkline,
    ThresholdBar,
    clear_layout,
    hline,
    label,
    page_header,
    section_header,
    vline,
)


def _fmt_time(epoch, fmt: str = "%m-%d %H:%M") -> str:
    try:
        return datetime.fromtimestamp(float(epoch)).strftime(fmt)
    except (TypeError, ValueError, OSError, OverflowError):
        return "—"


def _icon_tile(icon_name: str, color: str, bg: str, size: int = 18) -> QLabel:
    tile = QLabel()
    tile.setFixedSize(34, 34)
    tile.setAlignment(Qt.AlignCenter)
    tile.setPixmap(theme.icon(icon_name, color, size).pixmap(size, size))
    tile.setStyleSheet(f"background: {bg}; border-radius: 9px; border: 0;")
    return tile


def _dot(color: str, size: int = 8) -> QLabel:
    dot = QLabel()
    dot.setFixedSize(size, size)
    dot.setStyleSheet(f"background: {color}; border-radius: {size // 2}px; border: 0;")
    return dot


def _fmt_eta(seconds: float | None) -> str:
    if seconds is None or seconds <= 0:
        return "—"
    if seconds < 60:
        return "不到 1 分钟"
    if seconds < 3600:
        return f"约 {max(1, round(seconds / 60))} 分钟"
    if seconds < 86400:
        return f"约 {seconds / 3600:.1f} 小时"
    return f"约 {seconds / 86400:.1f} 天"


def compute_burn(history, usage: dict[str, Any], compacted_at) -> float | None:
    """Same recent 15-minute burn estimate as the web dashboard."""
    if not isinstance(history, (list, tuple)) or len(history) < 2:
        return None
    if not isinstance(usage, dict) or usage.get("threshold") in (None, "", 0):
        return None
    try:
        end = float(history[-1][0])
    except (TypeError, ValueError, IndexError):
        return None
    try:
        cutoff = float(compacted_at) if compacted_at else 0.0
    except (TypeError, ValueError):
        cutoff = 0.0
    points: list[tuple[float, float]] = []
    for item in history:
        try:
            stamp, tokens = float(item[0]), float(item[1])
        except (TypeError, ValueError, IndexError):
            continue
        if stamp >= end - 900 and stamp > cutoff:
            points.append((stamp, tokens))
    if len(points) < 2:
        points = []
        for item in history:
            try:
                stamp, tokens = float(item[0]), float(item[1])
            except (TypeError, ValueError, IndexError):
                continue
            if stamp > cutoff:
                points.append((stamp, tokens))
        if len(points) < 2:
            if cutoff:
                return None
            try:
                points = [(float(p[0]), float(p[1])) for p in history[-2:]]
            except (TypeError, ValueError, IndexError):
                return None
    minutes = (points[-1][0] - points[0][0]) / 60.0
    if minutes <= 0:
        return None
    return (points[-1][1] - points[0][1]) / minutes


def _first_token_text(status: dict[str, Any]) -> str:
    timing = status.get("timing") or {}
    session = status.get("session") or {}
    ttft = timing.get("lastTtftMs")
    effort = session.get("reasoningEffort")
    if ttft is None:
        text = "首 token —"
    else:
        text = "首 token " + format_duration_ms(ttft)
    if effort:
        text += " · " + str(effort)
    return text


class OverviewPage(ScrollPage):
    open_details = Signal()
    compress_requested = Signal()
    mcp_check_requested = Signal()

    def __init__(self, parent: QWidget | None = None) -> None:
        super().__init__(parent)
        self._status: dict[str, Any] = {}
        self._burn: float | None = None
        self._build()

    def _build(self) -> None:
        # Page heading.
        head = QWidget()
        head_layout = QHBoxLayout(head)
        head_layout.setContentsMargins(0, 2, 0, 2)
        title_box = QVBoxLayout()
        title_box.setSpacing(4)
        title_box.addWidget(label("首页", "pageTitle"))
        self.sub_label = label("本会话", "pageSub")
        title_box.addWidget(self.sub_label)
        head_layout.addLayout(title_box)
        head_layout.addStretch(1)
        self.body.addWidget(head)

        # Hero card.
        hero = Card(margins=(26, 22, 26, 20), spacing=10)
        self.hero = hero
        hero.setSizePolicy(QSizePolicy.Expanding, QSizePolicy.Fixed)
        top = QHBoxLayout()
        top.setSpacing(8)
        top.addWidget(label("上下文续航", "sectionTitle"))
        top.addWidget(label("本会话", "sectionSub"))
        top.addStretch(1)
        self.first_token_pill = QLabel("首 token —")
        self.first_token_pill.setStyleSheet(
            "background: #F1F1F4; color: #4B4B50; border-radius: 10px; padding: 5px 11px;"
            " font-size: 11px; font-weight: 600;"
        )
        top.addWidget(self.first_token_pill)
        self.mcp_chip = QToolButton()
        self.mcp_chip.setObjectName("chip")
        self.mcp_chip.setCursor(Qt.PointingHandCursor)
        self.mcp_chip.setToolTip("点击重新检测 UE 工具连接")
        self.mcp_chip.clicked.connect(self.mcp_check_requested.emit)
        top.addWidget(self.mcp_chip)
        hero.body.addLayout(top)

        numbers = QHBoxLayout()
        numbers.setSpacing(10)
        self.tokens_label = label("—", "heroNumber")
        self.window_label = label("", "heroUnit")
        self.window_label.setContentsMargins(0, 0, 0, 10)
        numbers.addWidget(self.tokens_label, 0, Qt.AlignBottom)
        numbers.addWidget(self.window_label, 0, Qt.AlignBottom)
        numbers.addStretch(1)
        pct_box = QVBoxLayout()
        pct_box.setSpacing(0)
        self.pct_label = label("—", "heroPct")
        self.pct_label.setAlignment(Qt.AlignRight)
        pct_caption = label("上下文已用", "heroPctSub")
        pct_caption.setAlignment(Qt.AlignRight)
        pct_box.addWidget(self.pct_label)
        pct_box.addWidget(pct_caption)
        numbers.addLayout(pct_box)
        hero.body.addLayout(numbers)
        self.usage_bar = ThresholdBar()
        hero.body.addWidget(self.usage_bar)
        hero.body.addWidget(hline())
        metrics = QHBoxLayout()
        metrics.setSpacing(0)
        self.remaining_value, self.remaining_caption = self._metric(metrics, "—", "剩余 tokens")
        metrics.addWidget(vline())
        self.until_value, self.until_caption = self._metric(metrics, "—", "距自动压缩线")
        metrics.addWidget(vline())
        self.eta_value, self.eta_caption, self.eta_note = self._metric(metrics, "—", "预计到达压缩线", "—")
        hero.body.addLayout(metrics)
        self.body.addWidget(hero)

        # Lower row: image compression + trend chart.
        lower = QHBoxLayout()
        lower.setSpacing(16)
        self.image_card = Card(margins=(22, 20, 22, 18), spacing=10)
        self.image_card.setMinimumHeight(222)
        self.image_card.setSizePolicy(QSizePolicy.Expanding, QSizePolicy.Expanding)
        image_head = QHBoxLayout()
        image_head.setSpacing(10)
        image_head.addWidget(_icon_tile("image", theme.BLUE, "#EAF3FF"))
        image_title = QVBoxLayout()
        image_title.setSpacing(2)
        image_title.addWidget(label("图片压缩", "sectionTitle"))
        image_title.addWidget(label("1024px JPG · 原图不动", "sectionSub"))
        image_head.addLayout(image_title)
        image_head.addStretch(1)
        self.image_compress_btn = QPushButton("选择图片…")
        self.image_compress_btn.setObjectName("secondary")
        self.image_compress_btn.setCursor(Qt.PointingHandCursor)
        self.image_compress_btn.clicked.connect(self.compress_requested.emit)
        image_head.addWidget(self.image_compress_btn)
        self.image_card.body.addLayout(image_head)
        self.image_line = label("上下文内嵌图片 0 张 · 0 B", "muted")
        self.image_card.body.addWidget(self.image_line)
        self.image_hook = label("Hook 尚无记录", "faint")
        self.image_hook.setWordWrap(True)
        self.image_card.body.addWidget(self.image_hook)
        self.image_card.body.addStretch(1)
        self.image_hint = label("也可以把图片拖进窗口，或按 Ctrl+V 粘贴截图", "faint")
        self.image_card.body.addWidget(self.image_hint)
        lower.addWidget(self.image_card, 5)

        self.chart_card = Card(margins=(22, 18, 18, 14), spacing=8)
        self.chart_card.setMinimumHeight(222)
        self.chart_card.setSizePolicy(QSizePolicy.Expanding, QSizePolicy.Expanding)
        chart_head = QHBoxLayout()
        chart_title = QVBoxLayout()
        chart_title.setSpacing(2)
        chart_title.addWidget(label("上下文走势", "sectionTitle"))
        self.chart_sub = label("最近 0 个采样", "sectionSub")
        chart_title.addWidget(self.chart_sub)
        chart_head.addLayout(chart_title)
        chart_head.addStretch(1)
        details_btn = QPushButton("查看详情 ›")
        details_btn.setObjectName("link")
        details_btn.setCursor(Qt.PointingHandCursor)
        details_btn.clicked.connect(self.open_details.emit)
        chart_head.addWidget(details_btn, 0, Qt.AlignTop)
        self.chart_card.body.addLayout(chart_head)
        self.chart = Sparkline()
        self.chart_card.body.addWidget(self.chart, 1)
        self.burn_label = label("—", "faint")
        self.chart_card.body.addWidget(self.burn_label)
        lower.addWidget(self.chart_card, 7)
        # Let the lower cards take the remaining height instead of leaving an
        # empty strip below the page when the window is taller than the cards.
        self.body.addLayout(lower, 1)

    @staticmethod
    def _metric(layout: QHBoxLayout, value: str, caption: str, note: str | None = None):
        box = QWidget()
        v = QVBoxLayout(box)
        v.setContentsMargins(0, 0, 0, 0)
        v.setSpacing(3)
        value_label = label(value, "metricValue")
        caption_label = label(caption, "metricLabel")
        v.addWidget(value_label)
        v.addWidget(caption_label)
        note_label = None
        if note is not None:
            note_label = label(note, "metricNote", wrap=True)
            v.addWidget(note_label)
        layout.addWidget(box, 1)
        layout.addSpacing(20)
        return (value_label, caption_label, note_label) if note_label is not None else (value_label, caption_label)

    def _set_mcp_chip(self, mcp: dict[str, Any]) -> None:
        online = bool(mcp.get("online"))
        checking = bool(mcp.get("checking"))
        name = str(mcp.get("name") or "EngineWire")
        if checking:
            text = f"{name} 检测中…"
        elif online:
            latency = mcp.get("latencyMs")
            text = f"{name} 在线" + (f" · {int(latency)} ms" if latency is not None else "")
        else:
            text = f"{name} 未连接"
        self.mcp_chip.setText(text + " ▾")
        self.mcp_chip.setProperty("online", "true" if online and not checking else "false")
        self.mcp_chip.style().unpolish(self.mcp_chip)
        self.mcp_chip.style().polish(self.mcp_chip)
        self.mcp_chip.setEnabled(not checking)

    def update_status(self, status: dict[str, Any]) -> None:
        self._status = status or {}
        s = self._status
        usage = s.get("usage") or {}
        session = s.get("session") or {}
        compaction = s.get("compaction") or {}
        images = s.get("images") or {}
        mcp = s.get("mcp") or {}
        history = s.get("history") or []
        compaction_at = compaction.get("lastAt")
        level = usage.get("level") or "ok"

        if s.get("ok"):
            started = session.get("startedAt")
            if started:
                self.sub_label.setText(
                    f"本会话 · {_fmt_time(started, '%H:%M')} 开始"
                    + (f" · 已压缩 {format_int(compaction.get('count'))} 次" if compaction.get("count") else "")
                )
            else:
                self.sub_label.setText("本会话" + (f" · 已压缩 {format_int(compaction.get('count'))} 次" if compaction.get("count") else ""))
            self.tokens_label.setText(format_int(usage.get("tokens")))
            window = usage.get("window")
            self.window_label.setText(f"/ {format_int(window)} tokens")
            self.pct_label.setText(f"{float(usage.get('usedPct') or 0):.1f}%")
            self.pct_label.setStyleSheet(f"color: {theme.level_color(level)};")
            self.usage_bar.set_values(usage.get("tokens"), window, usage.get("threshold"), level)
        else:
            self.sub_label.setText("还没有可读取的会话")
            self.tokens_label.setText("—")
            self.window_label.setText("/ — tokens")
            self.pct_label.setText("—")
            self.pct_label.setStyleSheet("")
            self.usage_bar.set_values(0, 0, None, "ok")

        self.first_token_pill.setText(_first_token_text(s) if s.get("ok") else "首 token —")
        self._set_mcp_chip(mcp)
        threshold = usage.get("threshold")
        self.remaining_value.setText(format_int(usage.get("remainingTokens", usage.get("window", 0) - usage.get("tokens", 0))) if s.get("ok") and usage.get("window") else "—")
        self.until_value.setText(format_int(usage.get("untilThreshold")) if threshold is not None else "—")
        until = usage.get("untilThreshold")
        rate = compute_burn(history, usage, compaction_at)
        self._burn = rate
        if threshold is not None and until is not None and rate is not None and rate > 0:
            eta = _fmt_eta(float(until) / rate * 60.0)
            self.eta_value.setText(eta)
            self.eta_caption.setText("预计到达压缩线")
            self.eta_note.setText(f"按最近 5 分钟 {rate:+.0f} tokens/分钟 · 估算")
            self.burn_label.setText(f"最近 5 分钟 {rate:+.0f} tokens/分钟 · 约 {eta.replace('约 ', '')} 到阈值")
        elif threshold is None:
            self.eta_value.setText("未设阈值")
            self.eta_caption.setText("设置后显示预计时间")
            self.eta_note.setText("可在设置页配置自动压缩线")
            self.burn_label.setText("未设置自动压缩阈值")
        else:
            self.eta_value.setText("—")
            self.eta_caption.setText("预计到达压缩线")
            self.eta_note.setText("最近没有足够的增长数据")
            self.burn_label.setText("最近没有足够的增长采样")

        count = images.get("count") or 0
        self.image_line.setText(f"上下文内嵌图片 {format_int(count)} 张 · {format_bytes(images.get('bytes') or 0)}")
        ledger = images.get("ledger") or {}
        seen = int(ledger.get("seen") or 0)
        compressed = int(ledger.get("compressed") or 0)
        blocked = int(ledger.get("blocked") or 0)
        if seen:
            self.image_hook.setText(f"Hook 已记录 {seen} 次读图 · 压缩 {compressed} 次 · 拦截 {blocked} 次")
        else:
            self.image_hook.setText("Hook 尚无记录 · 重复读图时才会触发拦截统计")
        self.chart_sub.setText(f"最近 {len(history)} 个采样")
        self.chart.set_data(history, threshold, level, compaction_at)


class DetailsPage(ScrollPage):
    def __init__(self, parent: QWidget | None = None) -> None:
        super().__init__(parent)
        self._status: dict[str, Any] = {}
        self._build()

    def _build(self) -> None:
        self.body.addWidget(page_header("详情", "上下文构成、会话信息与检测结果"))

        comp_card = Card(margins=(24, 20, 24, 20), spacing=12)
        comp_card.body.addWidget(section_header("上下文构成", "按会话消息原文长度估算，非官方 token 归因；不含图片 base64、工具定义和内部状态元数据。"))
        self.comp_bar = CompositionBar()
        comp_card.body.addWidget(self.comp_bar)
        self.legend_layout = QVBoxLayout()
        self.legend_layout.setSpacing(9)
        comp_card.body.addLayout(self.legend_layout)
        self.comp_note = label("", "faint", wrap=True)
        comp_card.body.addWidget(self.comp_note)
        comp_card.body.addStretch(1)
        self.body.addWidget(comp_card, 1)

        stats_card = Card(margins=(24, 20, 24, 20), spacing=12)
        stats_card.body.addWidget(section_header("会话与工具"))
        grid = QGridLayout()
        grid.setHorizontalSpacing(26)
        grid.setVerticalSpacing(18)
        self.stat_labels: dict[str, QLabel] = {}
        items = [
            ("model", "模型"),
            ("effort", "Reasoning"),
            ("total_tokens", "会话总 tokens"),
            ("tools", "工具调用"),
            ("ttft", "首 token"),
            ("duration", "最后一轮耗时"),
            ("window", "上下文窗口"),
            ("session", "会话 ID"),
        ]
        for index, (key, caption) in enumerate(items):
            box = QWidget()
            layout = QVBoxLayout(box)
            layout.setContentsMargins(0, 0, 0, 0)
            layout.setSpacing(3)
            value_label = label("—", "metricValue")
            value_label.setSizePolicy(QSizePolicy.Preferred, QSizePolicy.Fixed)
            layout.addWidget(value_label)
            layout.addWidget(label(caption, "metricLabel"))
            self.stat_labels[key] = value_label
            grid.addWidget(box, index // 4, index % 4)
        for col in range(4):
            grid.setColumnStretch(col, 1)
        stats_card.body.addLayout(grid)
        stats_card.body.addStretch(1)
        self.body.addWidget(stats_card, 1)

        health_card = Card(margins=(24, 20, 24, 20), spacing=10)
        health_card.body.addWidget(section_header("警告与异常", "来自会话日志、工具连接和图片 Hooks。"))
        self.health_layout = QVBoxLayout()
        self.health_layout.setSpacing(6)
        health_card.body.addLayout(self.health_layout)
        health_card.body.addStretch(1)
        self.body.addWidget(health_card, 1)

        source_card = Card(margins=(24, 20, 24, 20), spacing=8)
        source_card.body.addWidget(section_header("数据源"))
        source_card.body.addWidget(label("本机 Codex 会话日志 · ~/.codex/sessions · ~/.codex/logs_2.sqlite", "muted", wrap=True))
        source_card.body.addWidget(label("所有数据只在本机读取和处理，不发送网络请求（UE MCP 健康检查仅访问本机 127.0.0.1）。", "faint", wrap=True))
        source_card.body.addStretch(1)
        self.body.addWidget(source_card, 1)

    def update_status(self, status: dict[str, Any]) -> None:
        self._status = status or {}
        s = self._status
        composition = s.get("composition") or {}
        groups = composition.get("groups") or []
        self.comp_bar.set_groups(groups)
        clear_layout(self.legend_layout)
        if not groups:
            self.legend_layout.addWidget(label("还没有可解析的会话内容。", "muted"))
        for group in groups:
            row = QWidget()
            h = QHBoxLayout(row)
            h.setContentsMargins(0, 0, 0, 0)
            h.setSpacing(9)
            color = theme.GROUP_COLORS.get(str(group.get("id") or ""), theme.FAINT)
            h.addWidget(_dot(color))
            h.addWidget(label(str(group.get("label") or "其他"), "muted"))
            h.addStretch(1)
            h.addWidget(label(f"{float(group.get('share') or 0):.1f}%", "sectionSub"))
            chars = group.get("chars")
            if chars:
                h.addWidget(label(f"{format_int(chars)} 字符", "faint"))
            self.legend_layout.addWidget(row)
        note = str(composition.get("note") or "")
        breakdown = composition.get("instructionBreakdown") or {}
        if breakdown:
            note += (
                f"\n指令类中：基础指令 {format_int(breakdown.get('baseInstructions'))} 字符"
                f" · 状态消息 {format_int(breakdown.get('developerMessages'))} 字符。"
            )
        self.comp_note.setText(note)
        session = s.get("session") or {}
        timing = s.get("timing") or {}
        tools = s.get("tools") or {}
        compaction = s.get("compaction") or {}
        usage = s.get("usage") or {}
        self.stat_labels["model"].setText(str(session.get("model") or "—"))
        self.stat_labels["effort"].setText(str(session.get("reasoningEffort") or "—"))
        self.stat_labels["total_tokens"].setText(format_int(usage.get("totalTokens", session.get("totalTokens"))))
        self.stat_labels["tools"].setText(format_int(tools.get("count")))
        self.stat_labels["ttft"].setText(format_duration_ms(timing.get("lastTtftMs")))
        self.stat_labels["duration"].setText(format_duration_ms(timing.get("lastDurationMs")))
        self.stat_labels["window"].setText(format_int(usage.get("window")))
        self.stat_labels["session"].setText(str(session.get("shortId") or "—"))
        if compaction.get("count"):
            self.stat_labels["total_tokens"].setToolTip(
                f"已压缩 {compaction.get('count')} 次 · "
                f"{format_int(compaction.get('lastBefore'))} → {format_int(compaction.get('lastAfter'))}"
            )
        clear_layout(self.health_layout)
        findings: list[tuple[str, str]] = []
        warnings = s.get("warnings") or []
        for item in warnings:
            text = self._item_text(item)
            if text:
                findings.append((text, "warn"))
        for item in s.get("recentErrors") or []:
            text = self._item_text(item)
            if text:
                findings.append((text, "danger"))
        if not s.get("ok") and s.get("message"):
            findings.append((str(s.get("message")), "warn"))
        if not findings:
            self.health_layout.addWidget(label("当前没有检测到警告或异常。", "muted"))
        for text, tone in findings[:12]:
            color = theme.ORANGE if tone == "warn" else theme.RED
            row = QWidget()
            h = QHBoxLayout(row)
            h.setContentsMargins(0, 0, 0, 0)
            h.setSpacing(9)
            h.addWidget(_dot(color, 7), 0, Qt.AlignTop)
            h.addWidget(label(text, "muted", wrap=True), 1)
            self.health_layout.addWidget(row)

    @staticmethod
    def _item_text(item: Any) -> str:
        if isinstance(item, str):
            return item
        if isinstance(item, dict):
            for key in ("text", "message", "title", "detail", "label"):
                if item.get(key):
                    return str(item[key])
        return ""


class SettingsPage(ScrollPage):
    threshold_requested = Signal(int)
    budget_requested = Signal(str)
    autostart_toggled = Signal(bool)

    def __init__(self, parent: QWidget | None = None) -> None:
        super().__init__(parent)
        self._status: dict[str, Any] = {}
        self._project = ""
        self._current_threshold: int | None = None
        self._build()

    def _build(self) -> None:
        self.body.addWidget(page_header("设置", "自动压缩阈值、EngineWire 预算与原生应用选项"))

        threshold_card = Card(margins=(24, 20, 24, 20), spacing=10)
        threshold_card.body.addWidget(section_header("自动压缩阈值", "只写当前项目的 .codex/config.toml，不修改全局配置。保存后新对话生效。"))
        self.threshold_source = label("—", "muted", wrap=True)
        threshold_card.body.addWidget(self.threshold_source)
        row = QHBoxLayout()
        row.setSpacing(10)
        self.threshold_spin = QSpinBox()
        self.threshold_spin.setRange(0, 1_000_000)
        self.threshold_spin.setSingleStep(1000)
        self.threshold_spin.setGroupSeparatorShown(True)
        self.threshold_spin.setSpecialValueText("未设置（0 = 删除项目阈值）")
        self.threshold_spin.setMinimumWidth(250)
        self.threshold_spin.setKeyboardTracking(False)
        row.addWidget(self.threshold_spin)
        self.apply_threshold_btn = QPushButton("保存阈值")
        self.apply_threshold_btn.setObjectName("primary")
        self.apply_threshold_btn.setCursor(Qt.PointingHandCursor)
        self.apply_threshold_btn.clicked.connect(lambda: self.threshold_requested.emit(int(self.threshold_spin.value())))
        row.addWidget(self.apply_threshold_btn)
        self.delete_threshold_btn = QPushButton("删除项目阈值")
        self.delete_threshold_btn.setObjectName("secondary")
        self.delete_threshold_btn.setCursor(Qt.PointingHandCursor)
        self.delete_threshold_btn.clicked.connect(lambda: self.threshold_requested.emit(0))
        row.addWidget(self.delete_threshold_btn)
        row.addStretch(1)
        threshold_card.body.addLayout(row)
        threshold_card.body.addWidget(label("0 = 删除项目阈值；数值过低会触发更早的自动压缩。", "faint", wrap=True))
        threshold_card.body.addStretch(1)
        self.body.addWidget(threshold_card, 1)

        budget_card = Card(margins=(24, 20, 24, 20), spacing=10)
        budget_card.body.addWidget(section_header("EngineWire 上下文预算", "限制 unreal gateway 的 search/list 返回量，减少无关输出灌入上下文。"))
        self.budget_state = label("—", "muted", wrap=True)
        budget_card.body.addWidget(self.budget_state)
        budget_row = QHBoxLayout()
        budget_row.setSpacing(10)
        self.apply_budget_btn = QPushButton("应用预算说明")
        self.apply_budget_btn.setObjectName("primary")
        self.apply_budget_btn.setCursor(Qt.PointingHandCursor)
        self.apply_budget_btn.clicked.connect(lambda: self.budget_requested.emit("apply"))
        budget_row.addWidget(self.apply_budget_btn)
        self.revert_budget_btn = QPushButton("撤销预算说明")
        self.revert_budget_btn.setObjectName("secondary")
        self.revert_budget_btn.setCursor(Qt.PointingHandCursor)
        self.revert_budget_btn.clicked.connect(lambda: self.budget_requested.emit("revert"))
        budget_row.addWidget(self.revert_budget_btn)
        budget_row.addStretch(1)
        budget_card.body.addLayout(budget_row)
        budget_card.body.addStretch(1)
        self.body.addWidget(budget_card, 1)

        app_card = Card(margins=(24, 20, 24, 20), spacing=10)
        app_card.body.addWidget(section_header("原生应用", "Qt Widgets 桌面界面，不使用 WebView。"))
        self.autostart_box = QCheckBox("开机自启（仅启动托盘，不弹出窗口）")
        self.autostart_box.toggled.connect(self.autostart_toggled.emit)
        app_card.body.addWidget(self.autostart_box)
        app_card.body.addWidget(label("全局快捷键 Ctrl+Alt+U：显示 / 聚焦 Mini 悬浮条。", "muted", wrap=True))
        app_card.body.addWidget(label("窗口位置、大小、上次项目与会话会自动记住。", "muted", wrap=True))
        app_card.body.addWidget(label("数据全部保存在本机；Codex 插件仍可单独使用。", "faint", wrap=True))
        self.version_label = label("", "faint")
        app_card.body.addWidget(self.version_label)
        app_card.body.addStretch(1)
        self.body.addWidget(app_card, 1)

    def set_autostart_enabled(self, enabled: bool) -> None:
        self.autostart_box.blockSignals(True)
        self.autostart_box.setChecked(bool(enabled))
        self.autostart_box.blockSignals(False)

    def update_status(self, status: dict[str, Any], project: str = "") -> None:
        self._status = status or {}
        s = self._status
        usage = s.get("usage") or {}
        threshold = usage.get("threshold")
        try:
            current = int(threshold) if threshold is not None else None
        except (TypeError, ValueError):
            current = None
        self._current_threshold = current
        self.threshold_source.setText(
            (str(usage.get("thresholdLabel") or "未设置项目阈值"))
            + (f" · {usage.get('thresholdDetail')}" if usage.get("thresholdDetail") else "")
        )
        if not self.threshold_spin.hasFocus():
            self.threshold_spin.setValue(current or 0)
        self.delete_threshold_btn.setEnabled(current is not None)
        budget = s.get("enginewireBudget") or {}
        supported = bool(budget.get("supported", True))
        applied = bool(budget.get("applied"))
        state = str(budget.get("state") or ("applied" if applied else "not_applied"))
        if not supported:
            self.budget_state.setText("当前项目没有找到可写入的 EngineWire 配置。")
            self.apply_budget_btn.setEnabled(False)
            self.revert_budget_btn.setEnabled(False)
        else:
            label_text = {
                "applied": "已应用：预算说明已写入项目配置。",
                "custom": "检测到自定义预算说明，UE 续航不会覆盖你的手写内容。",
                "reverted": "尚未应用预算说明。",
                "not_applied": "尚未应用预算说明。",
                "missing": "尚未找到项目配置，应用时会创建或定位配置。",
            }.get(state, f"状态：{state}")
            path = budget.get("configPath")
            self.budget_state.setText(label_text + (f"\n{path}" if path else ""))
            self.apply_budget_btn.setEnabled(state not in ("applied", "custom"))
            self.revert_budget_btn.setEnabled(state == "applied")
        self.version_label.setText(
            f"内核实 v{str(s.get('version') or '—')} · 原生界面 {__import__('ue_survival').__version__}"
        )
