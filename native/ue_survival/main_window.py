"""Native main window and application orchestration."""
from __future__ import annotations

import base64
import hashlib
import sys
from datetime import datetime
from pathlib import Path
from typing import Any

from PySide6.QtCore import QByteArray, QBuffer, QEvent, QIODevice, QSettings, QSize, Qt, QTimer, QUrl
from PySide6.QtGui import QAction, QDesktopServices, QGuiApplication, QKeySequence
from PySide6.QtWidgets import (
    QApplication,
    QFileDialog,
    QFrame,
    QHBoxLayout,
    QLabel,
    QMainWindow,
    QMenu,
    QMessageBox,
    QPushButton,
    QStackedWidget,
    QVBoxLayout,
    QWidget,
)

from . import __version__, backend, theme
from .backend import BackendRunner
from .dialogs import InfoDialog
from .mini_window import MiniWindow
from .pages import DetailsPage, OverviewPage, SettingsPage
from .paths import APP_ID, ORG_NAME
from .shell import AutostartManager, HotkeyListener, TrayController
from .widgets import IconButton, SelectorButton, label


class MainWindow(QMainWindow):
    def __init__(self, start_minimized: bool = False) -> None:
        super().__init__()
        self._start_minimized = start_minimized
        self.settings = QSettings(ORG_NAME, APP_ID)
        self.runner = BackendRunner(self)
        self.autostart = AutostartManager()
        self.tray = TrayController(self)
        self._mini: MiniWindow | None = None
        self._toast_timer = QTimer(self)
        self._toast_timer.setSingleShot(True)
        self._toast_timer.timeout.connect(lambda: self.toast.hide())
        self._geometry_timer = QTimer(self)
        self._geometry_timer.setSingleShot(True)
        self._geometry_timer.timeout.connect(self._persist_geometry)
        self._timer = QTimer(self)
        self._timer.setInterval(2000)
        self._timer.timeout.connect(self.refresh)
        self._quitting = False
        self._refreshing = False
        self._req_seq = 0
        self._last_error: str | None = None
        self._active_project: str | None = None
        self._active_session_id: str | None = None
        self._projects: list[dict[str, Any]] = []
        self._last_status: dict[str, Any] = {}
        self._project_menu_sig: Any = None
        self._session_menu_sig: Any = None
        self._hotkey: HotkeyListener | None = None
        self._restoring_geometry = True
        self._tray_available = False
        self._init_state()
        self._build_ui()
        self._setup_tray()
        self.tray.show_requested.connect(self.show_main)
        self.tray.mini_requested.connect(self.show_mini)
        self.tray.quit_requested.connect(self.quit_app)
        self.tray.autostart_requested.connect(self.set_autostart)
        app = QApplication.instance()
        if app is not None:
            app.aboutToQuit.connect(self._persist_state)
        self._refresh_autostart_ui()
        QTimer.singleShot(0, self._after_start)
        self._timer.start()

    # ------------------------------------------------------------------
    # Persisted selection
    def _init_state(self) -> None:
        saved = str(self.settings.value("activeProject", "", str) or "")
        try:
            project = backend.canonical_project(saved) if saved else backend.canonical_project(None)
        except Exception:
            project = saved or None
        self._active_project = str(project) if project else None
        self._active_session_id = self._pinned_for(self._active_project)

    @staticmethod
    def _pin_key(project: str) -> str:
        return hashlib.sha1(project.lower().encode("utf-8", "replace")).hexdigest()

    def _pinned_for(self, project: str | None) -> str | None:
        if not project:
            return None
        value = self.settings.value("sessionPins/" + self._pin_key(project), "", str)
        return str(value) if value else None

    def _remember_pin(self, project: str | None, session_id: str | None) -> None:
        if not project:
            return
        key = "sessionPins/" + self._pin_key(project)
        if session_id:
            self.settings.setValue(key, session_id)
        else:
            self.settings.remove(key)
        self.settings.sync()

    # ------------------------------------------------------------------
    # Window structure
    def _build_ui(self) -> None:
        self.setWindowTitle("UE 续航")
        self.setWindowIcon(theme.app_icon())
        self.resize(1380, 880)
        self.setMinimumSize(1120, 720)
        self.setAcceptDrops(True)
        root = QWidget()
        root_layout = QHBoxLayout(root)
        root_layout.setContentsMargins(0, 0, 0, 0)
        root_layout.setSpacing(0)
        self.setCentralWidget(root)

        # Sidebar.
        sidebar = QFrame()
        sidebar.setObjectName("sidebar")
        sidebar.setFixedWidth(232)
        side = QVBoxLayout(sidebar)
        side.setContentsMargins(18, 24, 16, 18)
        side.setSpacing(8)
        brand_row = QHBoxLayout()
        brand_row.setSpacing(10)
        logo = QLabel()
        logo.setFixedSize(54, 54)
        logo.setPixmap(theme.app_icon().pixmap(QSize(52, 52)))
        brand_row.addWidget(logo)
        brand_text = QVBoxLayout()
        brand_text.setSpacing(0)
        brand_text.addWidget(label("UE 续航", "brand"))
        self.side_version = label("", "version")
        brand_text.addWidget(self.side_version)
        brand_row.addLayout(brand_text)
        brand_row.addStretch(1)
        side.addLayout(brand_row)
        side.addSpacing(20)
        side.addWidget(label("工作区", "faint"))
        self.nav_buttons: list[QPushButton] = []
        for index, (title, icon_name) in enumerate((("首页", "home"), ("详情", "details"), ("设置", "settings"))):
            button = QPushButton("  " + title)
            button.setObjectName("navBtn")
            button.setCheckable(True)
            button.setCursor(Qt.PointingHandCursor)
            button.setIcon(theme.icon(icon_name, theme.SECONDARY, 18))
            button.setIconSize(QSize(18, 18))
            button.clicked.connect(lambda checked=False, i=index: self.show_page(i))
            button.toggled.connect(
                lambda checked, b=button, name=icon_name: b.setIcon(theme.icon(name, theme.INK if checked else theme.SECONDARY, 18))
            )
            self.nav_buttons.append(button)
            side.addWidget(button)
        side.addStretch(1)
        footer = QFrame()
        footer.setObjectName("insetCard")
        footer_layout = QVBoxLayout(footer)
        footer_layout.setContentsMargins(12, 10, 12, 10)
        footer_layout.setSpacing(4)
        live_row = QHBoxLayout()
        live_row.setSpacing(6)
        dot = QLabel("●")
        dot.setStyleSheet(f"color: {theme.GREEN}; font-size: 10px;")
        live_row.addWidget(dot)
        live_row.addWidget(label("只读本机会话", "faint"))
        live_row.addStretch(1)
        footer_layout.addLayout(live_row)
        footer_layout.addWidget(label("每 2 秒自动刷新", "faint"))
        side.addWidget(footer)
        root_layout.addWidget(sidebar)

        # Content.
        content = QFrame()
        content.setObjectName("contentRoot")
        content_layout = QVBoxLayout(content)
        content_layout.setContentsMargins(28, 18, 28, 18)
        content_layout.setSpacing(12)
        root_layout.addWidget(content, 1)
        topbar = QHBoxLayout()
        topbar.setSpacing(10)
        self.project_btn = SelectorButton("选择项目")
        self.project_btn.setIcon(theme.icon("folder", theme.SECONDARY, 17))
        self.project_btn.setIconSize(QSize(17, 17))
        self.project_menu = QMenu(self)
        self.project_btn.setMenu(self.project_menu)
        topbar.addWidget(self.project_btn)
        self.path_label = label("—", "projectPath")
        self.path_label.setMaximumWidth(280)
        topbar.addWidget(self.path_label)
        self.session_btn = SelectorButton("会话 · —")
        self.session_menu = QMenu(self)
        self.session_btn.setMenu(self.session_menu)
        self.session_btn.setMinimumWidth(190)
        self.session_btn.setMaximumWidth(290)
        topbar.addWidget(self.session_btn)
        topbar.addStretch(1)
        self.live_pill = QLabel("● 实时")
        self.live_pill.setStyleSheet(
            "background: #E9F7EF; color: #1C7C44; border-radius: 10px; padding: 5px 10px;"
            " font-size: 11px; font-weight: 600;"
        )
        topbar.addWidget(self.live_pill)
        self.mini_btn = IconButton("mini", "显示 Mini 悬浮条 (Ctrl+Alt+U)")
        self.mini_btn.clicked.connect(self.show_mini)
        topbar.addWidget(self.mini_btn)
        self.handoff_btn = QPushButton("生成交接摘要")
        self.handoff_btn.setObjectName("primary")
        self.handoff_btn.setIcon(theme.icon("handoff", "#FFFFFF", 16))
        self.handoff_btn.setIconSize(QSize(16, 16))
        self.handoff_btn.setCursor(Qt.PointingHandCursor)
        self.handoff_btn.clicked.connect(self.request_handoff)
        topbar.addWidget(self.handoff_btn)
        self.updated_label = label("—", "faint")
        topbar.addWidget(self.updated_label)
        content_layout.addLayout(topbar)

        self.stack = QStackedWidget()
        self.stack.setStyleSheet("QStackedWidget { background: transparent; }")
        self.overview = OverviewPage()
        self.details = DetailsPage()
        self.settings_page = SettingsPage()
        self.stack.addWidget(self.overview)
        self.stack.addWidget(self.details)
        self.stack.addWidget(self.settings_page)
        content_layout.addWidget(self.stack, 1)
        self.overview.open_details.connect(lambda: self.show_page(1))
        self.overview.compress_requested.connect(self.choose_image)
        self.overview.mcp_check_requested.connect(self.check_mcp)
        self.settings_page.threshold_requested.connect(self.apply_threshold)
        self.settings_page.budget_requested.connect(self.apply_budget)
        self.settings_page.autostart_toggled.connect(self.set_autostart)
        self.show_page(0)

        self.toast = QLabel(self)
        self.toast.setObjectName("toast")
        self.toast.setAlignment(Qt.AlignCenter)
        self.toast.hide()
        self.side_version.setText(f"native {__version__}")

    def _setup_tray(self) -> None:
        self._tray_available = self.tray.start()
        if not self._tray_available:
            backend._log("system tray is not available on this desktop")

    def _after_start(self) -> None:
        self._restore_geometry()
        self._restoring_geometry = False
        if not self._start_minimized or not self._tray_available:
            self.show()
            self.raise_()
            self.activateWindow()
        self._register_hotkey()
        self._sync_poll_interval()
        self.refresh(immediate=True)

    def show_page(self, index: int) -> None:
        index = max(0, min(2, int(index)))
        self.stack.setCurrentIndex(index)
        for i, button in enumerate(self.nav_buttons):
            button.blockSignals(True)
            button.setChecked(i == index)
            button.blockSignals(False)
            button.setIcon(theme.icon(("home", "details", "settings")[i], theme.INK if i == index else theme.SECONDARY, 18))
        self._refresh_visible_page()

    def _refresh_visible_page(self) -> None:
        """Apply the last snapshot only to the page the user is looking at."""
        if not self._last_status:
            return
        index = self.stack.currentIndex()
        if index == 0:
            self.overview.update_status(self._last_status)
        elif index == 1:
            self.details.update_status(self._last_status)
        elif index == 2:
            self.settings_page.update_status(self._last_status, self._active_project or "")

    def _sync_poll_interval(self) -> None:
        """Poll frequently while visible, lazily while only the tray remains."""
        visible = (self.isVisible() and not self.isMinimized()) or (
            self._mini is not None and self._mini.isVisible()
        )
        interval = 2000 if visible else 15000
        if self._timer.interval() != interval:
            self._timer.setInterval(interval)

    # ------------------------------------------------------------------
    # Geometry and selection persistence
    def _restore_geometry(self) -> None:
        saved = self.settings.value("geometry", None)
        if saved is not None:
            try:
                self.restoreGeometry(saved)
                self._ensure_on_screen()
                return
            except Exception:
                pass
        screen = QApplication.primaryScreen()
        if screen is not None:
            geo = screen.availableGeometry()
            width = min(1380, max(1120, geo.width() - 80))
            height = min(880, max(720, geo.height() - 100))
            self.resize(width, height)
            self.move(geo.left() + (geo.width() - width) // 2, geo.top() + (geo.height() - height) // 2)

    def _ensure_on_screen(self) -> None:
        screen = QGuiApplication.screenAt(self.frameGeometry().center())
        if screen is None:
            screen = QApplication.primaryScreen()
        if screen is None:
            return
        avail = screen.availableGeometry()
        frame = self.frameGeometry()
        dx = 0
        dy = 0
        if frame.right() > avail.right():
            dx = avail.right() - frame.right()
        if frame.left() < avail.left():
            dx = avail.left() - frame.left()
        if frame.bottom() > avail.bottom():
            dy = avail.bottom() - frame.bottom()
        if frame.top() < avail.top():
            dy = avail.top() - frame.top()
        if dx or dy:
            self.move(self.x() + dx, self.y() + dy)

    def _persist_geometry(self) -> None:
        if self._restoring_geometry:
            return
        self.settings.setValue("geometry", self.saveGeometry())

    def _persist_state(self) -> None:
        self._persist_geometry()
        self.settings.setValue("activeProject", self._active_project or "")
        self.settings.sync()

    def moveEvent(self, event) -> None:
        super().moveEvent(event)
        if not self._restoring_geometry:
            self._geometry_timer.start(700)

    def resizeEvent(self, event) -> None:
        super().resizeEvent(event)
        if hasattr(self, "toast") and self.toast.isVisible():
            self._position_toast()
        if not self._restoring_geometry:
            self._geometry_timer.start(700)

    def hideEvent(self, event) -> None:
        self._persist_geometry()
        super().hideEvent(event)
        self._sync_poll_interval()

    def showEvent(self, event) -> None:
        super().showEvent(event)
        self._sync_poll_interval()

    # ------------------------------------------------------------------
    # Global hotkey
    def _register_hotkey(self) -> None:
        if sys.platform != "win32":
            return
        if self._hotkey is None:
            self._hotkey = HotkeyListener(self)
            self._hotkey.activated.connect(self.show_mini)
            self._hotkey.start()

    def _unregister_hotkey(self) -> None:
        hotkey, self._hotkey = self._hotkey, None
        if hotkey is not None:
            hotkey.stop()
            hotkey.wait(600)

    # ------------------------------------------------------------------
    # Refresh pipeline
    def refresh(self, immediate: bool = False) -> None:
        self._sync_poll_interval()
        if self._refreshing and not immediate:
            return
        self._refreshing = True
        self._req_seq += 1
        seq = self._req_seq
        project = self._active_project
        session = self._active_session_id
        self.runner.submit(
            lambda: backend.load_dashboard(project, session),
            lambda result, s=seq: self._on_status(s, result),
            lambda message, s=seq: self._on_status_error(s, message),
        )

    def _on_status(self, seq: int, result: Any) -> None:
        if seq != self._req_seq:
            return
        self._refreshing = False
        self._last_error = None
        try:
            status, projects = result
        except Exception:
            status, projects = {}, []
        if not isinstance(status, dict):
            status = {}
        if not isinstance(projects, list):
            projects = []
        self._last_status = status
        new_project = status.get("project")
        if new_project:
            new_project = str(new_project)
            if new_project.lower() != (self._active_project or "").lower():
                self._active_project = new_project
                self.settings.setValue("activeProject", new_project)
                self._active_session_id = self._pinned_for(new_project)
        if not status.get("ok") and status.get("error") == "session_not_found" and self._active_session_id:
            self._remember_pin(self._active_project, None)
            self._active_session_id = None
            self.show_toast("指定的 Codex 会话已不存在，已回到最新会话")
            self.refresh(immediate=True)
            return
        self._projects = projects or status.get("recentProjects") or []
        self._refresh_visible_page()
        self._update_topbar(status)
        self._update_project_menu(status)
        self._update_session_menu(status)
        self.tray.set_status(status)
        if self._mini is not None and self._mini.isVisible():
            self._mini.update_status(status)

    def _on_status_error(self, seq: int, message: str) -> None:
        if seq != self._req_seq:
            return
        self._refreshing = False
        self.live_pill.setText("● 离线")
        self.live_pill.setStyleSheet(
            "background: #FDECEC; color: #B23A32; border-radius: 10px; padding: 5px 10px;"
            " font-size: 11px; font-weight: 600;"
        )
        if message != self._last_error:
            self._last_error = message
            self.show_toast("刷新失败：" + message)

    # ------------------------------------------------------------------
    # Top bar, project menu, session menu
    def _current_name(self) -> str:
        low = (self._active_project or "").lower()
        for project in self._projects:
            if str(project.get("path") or "").lower() == low:
                return str(project.get("name") or Path(self._active_project or "").name)
        return Path(self._active_project).name if self._active_project else ""

    def _update_topbar(self, status: dict[str, Any]) -> None:
        name = self._current_name()
        self.project_btn.setText((name or "选择项目") + "  ▾")
        self.project_btn.setToolTip(self._active_project or "选择 UE 项目")
        path_text = self._active_project or "还没有项目，点左侧按钮添加"
        metrics = self.path_label.fontMetrics()
        self.path_label.setText(metrics.elidedText(path_text, Qt.ElideMiddle, 260))
        self.path_label.setToolTip(path_text)
        session = status.get("session") or {}
        rows = status.get("recentSessions") or []
        current_id = str(session.get("id") or "")
        row = next((r for r in rows if str(r.get("id") or "").lower() == current_id.lower()), None)
        if session.get("id"):
            title = (row or {}).get("title") or f"会话 {current_id[:8]}"
            self.session_btn.setText(metrics.elidedText("会话 · " + str(title), Qt.ElideRight, 230) + "  ▾")
            self.session_btn.setToolTip(str(title) + ("\n" + str(session.get("model") or "") if session.get("model") else ""))
            self.session_btn.setEnabled(True)
        else:
            self.session_btn.setText("会话 · —  ▾")
            self.session_btn.setToolTip("这个项目还没有可读取的 Codex 会话")
            self.session_btn.setEnabled(False)
        if status.get("ok"):
            self.live_pill.setText("● 实时")
            self.live_pill.setStyleSheet(
                "background: #E9F7EF; color: #1C7C44; border-radius: 10px; padding: 5px 10px;"
                " font-size: 11px; font-weight: 600;"
            )
        else:
            self.live_pill.setText("● 等待会话")
            self.live_pill.setStyleSheet(
                "background: #F0F1F4; color: #6E6E73; border-radius: 10px; padding: 5px 10px;"
                " font-size: 11px; font-weight: 600;"
            )
        stamp = status.get("generatedAt") or status.get("updatedAt")
        if stamp:
            try:
                self.updated_label.setText("更新于 " + datetime.fromtimestamp(float(stamp)).strftime("%H:%M:%S"))
            except (TypeError, ValueError, OSError, OverflowError):
                self.updated_label.setText("—")
        else:
            self.updated_label.setText("—")
        # Windows appends " - <app name>" to top-level titles. Use only the
        # project name here so the native title bar reads "MCP - UE 续航".
        self.setWindowTitle(Path(self._active_project).name if self._active_project else "UE 续航")
        self.handoff_btn.setEnabled(bool(self._active_project))
        self.mini_btn.setEnabled(bool(self._active_project))

    def _update_project_menu(self, status: dict[str, Any]) -> None:
        projects = self._projects
        cur = (self._active_project or "").lower()
        manual = backend.is_manual_project(self._active_project or "", projects)
        sig = (cur, tuple((str(p.get("path") or ""), bool(p.get("manual")), str(p.get("name") or "")) for p in projects), manual)
        if sig == self._project_menu_sig:
            return
        self._project_menu_sig = sig
        menu = self.project_menu
        menu.clear()
        if not projects:
            empty = menu.addAction("还没有项目，添加一个已有 UE 项目")
            empty.setEnabled(False)
        for project in projects:
            path = str(project.get("path") or "")
            if not path:
                continue
            name = str(project.get("name") or Path(path).name)
            action = QAction(menu)
            action.setCheckable(True)
            action.setChecked(path.lower() == cur)
            text = f"{name}{'  ·  手动' if project.get('manual') else ''}    {path}"
            action.setText(text)
            action.setToolTip(path)
            action.triggered.connect(lambda checked=False, p=path: self.select_project(p))
            menu.addAction(action)
        menu.addSeparator()
        add_action = menu.addAction(theme.icon("folder", theme.SECONDARY, 16), "添加已有项目…")
        add_action.triggered.connect(self.add_project)
        if manual:
            remove_action = menu.addAction("－ 移除这个手动项目")
            remove_action.triggered.connect(self.remove_current_project)
        self.project_btn.setMenu(menu)

    def _update_session_menu(self, status: dict[str, Any]) -> None:
        rows = status.get("recentSessions") or []
        current = str(status.get("selectedSessionId") or (status.get("session") or {}).get("id") or "")
        pinned = bool(self._active_session_id)
        sig = (
            current.lower(),
            pinned,
            tuple(
                (str(r.get("id") or ""), str(r.get("title") or ""), r.get("updated_at"), str(r.get("model") or ""), str(r.get("reasoning_effort") or ""))
                for r in rows
            ),
        )
        if sig == self._session_menu_sig:
            return
        self._session_menu_sig = sig
        menu = self.session_menu
        menu.clear()
        if not rows:
            empty = menu.addAction("这个项目还没有 Codex 会话")
            empty.setEnabled(False)
        for row in rows:
            sid = str(row.get("id") or "")
            if not sid:
                continue
            action = QAction(menu)
            action.setCheckable(True)
            action.setChecked(sid.lower() == current.lower())
            title = str(row.get("title") or f"会话 {sid[:8]}")
            model = str(row.get("model") or "")
            effort = str(row.get("reasoning_effort") or "")
            text = title[:52]
            if model:
                text += f"    {model}" + (f" · {effort}" if effort else "")
            action.setText(text)
            action.setToolTip(sid)
            action.triggered.connect(lambda checked=False, session=sid: self.select_session(session))
            menu.addAction(action)
        if pinned:
            menu.addSeparator()
            follow = menu.addAction("↺  跟随最新会话")
            follow.triggered.connect(self.follow_latest_session)
        self.session_btn.setMenu(menu)

    def select_project(self, path: str) -> None:
        if not path:
            return
        if self._active_project and path.lower() == self._active_project.lower():
            return
        self._active_project = path
        self._active_session_id = self._pinned_for(path)
        self.settings.setValue("activeProject", path)
        self._project_menu_sig = None
        self._session_menu_sig = None
        self.refresh(immediate=True)

    def select_session(self, session_id: str) -> None:
        if not session_id:
            return
        self._active_session_id = session_id
        self._remember_pin(self._active_project, session_id)
        self.refresh(immediate=True)

    def follow_latest_session(self) -> None:
        self._active_session_id = None
        self._remember_pin(self._active_project, None)
        self.refresh(immediate=True)

    # ------------------------------------------------------------------
    # Project management
    def add_project(self) -> None:
        start = self._active_project if self._active_project and Path(self._active_project).is_dir() else str(Path.home())
        selected = QFileDialog.getExistingDirectory(self, "选择 UE 项目根目录", start)
        if not selected:
            return
        self.runner.submit(
            lambda p=selected: backend.add_project(p),
            lambda result, p=selected: self._project_added(result, p),
            lambda message: self.show_toast("添加项目失败：" + message),
        )

    def _project_added(self, result: Any, fallback: str) -> None:
        path = str((result or {}).get("path") or fallback)
        name = str((result or {}).get("name") or Path(path).name)
        self.show_toast("已添加项目：" + name)
        self._active_project = path
        self._active_session_id = self._pinned_for(path)
        self.settings.setValue("activeProject", path)
        self._project_menu_sig = None
        self._session_menu_sig = None
        self.refresh(immediate=True)

    def remove_current_project(self) -> None:
        project = self._active_project
        if not project:
            return
        name = self._current_name() or project
        answer = QMessageBox.question(
            self,
            "移除手动项目",
            f"从项目菜单移除「{name}」？\n只会删除项目登记，不会删除磁盘上的文件。",
            QMessageBox.Yes | QMessageBox.No,
            QMessageBox.No,
        )
        if answer != QMessageBox.Yes:
            return
        self.runner.submit(
            lambda p=project: backend.remove_project(p),
            self._project_removed,
            lambda message: self.show_toast("移除项目失败：" + message),
        )

    def _project_removed(self, result: Any) -> None:
        self._remember_pin(self._active_project, None)
        remaining = (result or {}).get("projects") or []
        next_project = ""
        for item in remaining:
            if isinstance(item, dict) and item.get("path"):
                next_project = str(item["path"])
                break
        self._active_project = next_project or None
        self._active_session_id = self._pinned_for(self._active_project)
        self.settings.setValue("activeProject", self._active_project or "")
        self._project_menu_sig = None
        self._session_menu_sig = None
        self.show_toast("已移除手动项目")
        self.refresh(immediate=True)

    # ------------------------------------------------------------------
    # Actions
    def _run_tool(self, name: str, arguments: dict[str, Any], *, on_ok=None, on_error=None) -> None:
        self.runner.submit(
            lambda: backend.call_tool(name, arguments),
            lambda result: self._tool_finished(name, result, on_ok, on_error),
            lambda message: self._tool_exception(name, message, on_error),
        )

    def _tool_finished(self, name: str, result: Any, on_ok, on_error) -> None:
        if not isinstance(result, dict):
            message = "操作没有返回结果"
            self.show_toast(message)
            if on_error:
                on_error(message)
            return
        if result.get("isError"):
            message = backend.tool_text(result) or "操作失败"
            self.show_toast(message)
            if on_error:
                on_error(message)
            return
        if on_ok:
            on_ok(result)

    def _tool_exception(self, name: str, message: str, on_error) -> None:
        self.show_toast(f"操作失败：{message}")
        if on_error:
            on_error(message)

    @staticmethod
    def _first_line(result: dict[str, Any], default: str) -> str:
        text = backend.tool_text(result).strip()
        return text.splitlines()[0] if text else default

    def apply_threshold(self, tokens: int) -> None:
        project = self._active_project
        if not project:
            self.show_toast("请先选择项目")
            return
        self._run_tool(
            "ue_set_auto_compact_threshold",
            {"tokens": int(tokens), "project_path": project},
            on_ok=lambda result: (self.show_toast(self._first_line(result, "阈值已保存")), self.refresh(immediate=True)),
        )

    def apply_budget(self, action: str) -> None:
        project = self._active_project
        if not project:
            self.show_toast("请先选择项目")
            return
        self._run_tool(
            "ue_enginewire_budget",
            {"action": action, "project_path": project},
            on_ok=lambda result: (self.show_toast(self._first_line(result, "已更新预算说明")), self.refresh(immediate=True)),
        )

    def check_mcp(self) -> None:
        project = self._active_project
        if not project:
            self.show_toast("请先选择项目")
            return
        self.show_toast("正在检查 UE 工具连接…")

        def done(result: dict[str, Any]) -> None:
            structured = result.get("structuredContent") or {}
            if structured.get("online"):
                primary = structured.get("primary") or {}
                latency = primary.get("latencyMs")
                message = "UE 工具连接正常" + (f" · {int(latency)} ms" if latency is not None else "")
            else:
                message = "UE 工具仍未连接"
                text = backend.tool_text(result)
                if text:
                    lines = [line for line in text.splitlines() if line.strip()]
                    if lines:
                        message += " · " + lines[-1].replace("连接失败：", "")[:80]
            self.show_toast(message)
            self.refresh(immediate=True)

        self._run_tool("ue_mcp_health", {"project_path": project}, on_ok=done, on_error=lambda _msg: self.refresh(immediate=True))

    def request_handoff(self) -> None:
        project = self._active_project
        if not project:
            self.show_toast("请先选择项目")
            return

        def done(result: dict[str, Any]) -> None:
            structured = result.get("structuredContent") or {}
            prompt = str(structured.get("prompt") or backend.tool_text(result))
            if not prompt.strip():
                self.show_toast("没有生成交接提示词")
                return
            dialog = InfoDialog(
                self,
                "交接摘要提示词",
                prompt,
                subtitle="复制到 Codex 对话中，让模型生成交接摘要。独立 App 不会直接向 Codex 发消息。",
                copy_text=prompt,
                copy_label="复制提示词",
            )
            dialog.exec()

        self._run_tool("ue_handoff_prompt", {"project_path": project}, on_ok=done)

    def choose_image(self) -> None:
        selected, _filter = QFileDialog.getOpenFileName(
            self,
            "选择要压缩的图片",
            str(Path.home()),
            "图片 (*.png *.jpg *.jpeg *.webp *.bmp *.tif *.tiff);;所有文件 (*.*)",
        )
        if selected:
            self.compress_image_path(selected)

    def compress_image_path(self, path: str) -> None:
        suffix = Path(path).suffix.lower()
        if suffix not in (".png", ".jpg", ".jpeg", ".webp", ".bmp", ".tif", ".tiff"):
            self.show_toast("请选择图片文件")
            return
        try:
            if Path(path).stat().st_size > 30 * 1024 * 1024:
                self.show_toast("图片超过 30 MB，先手动压小一点")
                return
        except OSError:
            self.show_toast("找不到图片：" + path)
            return
        self._run_tool(
            "ue_compress_image",
            {"path": str(path), "max_side": 1024, "quality": 80},
            on_ok=self._compression_done,
        )

    def compress_clipboard_image(self) -> None:
        image = QGuiApplication.clipboard().image()
        if image.isNull():
            self.show_toast("剪贴板里没有图片")
            return
        buffer_bytes = QByteArray()
        buffer = QBuffer(buffer_bytes)
        if not buffer.open(QIODevice.WriteOnly):
            self.show_toast("无法读取剪贴板图片")
            return
        try:
            image.save(buffer, "PNG")
        finally:
            buffer.close()
        b64 = base64.b64encode(bytes(buffer_bytes)).decode("ascii")
        self._run_tool(
            "ue_compress_image",
            {"image_base64": b64, "filename": "clipboard.png", "max_side": 1024, "quality": 80},
            on_ok=self._compression_done,
        )

    def _compression_done(self, result: dict[str, Any]) -> None:
        structured = result.get("structuredContent") or {}
        if not structured:
            self.show_toast(backend.tool_text(result) or "压缩没有返回结果")
            return
        output = structured.get("output") or {}
        original = structured.get("input") or {}
        message = str(structured.get("message") or "图片已压缩")
        lines = [message]
        if original.get("path"):
            lines.append("原图：" + str(original["path"]))
        if output.get("path"):
            lines.append("压缩副本：" + str(output["path"]))
        if structured.get("noSaving"):
            lines.append("压缩副本没有变小，可按需使用原图。")
        out_path = str(output.get("path") or "")
        orig_path = str(original.get("path") or "")

        def open_original() -> None:
            if orig_path:
                QDesktopServices.openUrl(QUrl.fromLocalFile(orig_path))

        dialog = InfoDialog(
            self,
            "图片压缩完成",
            "\n".join(lines),
            subtitle="原图不会被覆盖。把压缩副本的路径交给 Codex 查看即可。",
            copy_text=out_path or None,
            copy_label="复制压缩图路径",
            extra=("用系统看图打开原图", open_original) if orig_path else None,
        )
        dialog.exec()
        self.refresh(immediate=True)

    def set_autostart(self, enabled: bool) -> None:
        try:
            self.autostart.set_enabled(bool(enabled))
        except Exception as exc:
            backend._log(f"set autostart failed: {exc}")
            self.show_toast("设置开机自启失败：" + str(exc))
        self._refresh_autostart_ui()
        self.show_toast("开机自启已开启" if self.autostart.is_enabled() else "开机自启已关闭")

    def _refresh_autostart_ui(self) -> None:
        try:
            enabled = self.autostart.is_enabled()
        except Exception:
            enabled = False
        self.settings_page.set_autostart_enabled(enabled)
        self.tray.set_autostart_checked(enabled)

    # ------------------------------------------------------------------
    # Drag and drop images
    def dragEnterEvent(self, event) -> None:
        mime = event.mimeData()
        if mime.hasUrls() and any(
            url.isLocalFile() and Path(url.toLocalFile()).suffix.lower() in (".png", ".jpg", ".jpeg", ".webp", ".bmp", ".tif", ".tiff")
            for url in mime.urls()
        ):
            event.acceptProposedAction()
        else:
            event.ignore()

    def dropEvent(self, event) -> None:
        for url in event.mimeData().urls():
            if not url.isLocalFile():
                continue
            path = url.toLocalFile()
            if Path(path).suffix.lower() in (".png", ".jpg", ".jpeg", ".webp", ".bmp", ".tif", ".tiff"):
                event.acceptProposedAction()
                self.compress_image_path(path)
                return
        event.ignore()

    def keyPressEvent(self, event) -> None:
        if event.matches(QKeySequence.Paste) and QGuiApplication.clipboard().mimeData().hasImage():
            event.accept()
            self.compress_clipboard_image()
            return
        super().keyPressEvent(event)

    def changeEvent(self, event) -> None:
        super().changeEvent(event)
        if event.type() != QEvent.WindowStateChange:
            return
        if self.isMinimized() and self._tray_available:
            QTimer.singleShot(0, self.show_mini)
        elif self.isVisible() and not self.isMinimized():
            if self._mini is not None and self._mini.isVisible():
                self._mini.hide()
            self._sync_poll_interval()

    # ------------------------------------------------------------------
    # Toast and windows
    def show_toast(self, message: str, ms: int = 2600) -> None:
        self.toast.setText(str(message))
        self.toast.adjustSize()
        self._position_toast()
        self.toast.raise_()
        self.toast.show()
        self._toast_timer.start(ms)

    def _position_toast(self) -> None:
        width = max(0, self.toast.sizeHint().width())
        height = max(0, self.toast.sizeHint().height())
        self.toast.resize(width, height)
        self.toast.move((self.width() - width) // 2, self.height() - height - 24)

    def show_main(self) -> None:
        if self._mini is not None:
            self._mini.hide()
        self.showNormal()
        self.raise_()
        self.activateWindow()
        self._sync_poll_interval()
        self.refresh()

    def show_mini(self) -> None:
        if not self._active_project:
            self.show_toast("请先选择项目")
            return
        if self._mini is None:
            self._mini = MiniWindow()
            self._mini.open_requested.connect(self.show_main)
            self._mini.update_status(self._last_status)
        self._mini.update_status(self._last_status)
        self._mini.show()
        self._mini.raise_()
        # Mini replaces the full window. Minimizing keeps the familiar taskbar
        # entry; restoring from the taskbar auto-hides the Mini again.
        if self.isVisible() and not self.isMinimized():
            self.showMinimized()
        self._sync_poll_interval()
        self.refresh()

    def closeEvent(self, event) -> None:
        self._persist_state()
        if not self._quitting and self._tray_available:
            event.ignore()
            self.hide()
            self.tray.notify_background()
            return
        self._unregister_hotkey()
        event.accept()

    def quit_app(self) -> None:
        if self._quitting:
            return
        self._quitting = True
        self._timer.stop()
        self._persist_state()
        self._unregister_hotkey()
        if self._mini is not None:
            self._mini.close()
        self.tray.hide()
        self.runner.shutdown(1200)
        QApplication.quit()
