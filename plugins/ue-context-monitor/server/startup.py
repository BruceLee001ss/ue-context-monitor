"""Windows logon auto-start registration for the UE 续航 desktop shell.

Only writes the per-user HKCU Run value (never needs admin). The command starts
the tray-only server, so no dashboard window pops up at logon time.
"""
from __future__ import annotations

import os
import sys
from pathlib import Path

PLUGIN_ROOT = Path(__file__).resolve().parent.parent
RUN_KEY = r"Software\Microsoft\Windows\CurrentVersion\Run"
VALUE_NAME = "UEContextMonitor"


def _pythonw_path() -> str:
    exe = Path(sys.executable)
    if os.name == "nt":
        candidate = exe.with_name("pythonw.exe")
        if candidate.exists():
            return str(candidate)
    return str(exe)


def command_line() -> str:
    script = PLUGIN_ROOT / "server" / "dashboard_server.py"
    return f'"{_pythonw_path()}" "{script}" --tray --no-browser'


def is_autostart_enabled() -> bool:
    if os.name != "nt":
        return False
    try:
        import winreg
        with winreg.OpenKey(winreg.HKEY_CURRENT_USER, RUN_KEY) as key:
            value, _kind = winreg.QueryValueEx(key, VALUE_NAME)
        return bool(str(value or "").strip())
    except OSError:
        return False


def set_autostart_enabled(enabled: bool) -> None:
    if os.name != "nt":
        raise RuntimeError("开机自启只支持 Windows。")
    import winreg
    if enabled:
        with winreg.CreateKeyEx(winreg.HKEY_CURRENT_USER, RUN_KEY, 0, winreg.KEY_SET_VALUE) as key:
            winreg.SetValueEx(key, VALUE_NAME, 0, winreg.REG_SZ, command_line())
    else:
        try:
            with winreg.OpenKey(winreg.HKEY_CURRENT_USER, RUN_KEY, 0, winreg.KEY_SET_VALUE) as key:
                winreg.DeleteValue(key, VALUE_NAME)
        except FileNotFoundError:
            pass
        except OSError:
            pass


def status() -> dict:
    return {"enabled": is_autostart_enabled(), "command": command_line()}
