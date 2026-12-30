"""Native shell pieces: tray icon, auto-start registration and Win32 hotkey."""
from __future__ import annotations

import ctypes
import os
import shlex
import subprocess
import sys
import traceback
from pathlib import Path

from PySide6.QtCore import QObject, QThread, Qt, Signal
from PySide6.QtGui import QAction
from PySide6.QtWidgets import QMenu, QSystemTrayIcon

from . import theme

HOTKEY_ID = 0x5545
MOD_ALT = 0x0001
MOD_CONTROL = 0x0002
MOD_NOREPEAT = 0x4000
VK_U = 0x55


def _launch_parts() -> list[str]:
    if getattr(sys, "frozen", False):
        return [str(sys.executable), "--minimized"]
    exe = Path(sys.executable)
    if os.name == "nt":
        pythonw = exe.with_name("pythonw.exe")
        if pythonw.exists():
            exe = pythonw
    return [str(exe), str(Path(__file__).resolve().parent.parent / "run.py"), "--minimized"]


class AutostartManager:
    """Per-user logon auto-start (Windows registry / macOS plist / XDG autostart)."""

    RUN_KEY = r"Software\Microsoft\Windows\CurrentVersion\Run"
    VALUE_NAME = "UEContextMonitor"
    MAC_LABEL = "com.ue-context-monitor.native"
    LINUX_FILE = "ue-context-monitor.desktop"

    def command_line(self) -> str:
        parts = _launch_parts()
        if os.name == "nt":
            return subprocess.list2cmdline(parts)
        return shlex.join(parts)

    # -- Windows ---------------------------------------------------------
    def _win_enabled(self) -> bool:
        try:
            import winreg

            with winreg.OpenKey(winreg.HKEY_CURRENT_USER, self.RUN_KEY) as key:
                value, _kind = winreg.QueryValueEx(key, self.VALUE_NAME)
            return bool(str(value or "").strip())
        except OSError:
            return False

    def _win_set(self, enabled: bool) -> None:
        import winreg

        if enabled:
            with winreg.CreateKeyEx(winreg.HKEY_CURRENT_USER, self.RUN_KEY, 0, winreg.KEY_SET_VALUE) as key:
                winreg.SetValueEx(key, self.VALUE_NAME, 0, winreg.REG_SZ, self.command_line())
        else:
            try:
                with winreg.OpenKey(winreg.HKEY_CURRENT_USER, self.RUN_KEY, 0, winreg.KEY_SET_VALUE) as key:
                    winreg.DeleteValue(key, self.VALUE_NAME)
            except OSError:
                pass

    # -- macOS -----------------------------------------------------------
    def _mac_path(self) -> Path:
        return Path.home() / "Library" / "LaunchAgents" / f"{self.MAC_LABEL}.plist"

    def _mac_enabled(self) -> bool:
        return self._mac_path().exists()

    def _mac_set(self, enabled: bool) -> None:
        import plistlib

        path = self._mac_path()
        if enabled:
            path.parent.mkdir(parents=True, exist_ok=True)
            with path.open("wb") as fh:
                plistlib.dump(
                    {
                        "Label": self.MAC_LABEL,
                        "ProgramArguments": _launch_parts(),
                        "RunAtLoad": True,
                    },
                    fh,
                )
        else:
            try:
                path.unlink()
            except FileNotFoundError:
                pass

    # -- Linux -----------------------------------------------------------
    def _linux_path(self) -> Path:
        return Path.home() / ".config" / "autostart" / self.LINUX_FILE

    def _linux_enabled(self) -> bool:
        return self._linux_path().exists()

    def _linux_set(self, enabled: bool) -> None:
        path = self._linux_path()
        if enabled:
            path.parent.mkdir(parents=True, exist_ok=True)
            path.write_text(
                "[Desktop Entry]\nType=Application\nName=UE 续航\n"
                f"Exec={self.command_line()}\nX-GNOME-Autostart-enabled=true\n",
                encoding="utf-8",
            )
        else:
            try:
                path.unlink()
            except FileNotFoundError:
                pass

    def is_enabled(self) -> bool:
        if sys.platform == "win32":
            return self._win_enabled()
        if sys.platform == "darwin":
            return self._mac_enabled()
        return self._linux_enabled()

    def set_enabled(self, enabled: bool) -> None:
        if sys.platform == "win32":
            self._win_set(enabled)
        elif sys.platform == "darwin":
            self._mac_set(enabled)
        else:
            self._linux_set(enabled)


class TrayController(QObject):
    show_requested = Signal()
    mini_requested = Signal()
    quit_requested = Signal()
    autostart_requested = Signal(bool)

    def __init__(self, parent: QObject | None = None) -> None:
        super().__init__(parent)
        self._icon = QSystemTrayIcon(theme.app_icon(), self)
        self._menu = QMenu()
        show_action = QAction("显示仪表盘", self._menu)
        show_action.triggered.connect(self.show_requested.emit)
        self._menu.addAction(show_action)
        mini_action = QAction("显示 Mini 悬浮条  Ctrl+Alt+U", self._menu)
        mini_action.triggered.connect(self.mini_requested.emit)
        self._menu.addAction(mini_action)
        self._menu.addSeparator()
        self._autostart_action = QAction("开机自启", self._menu)
        self._autostart_action.setCheckable(True)
        self._autostart_action.triggered.connect(self.autostart_requested.emit)
        self._menu.addAction(self._autostart_action)
        self._menu.addSeparator()
        quit_action = QAction("退出 UE 续航", self._menu)
        quit_action.triggered.connect(self.quit_requested.emit)
        self._menu.addAction(quit_action)
        self._icon.setContextMenu(self._menu)
        self._icon.activated.connect(self._on_activated)
        self._available = False
        self._notified = False

    def start(self) -> bool:
        self._available = bool(QSystemTrayIcon.isSystemTrayAvailable())
        if not self._available:
            return False
        self._icon.setToolTip("UE 续航")
        self._icon.show()
        return True

    @property
    def available(self) -> bool:
        return self._available

    def _on_activated(self, reason) -> None:
        if reason in (QSystemTrayIcon.Trigger, QSystemTrayIcon.DoubleClick):
            self.show_requested.emit()

    def set_autostart_checked(self, checked: bool) -> None:
        self._autostart_action.blockSignals(True)
        self._autostart_action.setChecked(bool(checked))
        self._autostart_action.blockSignals(False)

    def set_status(self, status: dict | None) -> None:
        usage = (status or {}).get("usage") or {}
        if (status or {}).get("ok") and usage.get("window"):
            text = (
                f"UE 续航 · {int(usage.get('tokens') or 0):,} / {int(usage.get('window') or 0):,} tokens"
                f" · {float(usage.get('usedPct') or 0):.1f}%"
            )
        else:
            text = "UE 续航"
        self._icon.setToolTip(text)

    def notify_background(self) -> None:
        if not self._available or self._notified:
            return
        self._notified = True
        try:
            self._icon.showMessage(
                "UE 续航仍在后台运行",
                "点击托盘图标可以重新打开窗口。",
                QSystemTrayIcon.Information,
                2600,
            )
        except Exception:
            pass

    def hide(self) -> None:
        self._icon.hide()


def register_hotkey(hwnd: int) -> bool:
    """Register the global Ctrl+Alt+U hotkey (Windows; no-op elsewhere)."""
    if sys.platform != "win32":
        return False
    try:
        import ctypes.wintypes as wt

        user32 = ctypes.WinDLL("user32", use_last_error=True)
        user32.RegisterHotKey.argtypes = [wt.HWND, ctypes.c_int, ctypes.c_uint, ctypes.c_uint]
        user32.RegisterHotKey.restype = wt.BOOL
        return bool(
            user32.RegisterHotKey(
                hwnd,
                HOTKEY_ID,
                MOD_ALT | MOD_CONTROL | MOD_NOREPEAT,
                VK_U,
            )
        )
    except Exception:
        return False


def _write_native_log(message: str) -> None:
    try:
        from .paths import LOG_PATH

        LOG_PATH.parent.mkdir(parents=True, exist_ok=True)
        with LOG_PATH.open("a", encoding="utf-8") as fh:
            fh.write(message.rstrip() + "\n")
    except Exception:
        pass


class HotkeyListener(QThread):
    """Win32 thread-local message loop for Ctrl+Alt+U (no Qt native hook needed)."""

    activated = Signal()

    def __init__(self, parent: QObject | None = None) -> None:
        super().__init__(parent)
        self._thread_id: int | None = None
        self._registered = False
        self._running = False

    def run(self) -> None:  # noqa: D401 - QThread entry point
        if sys.platform != "win32":
            return
        try:
            import ctypes.wintypes as wt

            user32 = ctypes.WinDLL("user32", use_last_error=True)
            user32.RegisterHotKey.argtypes = [wt.HWND, ctypes.c_int, ctypes.c_uint, ctypes.c_uint]
            user32.RegisterHotKey.restype = wt.BOOL
            user32.GetMessageW.argtypes = [ctypes.POINTER(wt.MSG), wt.HWND, ctypes.c_uint, ctypes.c_uint]
            user32.GetMessageW.restype = ctypes.c_int
            user32.PostThreadMessageW.argtypes = [wt.DWORD, ctypes.c_uint, wt.WPARAM, wt.LPARAM]
            user32.PostThreadMessageW.restype = wt.BOOL
            msg = wt.MSG()
            # Force creation of this thread's message queue.
            user32.PeekMessageW(ctypes.byref(msg), None, 0, 0, 0)
            self._thread_id = int(ctypes.windll.kernel32.GetCurrentThreadId())
            if not user32.RegisterHotKey(None, HOTKEY_ID, MOD_ALT | MOD_CONTROL, VK_U):
                _write_native_log(f"global hotkey Ctrl+Alt+U could not be registered (error {ctypes.get_last_error()})")
                return
            self._registered = True
            self._running = True
            while True:
                got = user32.GetMessageW(ctypes.byref(msg), None, 0, 0)
                if got <= 0:
                    break
                if msg.message == 0x0312 and int(msg.wParam) == HOTKEY_ID:
                    self.activated.emit()
            try:
                user32.UnregisterHotKey(None, HOTKEY_ID)
            except Exception:
                pass
        except Exception:
            _write_native_log("hotkey listener failed\n" + traceback.format_exc())
        finally:
            self._registered = False
            self._running = False

    def stop(self) -> None:
        thread_id = self._thread_id
        if thread_id:
            try:
                ctypes.windll.user32.PostThreadMessageW(int(thread_id), 0x0012, 0, 0)
            except Exception:
                pass
