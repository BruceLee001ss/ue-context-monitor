"""System tray shell for UE 续航 (Windows).

Optional dependency: pystray + Pillow. The tray menu can show the dashboard,
show the always-on-top mini widget, toggle logon auto-start, or quit the
background server. A global Ctrl+Alt+U hotkey also opens the mini widget.
"""
from __future__ import annotations

import ctypes
import os
import threading
import time
import traceback
from pathlib import Path

try:
    import pystray
    from PIL import Image
except Exception as _exc:  # keep the dashboard usable without the tray deps
    pystray = None  # type: ignore
    Image = None  # type: ignore
    _IMPORT_ERROR: Exception | None = _exc
else:
    _IMPORT_ERROR = None

try:
    import startup
except Exception:
    startup = None  # type: ignore

PLUGIN_ROOT = Path(__file__).resolve().parent.parent
LOG_PATH = Path.home() / ".codex" / "ue-context-monitor" / "tray.log"
HOTKEY_ID = 0x5545
HOTKEY_MODS = 0x0001 | 0x0002  # MOD_ALT | MOD_CONTROL
HOTKEY_VK = 0x55               # 'U'
WM_HOTKEY = 0x0312
WM_QUIT = 0x0012


def _log(context: str) -> None:
    try:
        LOG_PATH.parent.mkdir(parents=True, exist_ok=True)
        with LOG_PATH.open("a", encoding="utf-8") as fh:
            fh.write(f"[{time.strftime('%Y-%m-%d %H:%M:%S')}] {context}\n{traceback.format_exc()}\n")
    except Exception:
        pass


def _load_icon_image():
    if Image is None:
        return None
    for rel in ("assets/icon.png", "assets/icon-256.png", "assets/icon-favicon.png", "assets/logo.png"):
        p = PLUGIN_ROOT / rel
        try:
            if p.is_file():
                return Image.open(p).convert("RGBA")
        except Exception:
            continue
    return None


class HotkeyListener(threading.Thread):
    """Thread-local message loop for RegisterHotKey(hwnd=None)."""

    def __init__(self, callback):
        super().__init__(name="ue-context-hotkey", daemon=True)
        self.callback = callback
        self.registered = False
        self.thread_id = None

    def run(self) -> None:
        if os.name != "nt":
            return
        try:
            import ctypes.wintypes as wt
            user32 = ctypes.WinDLL("user32", use_last_error=True)
            user32.RegisterHotKey.argtypes = [wt.HWND, ctypes.c_int, ctypes.c_uint, ctypes.c_uint]
            user32.RegisterHotKey.restype = wt.BOOL
            user32.GetMessageW.argtypes = [ctypes.POINTER(wt.MSG), wt.HWND, ctypes.c_uint, ctypes.c_uint]
            user32.GetMessageW.restype = ctypes.c_int
            user32.PostThreadMessageW.argtypes = [wt.DWORD, ctypes.c_uint, wt.WPARAM, wt.LPARAM]
            msg = wt.MSG()
            user32.PeekMessageW(ctypes.byref(msg), None, 0, 0, 0)
            if not user32.RegisterHotKey(None, HOTKEY_ID, HOTKEY_MODS, HOTKEY_VK):
                return
            self.registered = True
            self.thread_id = ctypes.windll.kernel32.GetCurrentThreadId()
            while True:
                got = user32.GetMessageW(ctypes.byref(msg), None, 0, 0)
                if got <= 0:
                    break
                if msg.message == WM_HOTKEY and int(msg.wParam) == HOTKEY_ID:
                    try:
                        self.callback()
                    except Exception:
                        _log("hotkey callback")
            try:
                user32.UnregisterHotKey(None, HOTKEY_ID)
            except Exception:
                pass
        except Exception:
            _log("hotkey listener")

    def stop(self) -> None:
        self.registered = False
        if self.thread_id:
            try:
                ctypes.windll.user32.PostThreadMessageW(int(self.thread_id), WM_QUIT, 0, 0)
            except Exception:
                pass


class TrayController:
    def __init__(self, *, url: str, open_dashboard, show_mini, quit_app):
        self.url = url
        self.open_dashboard = open_dashboard
        self.show_mini = show_mini
        self.quit_app = quit_app
        self.icon = None
        self.thread = None
        self.hotkey = None
        self._quitting = False

    def _safe(self, fn) -> None:
        try:
            fn()
        except Exception:
            _log("tray action")

    def _notify(self, text: str) -> None:
        try:
            self.icon.notify(text, "UE 续航")
        except Exception:
            pass

    def _show_dashboard(self, _icon=None, _item=None) -> None:
        self._safe(self.open_dashboard)

    def _show_mini(self, _icon=None, _item=None) -> None:
        self._safe(self.show_mini)

    def _toggle_autostart(self, _icon=None, _item=None) -> None:
        if startup is None:
            self._notify("缺少 startup 模块")
            return
        try:
            enabled = not startup.is_autostart_enabled()
            startup.set_autostart_enabled(enabled)
            self._notify("开机自启已开启" if enabled else "开机自启已关闭")
        except Exception as exc:
            _log("toggle autostart")
            self._notify("开机自启设置失败：" + str(exc))

    def _quit(self, _icon=None, _item=None) -> None:
        if self._quitting:
            return
        self._quitting = True
        try:
            self.stop()
        except Exception:
            pass
        try:
            self.quit_app()
        except Exception:
            _log("tray quit")

    def start(self) -> bool:
        if pystray is None or Image is None:
            return False
        image = _load_icon_image()
        if image is None:
            return False
        menu = pystray.Menu(
            pystray.MenuItem("显示仪表盘", self._show_dashboard, default=True),
            pystray.MenuItem("显示 Mini 悬浮条  Ctrl+Alt+U", self._show_mini),
            pystray.Menu.SEPARATOR,
            pystray.MenuItem("开机自启", self._toggle_autostart, checked=lambda item: bool(startup and startup.is_autostart_enabled())),
            pystray.Menu.SEPARATOR,
            pystray.MenuItem("退出 UE 续航", self._quit),
        )
        self.icon = pystray.Icon("ue-context-monitor", image, "UE 续航", menu)
        self.thread = threading.Thread(target=self.icon.run, name="ue-context-tray", daemon=True)
        self.thread.start()
        self.hotkey = HotkeyListener(self._show_mini)
        self.hotkey.start()
        return True

    def stop(self) -> None:
        hk, self.hotkey = self.hotkey, None
        if hk is not None:
            hk.stop()
        icon, self.icon = self.icon, None
        if icon is not None:
            try:
                icon.stop()
            except Exception:
                pass


def start_tray(*, url: str, open_dashboard, show_mini, quit_app) -> TrayController | None:
    if pystray is None or Image is None:
        return None
    try:
        controller = TrayController(url=url, open_dashboard=open_dashboard, show_mini=show_mini, quit_app=quit_app)
        return controller if controller.start() else None
    except Exception:
        _log("start tray")
        return None
