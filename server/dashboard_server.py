#!/usr/bin/env python3
"""Standalone localhost server for UE 续航.

The same dashboard.html is used by the MCP App inside Codex and by this
standalone window. In standalone mode the page calls /api/tool instead of the
MCP Apps postMessage bridge. Binds loopback only.
"""

from __future__ import annotations

import argparse
import json
import os
import shutil
import subprocess
import sys
import threading
import time
import urllib.parse
import urllib.request
import webbrowser
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
from pathlib import Path

HERE = Path(__file__).resolve().parent
PLUGIN_ROOT = HERE.parent
sys.path.insert(0, str(HERE))
import ue_context_monitor as core  # noqa: E402
import windowing  # noqa: E402

DASHBOARD_PATH = HERE / "dashboard.html"
APP_ID = "ue-context-monitor-dashboard"
DEFAULT_PORT = 8877
MAX_BODY = 45 * 1024 * 1024  # includes base64 image uploads from the UI
PENDING_PROJECT_FILE = core.DATA_HOME / "pending_project.json"
WINDOW_STATE_FILE = core.DATA_HOME / "window_state.json"


def _minimize_after_mini_ready(timeout: float = 3.0) -> None:
    """Only minimize the main window once the mini window is actually on screen."""
    deadline = time.monotonic() + timeout
    while time.monotonic() < deadline:
        try:
            if windowing.mini_window_info():
                windowing.minimize_dashboard_windows()
                return
        except Exception:
            pass
        time.sleep(0.06)


def start_mini_widget(project: str, port: int) -> dict:
    """Start the always-on-top mini pill and minimize the main app window."""
    project = core.canonical_project(project)
    if not project:
        raise ValueError("project_path required")

    if windowing.mini_window_info():
        windowing.focus_mini_window()
        threading.Thread(target=_minimize_after_mini_ready, daemon=True).start()
        return {"ok": True, "project": project, "already": True}

    exe = Path(sys.executable)
    pyw = exe.with_name("pythonw.exe")
    if os.name == "nt" and pyw.exists():
        exe = pyw
    cmd = [str(exe), str(HERE / "mini_widget.py"), "--project", project, "--port", str(port)]
    flags = 0
    if os.name == "nt":
        flags = 0x00000008 | 0x00000200
    subprocess.Popen(
        cmd, cwd=str(PLUGIN_ROOT), stdin=subprocess.DEVNULL, stdout=subprocess.DEVNULL,
        stderr=subprocess.DEVNULL, creationflags=flags,
    )
    threading.Thread(target=_minimize_after_mini_ready, daemon=True).start()
    return {"ok": True, "project": project, "already": False}


class Handler(BaseHTTPRequestHandler):
    server_version = "UEContextMonitor/0.8.10"
    protocol_version = "HTTP/1.1"

    def log_message(self, fmt, *args):  # keep the server quiet
        pass

    def _send(self, status: int, body: bytes, ctype: str, extra: dict | None = None):
        self.send_response(status)
        self.send_header("Content-Type", ctype)
        self.send_header("Content-Length", str(len(body)))
        self.send_header("Cache-Control", "no-store")
        if extra:
            for k, v in extra.items():
                self.send_header(k, v)
        self.end_headers()
        try:
            self.wfile.write(body)
        except (BrokenPipeError, ConnectionResetError):
            pass

    def _json(self, status: int, value) -> None:
        self._send(status, json.dumps(value, ensure_ascii=False).encode("utf-8"), "application/json; charset=utf-8")

    def do_GET(self) -> None:
        parsed = urllib.parse.urlsplit(self.path)
        path = parsed.path
        if path in ("/", "/index.html"):
            try:
                text = DASHBOARD_PATH.read_text(encoding="utf-8")
            except Exception as exc:
                self._json(500, {"error": f"dashboard.html 读取失败：{exc}"})
                return
            self._send(200, text.encode("utf-8"), "text/html; charset=utf-8")
            return
        if path == "/api/ping":
            self._json(200, {"app": APP_ID, "version": core.SERVER_VERSION})
            return
        if path == "/api/pending_project":
            try:
                data = json.loads(PENDING_PROJECT_FILE.read_text(encoding="utf-8"))
                project = data.get("project") if isinstance(data, dict) else None
                at = float(data.get("at") or 0) if isinstance(data, dict) else 0
                try:
                    PENDING_PROJECT_FILE.unlink()
                except OSError:
                    pass
                if project and (time.time() - at) <= 30:
                    self._json(200, {"project": project})
                else:
                    self._json(200, {"project": None})
            except Exception:
                self._json(200, {"project": None})
            return
        if path == "/api/status":
            try:
                q = urllib.parse.parse_qs(parsed.query)
                project = q.get("project_path", [None])[0]
                session = q.get("session_id", [None])[0]
                self._json(200, core.build_status(project, session))
            except Exception as exc:
                self._json(500, {"ok": False, "error": "status_failed", "message": str(exc)})
            return
        if path == "/favicon.ico":
            self.send_response(204)
            self.end_headers()
            return
        self._json(404, {"error": "not found"})

    def do_POST(self) -> None:
        parsed = urllib.parse.urlsplit(self.path)
        if parsed.path not in ("/api/tool", "/api/mini"):
            self._json(404, {"error": "not found"})
            return
        try:
            length = int(self.headers.get("Content-Length") or "0")
        except ValueError:
            length = 0
        if length <= 0:
            self._json(400, {"error": "empty request"})
            return
        if length > MAX_BODY:
            self._json(413, {"error": "request too large"})
            return
        try:
            msg = json.loads(self.rfile.read(length).decode("utf-8"))
        except Exception as exc:
            self._json(400, {"error": f"invalid JSON: {exc}"})
            return
        if not isinstance(msg, dict):
            self._json(400, {"error": "object required"})
            return
        if parsed.path == "/api/mini":
            try:
                project = core.canonical_project(msg.get("project_path"))
                if not project:
                    self._json(400, {"error": "project_path required"})
                    return
                if msg.get("only_if_minimized"):
                    info = windowing.dashboard_window_info()
                    if not info or any(not minimized for _h, _t, minimized in info):
                        self._json(200, {"ok": False, "skipped": "not_minimized", "project": project})
                        return
                self._json(200, start_mini_widget(project, int(self.server.server_address[1])))
            except Exception as exc:
                self._json(500, {"error": f"mini widget failed: {exc}"})
            return
        if not isinstance(msg.get("name"), str):
            self._json(400, {"error": "name required"})
            return
        try:
            result = core.handle_tool(msg["name"], msg.get("arguments") if isinstance(msg.get("arguments"), dict) else {})
            self._json(200, result)
        except Exception as exc:
            self._json(500, {"error": f"tool failed: {exc}"})


def is_our_server(port: int) -> bool:
    try:
        with urllib.request.urlopen(f"http://127.0.0.1:{port}/api/ping", timeout=0.8) as r:
            value = json.loads(r.read().decode("utf-8"))
            return value.get("app") == APP_ID
    except Exception:
        return False


def find_browser(prefer: str = "auto") -> str | None:
    env_exe = os.environ.get("UE_CONTEXT_MONITOR_BROWSER")
    if env_exe and Path(env_exe).exists():
        return env_exe
    paths: list[Path] = []
    if prefer in ("auto", "edge"):
        paths += [
            Path(os.environ.get("ProgramFiles(x86)", r"C:\Program Files (x86)")) / "Microsoft/Edge/Application/msedge.exe",
            Path(os.environ.get("ProgramFiles", r"C:\Program Files")) / "Microsoft/Edge/Application/msedge.exe",
        ]
    if prefer in ("auto", "chrome"):
        paths += [
            Path(os.environ.get("ProgramFiles", r"C:\Program Files")) / "Google/Chrome/Application/chrome.exe",
            Path(os.environ.get("ProgramFiles(x86)", r"C:\Program Files (x86)")) / "Google/Chrome/Application/chrome.exe",
        ]
    for p in paths:
        if p.exists():
            return str(p)
    for name in ("msedge", "chrome"):
        found = shutil.which(name)
        if found:
            return found
    return None


def _load_window_state() -> tuple[int, int, int, int] | None:
    try:
        data = json.loads(WINDOW_STATE_FILE.read_text(encoding="utf-8"))
        x, y, w, h = (int(data[k]) for k in ("x", "y", "w", "h"))
        if w >= 600 and h >= 400:
            return (x, y, w, h)
    except Exception:
        pass
    return None


def _save_window_state(rect: tuple[int, int, int, int]) -> None:
    try:
        WINDOW_STATE_FILE.parent.mkdir(parents=True, exist_ok=True)
        tmp = WINDOW_STATE_FILE.with_name(WINDOW_STATE_FILE.name + ".tmp")
        tmp.write_text(json.dumps({"x": rect[0], "y": rect[1], "w": rect[2], "h": rect[3]}), encoding="utf-8")
        os.replace(tmp, WINDOW_STATE_FILE)
    except Exception:
        pass


def _watch_window_state() -> None:
    last = None
    while True:
        try:
            for hwnd, _title, minimized in windowing.dashboard_window_info():
                if minimized:
                    continue
                rect = windowing.get_window_rect(hwnd)
                if rect and rect[2] >= 600 and rect[3] >= 400 and rect != last:
                    _save_window_state(rect)
                    last = rect
                break
        except Exception:
            pass
        time.sleep(1.5)


def _position_new_window(saved: tuple[int, int, int, int]) -> None:
    deadline = time.time() + 5.0
    while time.time() < deadline:
        try:
            info = windowing.dashboard_window_info()
            if info:
                hwnd = info[0][0]
                vx, vy, vw, vh = windowing.get_virtual_screen()
                w = max(640, min(saved[2], vw))
                h = max(400, min(saved[3], vh))
                x = max(vx + 20, min(saved[0], vx + max(20, vw - w - 20)))
                y = max(vy + 20, min(saved[1], vy + max(20, vh - h - 20)))
                windowing.set_window_rect(hwnd, x, y, w, h)
                return
        except Exception:
            pass
        time.sleep(0.1)


def open_window(url: str, prefer: str = "auto") -> bool:
    # Single-instance: focus the existing dashboard window instead of spawning
    # another Edge app window. Project switching goes through pending_project.
    try:
        if windowing.dashboard_window_info():
            windowing.restore_dashboard_windows()
            return True
    except Exception:
        pass
    exe = find_browser(prefer)
    if exe:
        try:
            # Edge/Chrome app window: no address bar or tabs.
            subprocess.Popen(
                [exe, f"--app={url}", "--new-window", "--window-size=1400,900"],
                stdout=subprocess.DEVNULL,
                stderr=subprocess.DEVNULL,
            )
            saved = _load_window_state()
            if saved:
                threading.Thread(target=_position_new_window, args=(saved,), daemon=True).start()
            return True
        except Exception:
            pass
    try:
        webbrowser.open(url)
        return True
    except Exception:
        return False


def main() -> int:
    try:
        sys.stdout.reconfigure(encoding="utf-8")
    except Exception:
        pass
    ap = argparse.ArgumentParser(description="UE 续航 — standalone window")
    ap.add_argument("--port", type=int, default=int(os.environ.get("UE_CONTEXT_MONITOR_DASHBOARD_PORT", str(DEFAULT_PORT))))
    ap.add_argument("--no-browser", action="store_true")
    ap.add_argument("--browser", choices=["auto", "edge", "chrome"], default="auto")
    ap.add_argument("--project", help="当前项目目录；作为 ?project= 传给独立窗口 UI")
    ap.add_argument("--tray", action="store_true", help="同时启动系统托盘图标（配合 --no-browser 可只驻留托盘）")
    args = ap.parse_args()

    # If this app is already serving, focus it (single-instance) and ask it to
    # switch to the requested project through the pending_project file.
    if is_our_server(args.port):
        if args.project:
            try:
                PENDING_PROJECT_FILE.write_text(
                    json.dumps({"project": args.project, "at": time.time()}, ensure_ascii=False),
                    encoding="utf-8",
                )
            except Exception:
                pass
        url = f"http://127.0.0.1:{args.port}/"
        if args.project:
            url += "?" + urllib.parse.urlencode({"project": args.project})
        print(f"UE 续航 独立窗口已在运行：{url}")
        if not args.no_browser:
            open_window(url, args.browser)
        return 0

    server = None
    for port in range(args.port, args.port + 20):
        try:
            server = ThreadingHTTPServer(("127.0.0.1", port), Handler)
            break
        except OSError:
            continue
    if server is None:
        print(f"找不到可用端口（{args.port}–{args.port + 19}）。")
        return 1
    try:
        PENDING_PROJECT_FILE.unlink()
    except OSError:
        pass

    url = f"http://127.0.0.1:{server.server_address[1]}/"
    if args.project:
        url += "?" + urllib.parse.urlencode({"project": args.project})
    print(f"UE 续航 独立窗口：{url}")
    print("关闭这个控制台或在终端按 Ctrl+C 可以停止独立窗口服务。")
    if not args.no_browser:
        open_window(url, args.browser)
    threading.Thread(target=_watch_window_state, daemon=True).start()
    tray = None
    if args.tray:
        try:
            import tray_app
            def _tray_show_mini():
                project = core.canonical_project(None)
                if not project:
                    raise RuntimeError("没有可用的 UE 项目")
                start_mini_widget(project, int(server.server_address[1]))
            def _tray_quit():
                try:
                    windowing.close_ue_windows()
                except Exception:
                    pass
                try:
                    server.shutdown()
                except Exception:
                    pass
            tray = tray_app.start_tray(url=url, open_dashboard=lambda: open_window(url, args.browser),
                                      show_mini=_tray_show_mini, quit_app=_tray_quit)
        except Exception:
            tray = None
    try:
        server.serve_forever()
    except KeyboardInterrupt:
        pass
    finally:
        if tray is not None:
            try:
                tray.stop()
            except Exception:
                pass
        server.server_close()
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
