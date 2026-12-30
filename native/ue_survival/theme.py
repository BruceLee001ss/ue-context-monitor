"""Native Qt design tokens, palette and global stylesheet (Apple-like light)."""
from __future__ import annotations

import platform

from PySide6.QtCore import QByteArray, QRectF, Qt
from PySide6.QtGui import QColor, QFont, QFontDatabase, QIcon, QPainter, QPixmap
from PySide6.QtSvg import QSvgRenderer
from PySide6.QtWidgets import QApplication

WINDOW = "#F5F5F7"
SIDEBAR = "#ECECEF"
CARD = "#FFFFFF"
INK = "#1D1D1F"
SECONDARY = "#6E6E73"
FAINT = "#8E8E93"
LINE = "#E3E5EA"
BLUE = "#007AFF"
GREEN = "#34C759"
ORANGE = "#FF9F0A"
RED = "#FF3B30"
TEAL = "#30B0C7"
PURPLE = "#AF52DE"

LEVEL_COLORS = {
    "ok": GREEN,
    "warn": ORANGE,
    "danger": RED,
    "critical": RED,
}

GROUP_COLORS = {
    "instructions": BLUE,
    "toolOutput": TEAL,
    "toolCall": PURPLE,
    "dialogue": GREEN,
    "image": ORANGE,
}


def platform_font() -> str:
    system = platform.system()
    if system == "Windows":
        families = ["Segoe UI Variable Display", "Segoe UI", "Microsoft YaHei UI"]
    elif system == "Darwin":
        families = ["SF Pro Display", "Helvetica Neue", "PingFang SC"]
    else:
        families = ["Noto Sans", "Cantarell", "DejaVu Sans"]
    available = set(QFontDatabase.families())
    for name in families:
        if name in available:
            return name
    return QApplication.font().family()


STYLE = f"""
* {{ outline: 0; }}
QWidget {{
    color: {INK};
    font-size: 13px;
}}
QMainWindow, QDialog {{ background: {WINDOW}; }}
QWidget#contentRoot {{ background: {WINDOW}; }}
QFrame#sidebar {{ background: {SIDEBAR}; border: 0; }}
QFrame#sidebarRule {{ background: #D9DCE3; border: 0; max-height: 1px; }}
QFrame#card {{
    background: {CARD};
    border: 1px solid {LINE};
    border-radius: 18px;
}}
QFrame#insetCard {{
    background: #F7F8FA;
    border: 1px solid #ECEEF2;
    border-radius: 12px;
}}
QLabel {{ background: transparent; }}
QLabel#brand {{ font-size: 23px; font-weight: 800; }}
QLabel#version {{ color: {FAINT}; font-size: 10px; font-weight: 600; }}
QLabel#pageTitle {{ font-size: 28px; font-weight: 800; }}
QLabel#pageSub {{ color: {SECONDARY}; font-size: 12px; }}
QLabel#sectionTitle {{ font-size: 15px; font-weight: 700; }}
QLabel#sectionSub {{ color: {SECONDARY}; font-size: 11px; }}
QLabel#heroNumber {{ font-size: 60px; font-weight: 800; }}
QLabel#heroUnit {{ color: {SECONDARY}; font-size: 13px; }}
QLabel#heroPct {{ font-size: 42px; font-weight: 800; }}
QLabel#heroPctSub {{ color: {SECONDARY}; font-size: 11px; }}
QLabel#metricValue {{ font-size: 23px; font-weight: 700; }}
QLabel#metricLabel {{ color: {SECONDARY}; font-size: 11px; }}
QLabel#metricNote {{ color: {FAINT}; font-size: 10px; }}
QLabel#muted {{ color: {SECONDARY}; }}
QLabel#faint {{ color: {FAINT}; font-size: 11px; }}
QLabel#projectPath {{ color: {SECONDARY}; font-size: 11px; }}
QLabel#toast {{
    background: #1F2937; color: #FFFFFF; border-radius: 9px;
    padding: 9px 16px; font-size: 12px; font-weight: 600;
}}
QLabel#emptyTitle {{ color: {SECONDARY}; font-size: 16px; font-weight: 600; }}
QPushButton#navBtn {{
    background: transparent; border: 0; border-radius: 9px;
    color: {SECONDARY}; text-align: left; padding: 9px 12px;
    font-size: 13px; font-weight: 600;
}}
QPushButton#navBtn:hover {{ background: #E3E4E9; color: {INK}; }}
QPushButton#navBtn:checked {{ background: #FFFFFF; color: {INK}; }}
QPushButton#primary {{
    background: {BLUE}; color: #FFFFFF; border: 0; border-radius: 10px;
    padding: 9px 18px; font-size: 12px; font-weight: 700;
}}
QPushButton#primary:hover {{ background: #0A6FE8; }}
QPushButton#primary:pressed {{ background: #005FCC; }}
QPushButton#primary:disabled {{ background: #9FC7FF; }}
QPushButton#secondary {{
    background: #FFFFFF; color: {INK}; border: 1px solid #D9DCE3;
    border-radius: 9px; padding: 8px 14px; font-size: 12px; font-weight: 600;
}}
QPushButton#secondary:hover {{ background: #F4F5F7; }}
QPushButton#secondary:disabled {{ color: {FAINT}; }}
QPushButton#dangerLink {{
    background: transparent; color: #B54B4B; border: 0;
    text-align: left; padding: 4px 0; font-size: 11px;
}}
QPushButton#dangerLink:hover {{ color: #8C2F2F; }}
QPushButton#link {{
    background: transparent; border: 0; color: {BLUE};
    padding: 2px 0; font-size: 11px; font-weight: 600; text-align: left;
}}
QPushButton#link:hover {{ color: #005FCC; }}
QToolButton#iconBtn {{
    background: transparent; border: 0; border-radius: 10px; padding: 6px;
}}
QToolButton#iconBtn:hover {{ background: #E8E9ED; }}
QToolButton#selector {{
    background: #FFFFFF; border: 1px solid #DFE2E8; border-radius: 10px;
    padding: 7px 11px; font-size: 12px; font-weight: 600; color: {INK};
}}
QToolButton#selector:hover {{ background: #F8F9FB; border-color: #C9CDD6; }}
QToolButton#selector::menu-indicator {{ image: none; width: 0; }}
QToolButton#chip {{
    background: #F3F4F6; border: 0; border-radius: 11px;
    padding: 5px 11px; color: {SECONDARY}; font-size: 11px; font-weight: 600;
}}
QToolButton#chip:hover {{ background: #E9EBEF; }}
QToolButton#chip[online="true"] {{ color: #1C7C44; background: #E9F7EF; }}
QMenu {{
    background: #FFFFFF; border: 1px solid #DFE2E8; border-radius: 10px;
    padding: 6px;
}}
QMenu::item {{
    padding: 8px 22px 8px 12px; border-radius: 7px; color: {INK}; font-size: 12px;
}}
QMenu::item:selected {{ background: #EFF1F5; }}
QMenu::item:disabled {{ color: {FAINT}; }}
QMenu::separator {{ height: 1px; background: #ECEEF2; margin: 5px 8px; }}
QScrollArea {{ border: 0; background: transparent; }}
QWidget#scrollViewport {{ background: transparent; }}
QScrollArea > QWidget > QWidget {{ background: transparent; }}
QScrollBar:vertical {{ width: 8px; background: transparent; margin: 2px; }}
QScrollBar::handle:vertical {{ background: #C6CAD2; border-radius: 4px; min-height: 30px; }}
QScrollBar::handle:vertical:hover {{ background: #AEB4BF; }}
QScrollBar::add-line:vertical, QScrollBar::sub-line:vertical {{ height: 0; }}
QScrollBar::add-page:vertical, QScrollBar::sub-page:vertical {{ background: transparent; }}
QScrollBar:horizontal {{ height: 0; }}
QSpinBox, QLineEdit {{
    background: #FFFFFF; border: 1px solid #D9DCE3; border-radius: 9px;
    padding: 7px 10px; selection-background-color: {BLUE};
}}
QSpinBox:focus, QLineEdit:focus {{ border-color: {BLUE}; }}
QCheckBox {{ spacing: 8px; color: {INK}; }}
QCheckBox::indicator {{ width: 16px; height: 16px; }}
QMessageBox, QInputDialog {{ background: {WINDOW}; }}
QToolTip {{
    background: #1F2937; color: #FFFFFF; border: 0;
    padding: 6px 9px; border-radius: 6px;
}}
"""


def apply_theme(app: QApplication) -> None:
    app.setStyle("Fusion")
    font = QFont(platform_font())
    font.setPixelSize(13)
    app.setFont(font)
    app.setStyleSheet(STYLE)


def level_color(level: str | None) -> str:
    return LEVEL_COLORS.get(str(level or "ok"), GREEN)


def format_int(value) -> str:
    try:
        return f"{int(value):,}"
    except (TypeError, ValueError):
        return "—"


def format_duration_ms(ms) -> str:
    try:
        total = max(0.0, float(ms) / 1000.0)
    except (TypeError, ValueError):
        return "—"
    if total < 1:
        return f"{total * 1000:.0f} ms"
    if total < 60:
        return f"{total:.1f} s"
    minutes = int(total // 60)
    seconds = int(total % 60)
    return f"{minutes} 分 {seconds} 秒"


def format_bytes(value) -> str:
    try:
        size = float(value)
    except (TypeError, ValueError):
        return "—"
    for unit in ("B", "KB", "MB", "GB"):
        if size < 1024 or unit == "GB":
            return f"{size:.0f} {unit}" if unit == "B" else f"{size:.1f} {unit}"
        size /= 1024
    return f"{size:.1f} GB"


_ICONS = {
    "home": '<path d="M3 10.5 12 3l9 7.5"/><path d="M5 9.5V21h14V9.5"/><path d="M9.5 21v-6h5v6"/>',
    "details": '<path d="M4 20V10"/><path d="M10 20V4"/><path d="M16 20v-8"/><path d="M22 20H2"/>',
    "settings": '<path d="M4 7h9"/><path d="M17 7h3"/><circle cx="15" cy="7" r="2.2"/><path d="M4 17h3"/><path d="M11 17h9"/><circle cx="9" cy="17" r="2.2"/>',
    "image": '<rect x="3" y="4" width="18" height="16" rx="3"/><circle cx="8.5" cy="9.5" r="1.5"/><path d="m4 17 5-5 4 4 3-3 4 4"/>',
    "chevron": '<path d="m6 9 6 6 6-6"/>',
    "mini": '<rect x="3" y="5" width="18" height="14" rx="3"/><path d="M7 15h10"/>',
    "refresh": '<path d="M20 11a8 8 0 0 0-14.5-3"/><path d="M4 4v4h4"/><path d="M4 13a8 8 0 0 0 14.5 3"/><path d="M20 20v-4h-4"/>',
    "handoff": '<path d="M12 3v12"/><path d="m7 10 5 5 5-5"/><path d="M4 19h16"/>',
    "copy": '<rect x="8" y="8" width="12" height="12" rx="2"/><path d="M16 8V6a2 2 0 0 0-2-2H6a2 2 0 0 0-2 2v8a2 2 0 0 0 2 2h2"/>',
    "folder": '<path d="M3 7a2 2 0 0 1 2-2h5l2 2h7a2 2 0 0 1 2 2v8a2 2 0 0 1-2 2H5a2 2 0 0 1-2-2z"/>',
    "bolt": '<path d="m13 2-8 12h6l-1 8 8-12h-6z"/>',
    "play": '<path d="m8 5 11 7-11 7z"/>',
}


def icon(name: str, color: str = SECONDARY, size: int = 18) -> QIcon:
    bold = name in ("handoff", "play", "copy", "folder", "bolt")
    width = 2.0 if not bold else 1.9
    body = _ICONS.get(name, _ICONS["home"])
    svg = (
        f'<svg xmlns="http://www.w3.org/2000/svg" width="24" height="24" viewBox="0 0 24 24" '
        f'fill="none" stroke="{color}" stroke-width="{width}" stroke-linecap="round" stroke-linejoin="round">'
        f"{body}</svg>"
    )
    renderer = QSvgRenderer(QByteArray(svg.encode("utf-8")))
    pixmap = QPixmap(size * 2, size * 2)
    pixmap.fill(Qt.transparent)
    pixmap.setDevicePixelRatio(2.0)
    painter = QPainter(pixmap)
    painter.setRenderHint(QPainter.Antialiasing, True)
    renderer.render(painter, QRectF(0, 0, size, size))
    painter.end()
    return QIcon(pixmap)


def app_icon() -> QIcon:
    from .paths import asset

    for name in ("icon.ico", "icon-256.png", "icon-128.png"):
        path = asset(name)
        if path.exists():
            return QIcon(str(path))
    return QIcon()
