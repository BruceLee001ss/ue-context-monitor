#!/usr/bin/env python3
"""UE 续航 — always-on-top mini floating widget (Windows).

Launched by dashboard_server's /api/mini endpoint (or directly with --project).
Draws a compact rounded pill with the app icon, token percentage, remaining
tokens and a progress bar. Hovering expands it into a detail panel. Drag it
anywhere; the position is remembered. Clicking the bar restores the main
window. The widget closes itself when the main window is restored by other
means (e.g. the taskbar).
"""

from __future__ import annotations

import argparse
import atexit
import ctypes
import json
import math
import os
import subprocess
import sys
import time
from pathlib import Path

import tkinter as tk
import tkinter.font as tkfont
from PIL import Image, ImageTk

HERE = Path(__file__).resolve().parent
ROOT = HERE.parent
sys.path.insert(0, str(HERE))
import ue_context_monitor as core  # noqa: E402
import windowing  # noqa: E402

W, H = 438, 64
H_FULL = 168
SCALE = 1.0
BG = "#FFFFFF"
BORDER = "#E5E5EA"
TRACK = "#E9E9ED"
TEXT = "#1C1C1E"
MUTED = "#8E8E93"
ACCENT = "#007AFF"
PILL = "#F2F2F7"
PILL_HOVER = "#E5E5EA"
DIVIDER = "#E5E5EA"
PCT_COLOR = "#248A3D"
LEVEL_COLORS = {"ok": "#34C759", "warn": "#FF9F0A", "danger": "#FF3B30"}
CHROMA = "#010203"  # transparent-color key used only by the Windows 10 fallback
LOCK_FILE = core.DATA_HOME / "mini-widget.lock"
POS_FILE = core.DATA_HOME / "mini-window.json"
ICON_FILE = ROOT / "assets" / "icon-128.png"
ICON_ICO = ROOT / "assets" / "icon.ico"


def _dp(v: float) -> int:
    """Logical 96-dpi units → physical pixels at the current window DPI."""
    return int(round(v * SCALE))


def _hexmix(a: str, b: str, t: float) -> str:
    t = max(0.0, min(1.0, t))
    aa = [int(a[i:i + 2], 16) for i in (1, 3, 5)]
    bb = [int(b[i:i + 2], 16) for i in (1, 3, 5)]
    return "#" + "".join(f"{round(aa[i] + (bb[i] - aa[i]) * t):02X}" for i in range(3))


def _rounded(c: tk.Canvas, x1: float, y1: float, x2: float, y2: float, r: float, **kw):
    """Polygon approximation of a rounded rectangle (Canvas has no arcs)."""
    pts: list[float] = []
    corners = [
        (x1 + r, y1 + r, 180, 270),
        (x2 - r, y1 + r, 270, 360),
        (x2 - r, y2 - r, 0, 90),
        (x1 + r, y2 - r, 90, 180),
    ]
    for cx, cy, a0, a1 in corners:
        for i in range(13):
            a = math.radians(a0 + (a1 - a0) * i / 12)
            pts += [cx + math.cos(a) * r, cy + math.sin(a) * r]
    return c.create_polygon(pts, **kw)


class Mini:
    def __init__(self, project: str, port: int):
        global W, H, H_FULL, SCALE
        self.project = project
        self.port = port
        windowing.enable_dpi_awareness()
        self.root = tk.Tk()
        try:
            dpi = float(self.root.winfo_fpixels("1i"))
        except Exception:
            dpi = 96.0
        SCALE = max(1.0, dpi / 96.0)
        self.scale = SCALE
        W, H, H_FULL = _dp(438), _dp(64), _dp(168)
        self.root.title(windowing.MINI_TITLE)
        try:
            self.root.iconbitmap(str(ICON_ICO))
        except tk.TclError:
            pass
        self.root.configure(bg=BG)
        self.root.overrideredirect(True)
        self.root.resizable(False, False)
        try:
            self.root.wm_attributes("-toolwindow", True)
        except tk.TclError:
            pass
        self.root.wm_attributes("-topmost", True)

        self.canvas = tk.Canvas(self.root, width=W, height=H, bg=BG, highlightthickness=0, bd=0)
        self.canvas.pack()

        self.hover = {"close": 0.0}
        self.hover_target = {"close": 0.0}
        self.hover_job = None
        self.open_cur = 0.0
        self.open_target = 0.0
        self.open_job = None
        self.bar_cur = 0.0
        self.bar_target = 0.0
        self.bar_job = None
        self._pos_x = 0
        self._pos_y = 0
        self._intro_start = time.monotonic()

        self._build_canvas()
        self._restore_position()
        self.closing = False
        self.started = time.monotonic()
        self.drag = None

        self.root.update_idletasks()
        if os.environ.get("UE_CONTEXT_MONITOR_LEGACY_ROUND") == "1" or not self._apply_native_rounding():
            self._enable_legacy_rounding()
        self.root.wm_attributes("-alpha", 0.0)
        self.root.geometry(f"{W}x{H}+{self._pos_x}+{self._pos_y + 6}")
        self.root.after(16, self._intro_tick)
        self.root.after(80, self.poll)
        atexit.register(self._cleanup)
        self.root.mainloop()

    # -- layout ----------------------------------------------------------
    def _build_canvas(self):
        c = self.canvas

        try:
            icon_px = _dp(38)
            img = Image.open(ICON_FILE).convert("RGBA").resize((icon_px, icon_px), Image.Resampling.LANCZOS)
            self.icon_photo = ImageTk.PhotoImage(img)
            c.create_image(_dp(14), _dp(13), anchor="nw", image=self.icon_photo)
        except Exception:
            c.create_oval(_dp(14), _dp(14), _dp(46), _dp(46), fill="#0A84FF", outline="")

        self.f_title = tkfont.Font(family="Microsoft YaHei UI", size=-_dp(11), weight="bold")
        self.f_big = tkfont.Font(family="Segoe UI", size=-_dp(24), weight="bold")
        self.f_small = tkfont.Font(family="Microsoft YaHei UI", size=-_dp(10))
        self.f_btn = tkfont.Font(family="Microsoft YaHei UI", size=-_dp(10), weight="bold")
        self.f_close = tkfont.Font(family="Segoe UI", size=-_dp(15))

        self.title_item = c.create_text(_dp(59), _dp(13), anchor="w", text="UE 续航", fill="#6C6C70", font=self.f_title)
        self.pct_item = c.create_text(_dp(59), _dp(34), anchor="w", text="—", fill=PCT_COLOR, font=self.f_big)
        self.rem_item = c.create_text(_dp(170), _dp(36), anchor="w", text="", fill=MUTED, font=self.f_small)

        # Progress line (track + fill).
        self.track_item = c.create_line(_dp(58), _dp(53), _dp(314), _dp(53), width=max(1, _dp(4)), capstyle=tk.ROUND, fill=TRACK)
        self.fill_item = c.create_line(_dp(58), _dp(53), _dp(58), _dp(53), width=max(1, _dp(4)), capstyle=tk.ROUND, fill="#34C759")

        # Inline hint instead of an 展开 button: the whole pill tells the story on hover.
        self.hint_item = c.create_text(_dp(357), _dp(32), text="悬停看详情", fill="#C7C7CC", font=self.f_small)
        # Close (just dismiss the pill; the main window stays in the taskbar).
        self.close_txt = c.create_text(_dp(416), _dp(31), text="×", fill=MUTED, font=self.f_close, tags=("interactive", "close"))
        c.create_rectangle(_dp(404), _dp(12), _dp(405), _dp(52), fill=DIVIDER, outline="")  # thin divider

        c.tag_bind("close", "<Enter>", lambda e: self._hover("close", True))
        c.tag_bind("close", "<Leave>", lambda e: self._hover("close", False))
        c.tag_bind("close", "<ButtonRelease-1>", lambda e: self.close())
        c.bind("<Enter>", lambda e: self._set_open(True))
        c.bind("<Leave>", lambda e: self._set_open(False))
        c.bind("<ButtonPress-1>", self._press)
        c.bind("<B1-Motion>", self._drag_move)
        c.bind("<ButtonRelease-1>", self._release)

        # Hover-only details, clipped while the window height is 64.
        c.create_line(_dp(16), H, W - _dp(16), H, fill=DIVIDER)
        self.detail_1 = c.create_text(_dp(58), _dp(83), anchor="w", text="", fill="#6C6C70", font=self.f_small)
        self.detail_2 = c.create_text(_dp(58), _dp(104), anchor="w", text="", fill="#6C6C70", font=self.f_small)
        self.detail_3 = c.create_text(_dp(58), _dp(125), anchor="w", text="", fill="#6C6C70", font=self.f_small)
        self.detail_hint = c.create_text(_dp(58), _dp(148), anchor="w", text="单击恢复主窗口　·　按住拖动　·　移开收起", fill=MUTED, font=self.f_small)

    def _hover(self, tag: str, on: bool):
        self.hover_target[tag] = 1.0 if on else 0.0
        try:
            self.canvas.config(cursor="hand2" if on else "")
        except tk.TclError:
            pass
        if self.hover_job is None:
            self.hover_job = self.root.after(16, self._hover_tick)

    def _hover_tick(self):
        self.hover_job = None
        done = True
        for tag in ("close",):
            cur = self.hover[tag]
            target = self.hover_target[tag]
            nxt = cur + (target - cur) * 0.35
            if abs(target - nxt) < 0.02:
                nxt = target
            else:
                done = False
            self.hover[tag] = nxt
            try:
                self.canvas.itemconfig(self.close_txt, fill=_hexmix(MUTED, TEXT, nxt))
            except tk.TclError:
                return
        if not done:
            self.hover_job = self.root.after(16, self._hover_tick)

    def _set_open(self, on: bool):
        # Moving the window under the pointer generates stray Enter/Leave
        # events; keep the current height locked while a drag is in progress.
        if self.drag is not None:
            return
        self.open_target = 1.0 if on else 0.0
        if self.open_job is None:
            self.open_job = self.root.after(16, self._open_tick)

    def _open_tick(self):
        self.open_job = None
        cur, target = self.open_cur, self.open_target
        nxt = cur + (target - cur) * 0.28
        if abs(target - nxt) < 0.002:
            nxt = target
        self.open_cur = nxt
        h = round(H + (H_FULL - H) * nxt)
        try:
            self.canvas.configure(height=h)
            self.root.geometry(f"{W}x{h}+{self.root.winfo_x()}+{self.root.winfo_y()}")
            self.canvas.itemconfig(self.hint_item, fill=_hexmix("#C7C7CC", BG, nxt))
        except tk.TclError:
            return
        if nxt != target:
            self.open_job = self.root.after(16, self._open_tick)

    def _apply_native_rounding(self) -> bool:
        """Win11 DWM gives antialiased corners; Tk polygon corners are jagged."""
        try:
            fn = ctypes.windll.user32.GetAncestor
            fn.restype = ctypes.c_void_p
            fn.argtypes = [ctypes.c_void_p, ctypes.c_uint]
            hwnd = fn(int(self.root.winfo_id()), 2)  # GA_ROOT
            if not hwnd:
                items = windowing.mini_window_info()
                hwnd = items[0][0] if items else 0
            if hwnd:
                return windowing.set_rounded_corners(int(hwnd), border_rgb=(229, 229, 234))
        except Exception:
            pass
        return False

    def _enable_legacy_rounding(self):
        """Windows 10 fallback: colour-key transparency + rounded polygon paint."""
        try:
            self.root.wm_attributes("-transparentcolor", CHROMA)
            self.root.configure(bg=CHROMA)
            self.canvas.configure(bg=CHROMA)
            outer = _rounded(self.canvas, 0.5 * SCALE, 0.5 * SCALE, W - 0.5 * SCALE, H - 0.5 * SCALE, 20 * SCALE, fill=BORDER, outline=BORDER)
            inner = _rounded(self.canvas, 1.5 * SCALE, 1.5 * SCALE, W - 1.5 * SCALE, H - 1.5 * SCALE, 19 * SCALE, fill=BG, outline=BG)
            self.canvas.tag_lower(inner)
            self.canvas.tag_lower(outer)
        except tk.TclError:
            pass

    def _intro_tick(self):
        if self.closing:
            return
        t = min(1.0, (time.monotonic() - self._intro_start) / 0.18)
        e = 1.0 - (1.0 - t) ** 3
        try:
            self.root.wm_attributes("-alpha", max(0.02, e))
            self.root.geometry(f"{W}x{H}+{self._pos_x}+{self._pos_y + round((1.0 - e) * 6 * SCALE)}")
        except tk.TclError:
            return
        if t < 1.0:
            self.root.after(16, self._intro_tick)

    # -- positioning -----------------------------------------------------
    def _restore_position(self):
        x = y = None
        try:
            data = json.loads(POS_FILE.read_text(encoding="utf-8"))
            x, y = int(data["x"]), int(data["y"])
            saved_scale = float(data.get("scale") or 1.0)
            if abs(saved_scale - SCALE) > 0.01:
                # Old versions were DPI-unaware and saved logical coordinates.
                x, y = round(x * SCALE / saved_scale), round(y * SCALE / saved_scale)
        except Exception:
            pass
        vsx, vsy, vsw, vsh = windowing.get_virtual_screen()
        if x is None or y is None or not (vsx <= x <= vsx + vsw - W and vsy <= y <= vsy + vsh - H):
            cx, cy = windowing.get_cursor_pos()
            wx, wy, ww, wh = windowing.get_monitor_work_area(cx, cy)
            x, y = wx + (ww - W) // 2, wy + _dp(22)
        self._pos_x, self._pos_y = int(x), int(y)
        self.root.geometry(f"{W}x{H}+{self._pos_x}+{self._pos_y}")

    def _save_position(self):
        try:
            POS_FILE.parent.mkdir(parents=True, exist_ok=True)
            POS_FILE.write_text(json.dumps({
                "x": self.root.winfo_x(), "y": self.root.winfo_y(), "scale": round(SCALE, 4),
            }), encoding="utf-8")
        except Exception:
            pass

    # -- dragging --------------------------------------------------------
    def _interactive_at(self, x: int, y: int) -> bool:
        for item in self.canvas.find_overlapping(x, y, x, y):
            if "close" in self.canvas.gettags(item):
                return True
        return False

    def _press(self, e):
        if self._interactive_at(e.x, e.y):
            self.drag = None
            return
        self.drag = (
            e.x_root - self.root.winfo_x(), e.y_root - self.root.winfo_y(),
            False, e.x_root, e.y_root,
        )
        try:
            self.canvas.configure(cursor="fleur")
        except tk.TclError:
            pass
        self.root.lift()

    def _drag_move(self, e):
        if not self.drag:
            return
        dx, dy, moved, sx, sy = self.drag
        if not moved and abs(e.x_root - sx) < _dp(5) and abs(e.y_root - sy) < _dp(5):
            return  # a slightly shaky click is still a click
        nx, ny = e.x_root - dx, e.y_root - dy
        vsx, vsy, vsw, vsh = windowing.get_virtual_screen()
        nx = max(vsx - W + _dp(80), min(nx, vsx + vsw - _dp(80)))
        ny = max(vsy, min(ny, vsy + vsh - _dp(30)))
        h = H_FULL if self.open_target > 0.5 else H
        self.root.geometry(f"{W}x{h}+{int(nx)}+{int(ny)}")
        self._pos_x, self._pos_y = int(nx), int(ny)
        self.drag = (dx, dy, True, sx, sy)

    def _release(self, _e):
        if self.drag:
            moved = self.drag[2]
            self.drag = None
            try:
                self.canvas.configure(cursor="")
            except tk.TclError:
                pass
            if moved:
                self._save_position()
                # Reconcile hover state after the drag (Enter/Leave were locked).
                self._set_open(self._pointer_inside())
            else:
                self.expand()
            return
        self.drag = None

    def _pointer_inside(self) -> bool:
        try:
            px, py = self.root.winfo_pointerxy()
            return (self.root.winfo_x() <= px < self.root.winfo_x() + W
                    and self.root.winfo_y() <= py < self.root.winfo_y() + self.root.winfo_height())
        except tk.TclError:
            return False

    # -- actions ---------------------------------------------------------
    def expand(self):
        if self.closing:
            return
        self._save_position()
        restored = windowing.restore_dashboard_windows()
        if restored == 0:
            self._open_main_window()
        self.close("expand")

    def _open_main_window(self):
        exe = Path(sys.executable)
        pyw = exe.with_name("pythonw.exe")
        if os.name == "nt" and pyw.exists():
            exe = pyw
        args = [str(exe), str(HERE / "dashboard_server.py"), "--project", self.project]
        if self.port:
            args += ["--port", str(self.port)]
        flags = 0
        if os.name == "nt":
            flags = 0x00000008 | 0x00000200
        try:
            subprocess.Popen(args, cwd=str(ROOT), stdin=subprocess.DEVNULL, stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL, creationflags=flags)
        except Exception:
            pass

    def close(self, why: str = "close"):
        if self.closing:
            return
        self.closing = True
        self._save_position()
        try:
            self.root.destroy()
        except tk.TclError:
            pass

    def _cleanup(self):
        try:
            if LOCK_FILE.exists():
                if LOCK_FILE.read_text(encoding="utf-8").strip() == str(os.getpid()):
                    LOCK_FILE.unlink()
        except Exception:
            pass

    # -- data polling ----------------------------------------------------
    def poll(self):
        if self.closing:
            return
        try:
            s = core.build_status(self.project)
            self._render(s)
        except Exception:
            pass
        # If the main window is restored by the taskbar, get out of the way.
        if time.monotonic() - self.started > 2.5:
            info = windowing.dashboard_window_info()
            if info and any(not mini for _h, _t, mini in info):
                self.close("main-visible")
                return
        if not self.closing:
            self.root.after(2000, self.poll)

    def _set_bar_target(self, frac: float):
        self.bar_target = max(0.0, min(1.0, float(frac)))
        if self.bar_job is None:
            self.bar_job = self.root.after(18, self._bar_tick)

    def _bar_tick(self):
        self.bar_job = None
        cur, target = self.bar_cur, self.bar_target
        nxt = cur + (target - cur) * 0.30
        if abs(target - nxt) < 0.002:
            nxt = target
        self.bar_cur = nxt
        try:
            self.canvas.coords(self.fill_item, _dp(58), _dp(53), _dp(58) + (_dp(314) - _dp(58)) * nxt, _dp(53))
        except tk.TclError:
            return
        if nxt != target:
            self.bar_job = self.root.after(18, self._bar_tick)

    def _render(self, s: dict):
        try:
            c = self.canvas
            pname = Path(self.project).name if self.project else ""
            c.itemconfig(self.title_item, text="UE 续航" + (" · " + pname if pname else ""))
            if not s.get("ok"):
                c.itemconfig(self.pct_item, text="—", fill=MUTED)
                c.itemconfig(self.rem_item, text="没有 Codex 会话", fill=MUTED)
                c.itemconfig(self.fill_item, fill=TRACK)
                c.itemconfig(self.detail_1, text="没有可显示的会话数据")
                c.itemconfig(self.detail_2, text="")
                c.itemconfig(self.detail_3, text="")
                self._set_bar_target(0.0)
                return
            u = s.get("usage") or {}
            pct = u.get("usedPct")
            tokens = u.get("tokens")
            window = u.get("window")
            level = u.get("level") or "unknown"
            color = LEVEL_COLORS.get(level, TRACK)
            text = (f"{float(pct):.1f}%" if pct is not None else "—")
            c.itemconfig(self.pct_item, text=text, fill=PCT_COLOR if pct is not None else MUTED)
            c.update_idletasks()
            bbox = c.bbox(self.pct_item)
            rx = (bbox[2] + _dp(12)) if bbox else _dp(170)
            rem = (max(0, int(window) - int(tokens)) if window is not None and tokens is not None else None)
            c.coords(self.rem_item, rx, _dp(36))
            c.itemconfig(self.rem_item, text=(f"剩余 {rem:,} tokens" if rem is not None else ""), fill=MUTED)
            end_x = _dp(314)
            frac = max(0.0, min(1.0, float(pct or 0) / 100.0))
            c.itemconfig(self.fill_item, fill=color)
            self._set_bar_target(frac)
            comp = s.get("compaction") or {}
            tools = s.get("tools") or {}
            timing = s.get("timing") or {}
            mcp = s.get("mcp") or {}
            th = u.get("threshold")
            th_s = f"{int(th):,}" if th else "未设置"
            ttft_ms = timing.get("lastTtftMs")
            ttft_s = f"{float(ttft_ms) / 1000:.1f} s" if ttft_ms is not None else "—"
            if mcp.get("online"):
                mcp_s = "在线"
            elif mcp.get("checking"):
                mcp_s = "检测中"
            else:
                mcp_s = "未连接"
            c.itemconfig(self.detail_1, text=(
                f"已用 {int(tokens):,} / {int(window):,} tokens" if tokens is not None and window else "已用 —"
            ))
            c.itemconfig(self.detail_2, text=f"阈值 {th_s}　·　自动压缩 {int(comp.get('count') or 0)} 次")
            c.itemconfig(self.detail_3, text=f"工具调用 {int(tools.get('count') or 0)} 次　·　首 token {ttft_s}　·　UE 工具 {mcp_s}")
            # optional threshold tick (subtle)
            if getattr(self, "tick_item", None):
                c.delete(self.tick_item)
                self.tick_item = None
            if th and window:
                tx = _dp(58) + (end_x - _dp(58)) * max(0.0, min(1.0, float(th) / float(window)))
                self.tick_item = c.create_line(tx, _dp(48), tx, _dp(58), fill="#FFB300", width=max(1, _dp(2)))
        except Exception:
            pass


def main() -> int:
    ap = argparse.ArgumentParser(description="UE 续航 mini floating widget")
    ap.add_argument("--project", default="")
    ap.add_argument("--port", type=int, default=8877)
    args = ap.parse_args()
    project = core.canonical_project(args.project) if args.project else core.canonical_project(None)
    if not project:
        project = ""

    # Single instance (a stale lock from a killed process is harmless).
    try:
        if LOCK_FILE.exists():
            old = LOCK_FILE.read_text(encoding="utf-8").strip()
            if old.isdigit() and int(old) != os.getpid() and windowing.is_pid_alive(int(old)):
                windowing.focus_mini_window()
                return 0
    except Exception:
        pass
    try:
        LOCK_FILE.parent.mkdir(parents=True, exist_ok=True)
        LOCK_FILE.write_text(str(os.getpid()), encoding="utf-8")
    except Exception:
        pass

    Mini(project, args.port)
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
