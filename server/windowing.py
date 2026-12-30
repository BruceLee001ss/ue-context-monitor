"""Small Win32 window helpers for the UE 续航 mini widget.

Only uses ctypes so it adds no dependency. Window titles:
  main Edge app window:  "UE 续航 · <project>"
  mini floating widget: "UE 续航 悬浮条"
"""

from __future__ import annotations

import ctypes
import os
import sys
from ctypes import wintypes

IS_WINDOWS = os.name == "nt"
DASHBOARD_PREFIX = "UE 续航 · "
MINI_TITLE = "UE 续航 悬浮条"

if IS_WINDOWS:
    _user32 = ctypes.WinDLL("user32", use_last_error=True)
    _kernel32 = ctypes.WinDLL("kernel32", use_last_error=True)
    _EnumProc = ctypes.WINFUNCTYPE(wintypes.BOOL, wintypes.HWND, wintypes.LPARAM)
    _user32.GetWindowTextLengthW.argtypes = [wintypes.HWND]
    _user32.GetWindowTextLengthW.restype = ctypes.c_int
    _user32.GetWindowTextW.argtypes = [wintypes.HWND, wintypes.LPWSTR, ctypes.c_int]
    _user32.GetWindowTextW.restype = ctypes.c_int
    _user32.IsWindowVisible.argtypes = [wintypes.HWND]
    _user32.IsWindowVisible.restype = wintypes.BOOL
    _user32.IsIconic.argtypes = [wintypes.HWND]
    _user32.IsIconic.restype = wintypes.BOOL
    _user32.ShowWindow.argtypes = [wintypes.HWND, ctypes.c_int]
    _user32.ShowWindow.restype = wintypes.BOOL
    _user32.SetForegroundWindow.argtypes = [wintypes.HWND]
    _user32.SetForegroundWindow.restype = wintypes.BOOL
    _user32.GetWindowRect.argtypes = [wintypes.HWND, ctypes.POINTER(wintypes.RECT)]
    _user32.GetWindowRect.restype = wintypes.BOOL
    _user32.MoveWindow.argtypes = [wintypes.HWND, ctypes.c_int, ctypes.c_int, ctypes.c_int, ctypes.c_int, wintypes.BOOL]
    _user32.MoveWindow.restype = wintypes.BOOL
    _user32.PostMessageW.argtypes = [wintypes.HWND, ctypes.c_uint, wintypes.WPARAM, wintypes.LPARAM]
    _user32.PostMessageW.restype = wintypes.BOOL
    _kernel32.OpenProcess.argtypes = [wintypes.DWORD, wintypes.BOOL, wintypes.DWORD]
    _kernel32.OpenProcess.restype = wintypes.HANDLE
    _kernel32.CloseHandle.argtypes = [wintypes.HANDLE]
    _kernel32.CloseHandle.restype = wintypes.BOOL
else:
    _user32 = None
    _kernel32 = None


def enable_dpi_awareness() -> None:
    """Make Tk render at native pixels instead of being bitmap-scaled by Windows."""
    if not IS_WINDOWS:
        return
    try:
        fn = ctypes.windll.user32.SetProcessDpiAwarenessContext
        fn.argtypes = [ctypes.c_void_p]
        fn.restype = ctypes.c_int
        if fn(ctypes.c_void_p(-4)):  # DPI_AWARENESS_CONTEXT_PER_MONITOR_AWARE_V2
            return
    except Exception:
        pass
    try:
        ctypes.windll.shcore.SetProcessDpiAwareness(2)  # PROCESS_PER_MONITOR_DPI_AWARE
        return
    except Exception:
        pass
    try:
        ctypes.windll.user32.SetProcessDPIAware()
    except Exception:
        pass


def _windows() -> list[tuple[int, str]]:
    if not IS_WINDOWS:
        return []
    found: list[tuple[int, str]] = []

    def cb(hwnd: int, lparam: int) -> bool:
        if not _user32.IsWindowVisible(hwnd):
            return True
        n = _user32.GetWindowTextLengthW(hwnd)
        if n > 0:
            buf = ctypes.create_unicode_buffer(n + 1)
            _user32.GetWindowTextW(hwnd, buf, n + 1)
            found.append((int(hwnd), buf.value))
        return True

    _user32.EnumWindows(_EnumProc(cb), 0)
    return found


def dashboard_window_info() -> list[tuple[int, str, bool]]:
    """Return (hwnd, title, is_minimized) for main UE 续航 app windows."""
    out: list[tuple[int, str, bool]] = []
    for hwnd, title in _windows():
        if (title.startswith(DASHBOARD_PREFIX) and not title.endswith((" - Google Chrome", " - Microsoft Edge"))) or title == "UE 续航":
            out.append((hwnd, title, bool(_user32.IsIconic(hwnd))))
    return out


def mini_window_info() -> list[tuple[int, str]]:
    return [(h, t) for h, t in _windows() if t == MINI_TITLE]


def minimize_dashboard_windows() -> int:
    if not IS_WINDOWS:
        return 0
    n = 0
    for hwnd, _title, minimized in dashboard_window_info():
        if not minimized:
            _user32.ShowWindow(hwnd, 6)  # SW_MINIMIZE
            n += 1
    return n


def restore_dashboard_windows() -> int:
    if not IS_WINDOWS:
        return 0
    found = dashboard_window_info()
    for hwnd, _title, _minimized in found:
        _user32.ShowWindow(hwnd, 9)  # SW_RESTORE
        _user32.SetForegroundWindow(hwnd)
    return len(found)


def focus_mini_window() -> bool:
    if not IS_WINDOWS:
        return False
    found = mini_window_info()
    for hwnd, _title in found:
        _user32.ShowWindow(hwnd, 9)
        _user32.SetForegroundWindow(hwnd)
    return bool(found)


def is_pid_alive(pid: int) -> bool:
    if not IS_WINDOWS or not pid:
        return False
    handle = _kernel32.OpenProcess(0x1000, False, int(pid))  # PROCESS_QUERY_LIMITED_INFORMATION
    if not handle:
        return False
    try:
        code = wintypes.DWORD()
        if _kernel32.GetExitCodeProcess(handle, ctypes.byref(code)):
            return code.value == 259  # STILL_ACTIVE
        return True
    finally:
        _kernel32.CloseHandle(handle)


def set_rounded_corners(hwnd: int, border_rgb: tuple[int, int, int] | None = None) -> bool:
    """Windows 11: let DWM draw smooth rounded corners (and an optional border)."""
    if not IS_WINDOWS:
        return False
    if sys.getwindowsversion().build < 22000:  # Windows 10 has no DWM corner preference
        return False
    try:
        dwmapi = ctypes.WinDLL("dwmapi", use_last_error=True)
        pref = ctypes.c_int(2)  # DWMWCP_ROUND
        hr = dwmapi.DwmSetWindowAttribute(wintypes.HWND(hwnd), 33, ctypes.byref(pref), ctypes.sizeof(pref))
        if hr != 0:
            return False
        if border_rgb is not None:
            r, g, b = border_rgb
            color = ctypes.c_uint(r | (g << 8) | (b << 16))  # COLORREF is 0x00BBGGRR
            dwmapi.DwmSetWindowAttribute(wintypes.HWND(hwnd), 34, ctypes.byref(color), ctypes.sizeof(color))
        return True
    except Exception:
        return False


def get_virtual_screen() -> tuple[int, int, int, int]:
    if not IS_WINDOWS:
        return (0, 0, 1920, 1080)
    gsm = _user32.GetSystemMetrics
    return (gsm(76), gsm(77), gsm(78), gsm(79))  # X, Y, CX, CY


def get_cursor_pos() -> tuple[int, int]:
    if not IS_WINDOWS:
        return (0, 0)
    pt = wintypes.POINT()
    _user32.GetCursorPos(ctypes.byref(pt))
    return (pt.x, pt.y)


def get_monitor_work_area(x: int, y: int) -> tuple[int, int, int, int]:
    """Work area (left, top, width, height) of the monitor containing (x, y)."""
    if not IS_WINDOWS:
        return (0, 0, 1920, 1080)

    class MONITORINFO(ctypes.Structure):
        _fields_ = [
            ("cbSize", wintypes.DWORD),
            ("rcMonitor", wintypes.RECT),
            ("rcWork", wintypes.RECT),
            ("dwFlags", wintypes.DWORD),
        ]

    _user32.MonitorFromPoint.restype = wintypes.HANDLE
    hmon = _user32.MonitorFromPoint(wintypes.POINT(x, y), 2)  # MONITOR_DEFAULTTONEAREST
    info = MONITORINFO()
    info.cbSize = ctypes.sizeof(MONITORINFO)
    if hmon and _user32.GetMonitorInfoW(hmon, ctypes.byref(info)):
        r = info.rcWork
        return (r.left, r.top, r.right - r.left, r.bottom - r.top)
    return get_virtual_screen()


def get_window_rect(hwnd: int) -> tuple[int, int, int, int] | None:
    """Return (x, y, width, height) of a top-level window."""
    if not IS_WINDOWS:
        return None
    rect = wintypes.RECT()
    if not _user32.GetWindowRect(hwnd, ctypes.byref(rect)):
        return None
    return (int(rect.left), int(rect.top), int(rect.right - rect.left), int(rect.bottom - rect.top))


def set_window_rect(hwnd: int, x: int, y: int, width: int, height: int, show: bool = True) -> bool:
    """Move/resize a window (and restore it first if requested)."""
    if not IS_WINDOWS:
        return False
    try:
        if show:
            _user32.ShowWindow(hwnd, 9)  # SW_RESTORE
        return bool(_user32.MoveWindow(hwnd, int(x), int(y), int(width), int(height), True))
    except Exception:
        return False


def close_ue_windows() -> int:
    """Ask real app-mode dashboard windows and the mini widget to close.

    Use the same title filtering as the rest of the app so ordinary browser
    tabs that happen to show the dashboard are never closed by tray quit.
    """
    if not IS_WINDOWS:
        return 0
    n = 0
    targets = [hwnd for hwnd, _title, _minimized in dashboard_window_info()]
    targets += [hwnd for hwnd, _title in mini_window_info()]
    for hwnd in targets:
        if _user32.PostMessageW(hwnd, 0x0010, 0, 0):  # WM_CLOSE
            n += 1
    return n


if __name__ == "__main__":
    print("dashboard:", dashboard_window_info())
    print("mini:", mini_window_info())
    print("virtual screen:", get_virtual_screen())
    print("cursor:", get_cursor_pos())
    print("work area:", get_monitor_work_area(*get_cursor_pos()))
