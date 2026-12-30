#!/usr/bin/env python3
"""UE 续航 — local MCP server for Codex Desktop.

Reads the local Codex session log for one Unreal Engine project. It exposes a
small set of MCP tools plus a single MCP App UI resource. No data leaves this
machine.
"""

from __future__ import annotations

import base64
import binascii
import io
import json
import os
import re
import sqlite3
import subprocess
import sys
import threading
import time
import traceback
from datetime import datetime
from pathlib import Path
from typing import Any, Iterable

try:
    from PIL import Image, ImageOps, UnidentifiedImageError
except Exception:  # Pillow is required for compression; status still works without it.
    Image = None  # type: ignore
    ImageOps = None  # type: ignore
    UnidentifiedImageError = Exception  # type: ignore

try:
    import requests
except Exception:  # pragma: no cover - health checks degrade to unavailable
    requests = None  # type: ignore


SERVER_NAME = "ue-context-monitor"
SERVER_VERSION = "0.6.0"
UI_URI = "ui://ue-context-monitor/dashboard.html"
HERE = Path(__file__).resolve().parent
DASHBOARD_PATH = HERE / "dashboard.html"



def read_dashboard_html() -> str:
    """Read the MCP App HTML, surviving versioned cache-directory cleanup.

    Codex installs each plugin version into its own cache directory and can
    empty old version directories while an MCP server process is still
    running.  If our own adjacent dashboard.html is gone, fall back to the
    newest dashboard.html in the plugin cache.
    """
    candidates: list[Path] = [DASHBOARD_PATH]
    cache_root = CODEX_HOME / "plugins" / "cache" / "ue-context-monitor" / "ue-context-monitor"
    try:
        if cache_root.is_dir():
            candidates.extend(sorted(cache_root.glob("*/server/dashboard.html"), key=lambda p: p.stat().st_mtime, reverse=True))
    except OSError:
        pass
    seen: set[str] = set()
    for candidate in candidates:
        key = str(candidate)
        if key in seen:
            continue
        seen.add(key)
        try:
            return candidate.read_text(encoding="utf-8")
        except OSError:
            continue
    raise FileNotFoundError(f"dashboard.html not found next to {HERE} or in {cache_root}")

CODEX_HOME = Path(os.environ.get("CODEX_HOME") or (Path.home() / ".codex"))
DATA_HOME = Path(os.environ.get("UE_CONTEXT_MONITOR_DATA") or (Path.home() / ".codex" / "ue-context-monitor"))
WARN_BEFORE = int(os.environ.get("UE_CONTEXT_MONITOR_WARN_BEFORE", "15000"))
DANGER_BEFORE = int(os.environ.get("UE_CONTEXT_MONITOR_DANGER_BEFORE", "5000"))
MAX_IMAGE_SIDE = 1024
DEFAULT_JPEG_QUALITY = 80
IMAGE_RECOMMENDED_BYTES = 1_000_000

SUPPORTED_IMAGE_SUFFIXES = {".png", ".jpg", ".jpeg", ".webp", ".bmp", ".tif", ".tiff"}
FAKE_CALL_RE = re.compile(r"\bto\s*=\s*(?:mcp__[\w.]+|unreal\b[\w.]*|functions?\.[\w.]*)", re.I)
DATA_IMAGE_RE = re.compile(rb"data:image/[A-Za-z0-9.+\-]+;base64,([A-Za-z0-9+/=]+)")

_TOOL_NOT_FOUND = -32601
_INVALID_PARAMS = -32602

# In-memory tracker / health caches. One server process belongs to one Codex
# conversation, so keeping these is safe.
_TRACKERS: dict[str, "SessionTracker"] = {}
_HEALTH_CACHE: dict[str, Any] = {"at": 0.0, "value": None, "project": None, "refreshing": False}
_HEALTH_LOCK = threading.Lock()
_HEALTH_TTL_ONLINE = 10.0
_HEALTH_TTL_OFFLINE = 30.0
_PROJECTS_CACHE: dict[str, Any] = {"at": 0.0, "value": None}
_PROJECTS_TTL = 30.0
_THREAD_ERRORS_CACHE: dict[tuple[str, int], tuple[float, list[dict[str, Any]]]] = {}
_THREAD_ERRORS_TTL = 10.0
_THRESHOLD_CACHE: dict[str, tuple[float, dict[str, Any]]] = {}
_THRESHOLD_TTL = 5.0


# ---------------------------------------------------------------------------
# small helpers


def _now() -> float:
    return time.time()


def _epoch(value: Any) -> float | None:
    if isinstance(value, (int, float)):
        return float(value)
    if isinstance(value, str) and value:
        try:
            return datetime.fromisoformat(value.replace("Z", "+00:00")).timestamp()
        except Exception:
            return None
    return None


def _fmt_hms(epoch: float | None) -> str:
    if not epoch:
        return "—"
    return datetime.fromtimestamp(epoch).astimezone().strftime("%H:%M:%S")


def _fmt_bytes(n: int | float | None) -> str:
    if n is None:
        return "—"
    n = float(n)
    if n >= 1024 * 1024:
        return f"{n / 1024 / 1024:.2f} MB"
    if n >= 1024:
        return f"{n / 1024:.0f} KB"
    return f"{int(n)} B"


def _fmt_int(n: Any) -> str:
    try:
        return f"{int(n):,}"
    except Exception:
        return "—"


def _fmt_duration(ms: Any) -> str:
    if ms is None:
        return "—"
    try:
        seconds = float(ms) / 1000.0
    except Exception:
        return "—"
    if seconds < 60:
        return f"{seconds:.1f} s"
    if seconds < 3600:
        return f"{seconds / 60:.1f} 分钟"
    return f"{seconds / 3600:.1f} 小时"


def clean_path(path: os.PathLike[str] | str) -> str:
    s = str(path).strip().strip('"')
    if s.startswith("\\\\?\\"):
        s = s[4:]
    return os.path.normpath(os.path.expandvars(os.path.expanduser(s)))


def _guess_default_project() -> str | None:
    """Portable fallback: prefer the most recent Codex thread whose cwd is a
    UE project (contains a .uproject); otherwise use the most recent cwd."""
    db = CODEX_HOME / "state_5.sqlite"
    if not db.exists():
        return None
    try:
        con = sqlite3.connect(f"file:{db.as_posix()}?mode=ro", uri=True, timeout=1.5)
        rows = con.execute(
            "SELECT cwd FROM threads WHERE cwd IS NOT NULL AND cwd != '' "
            "AND (archived IS NULL OR archived = 0) ORDER BY updated_at DESC LIMIT 30"
        ).fetchall()
        con.close()
    except Exception:
        return None
    candidates: list[str] = []
    for (cwd,) in rows:
        p = clean_path(str(cwd))
        if Path(p).exists():
            candidates.append(p)
    for p in candidates:
        try:
            if any(Path(p).glob("*.uproject")):
                return p
        except OSError:
            continue
    return candidates[0] if candidates else None


def _manual_projects_path() -> Path:
    return DATA_HOME / "projects.json"


def load_manual_projects() -> list[str]:
    """Manually added existing UE project folders (persisted locally)."""
    try:
        raw = json.loads(_manual_projects_path().read_text(encoding="utf-8"))
    except Exception:
        return []
    items = raw.get("projects") if isinstance(raw, dict) else raw
    if not isinstance(items, list):
        return []
    out: list[str] = []
    seen: set[str] = set()
    for item in items:
        if not isinstance(item, str):
            continue
        path = clean_path(item)
        key = _project_key(path)
        if path and key not in seen:
            seen.add(key)
            out.append(path)
    return out


def save_manual_projects(paths: list[str]) -> None:
    file = _manual_projects_path()
    file.parent.mkdir(parents=True, exist_ok=True)
    tmp = file.with_name(file.name + ".tmp")
    tmp.write_text(json.dumps({"projects": list(paths)}, ensure_ascii=False, indent=2), encoding="utf-8")
    os.replace(tmp, file)


def add_manual_project(path: str) -> dict[str, Any]:
    """Register an existing UE project folder (must contain a .uproject)."""
    obj = Path(clean_path(str(path or "").strip()))
    if obj.suffix.lower() == ".uproject":
        obj = obj.parent
    if not str(obj) or not obj.is_dir():
        raise ValueError(f"目录不存在：{obj}")
    try:
        uprojects = list(obj.glob("*.uproject"))
    except OSError as exc:
        raise ValueError(f"无法读取目录：{exc}")
    if not uprojects:
        raise ValueError("这个目录里没有 .uproject。请选择 UE 项目根目录（含 .uproject 的文件夹）。")
    full = clean_path(str(obj))
    paths = load_manual_projects()
    key = _project_key(full)
    added = not any(_project_key(q) == key for q in paths)
    if added:
        paths.append(full)
        save_manual_projects(paths)
        _PROJECTS_CACHE["at"] = 0.0
    return {"ok": True, "path": full, "name": obj.name, "added": added, "projects": list_recent_projects(limit=20)}


def remove_manual_project(path: str) -> dict[str, Any]:
    """Remove one manually registered project (never deletes files)."""
    p = clean_path(str(path or "").strip())
    paths = load_manual_projects()
    key = _project_key(p)
    kept = [q for q in paths if _project_key(q) != key]
    removed = len(kept) != len(paths)
    if removed:
        save_manual_projects(kept)
        _PROJECTS_CACHE["at"] = 0.0
    return {"ok": True, "path": p, "name": (Path(p).name if p else ""), "removed": removed, "projects": list_recent_projects(limit=20)}


def pick_project_folder(initial: str | None = None) -> str:
    """Open a native folder chooser for an existing UE project root."""
    try:
        import tkinter as tk
        from tkinter import filedialog
    except Exception as exc:
        raise RuntimeError("当前 Python 没有 tkinter，无法打开文件夹选择框。") from exc
    start = str(initial or "").strip().strip('"')
    if start:
        q = Path(clean_path(start))
        if q.suffix.lower() == ".uproject":
            q = q.parent
        if q.is_dir():
            start = str(q)
        else:
            start = ""
    root = tk.Tk()
    try:
        root.withdraw()
        try:
            root.attributes("-topmost", True)
        except Exception:
            pass
        path = filedialog.askdirectory(parent=root, initialdir=start or None,
                                       title="选择 UE 项目根目录（含 .uproject）", mustexist=True)
    finally:
        try:
            root.destroy()
        except Exception:
            pass
    return os.path.normpath(str(path)) if path else ""


def list_recent_projects(limit: int = 8) -> list[dict[str, Any]]:
    """Recent Codex cwd UE projects + manually added existing projects."""
    now = time.time()
    cached = _PROJECTS_CACHE.get("value")
    if (cached is not None and now - float(_PROJECTS_CACHE.get("at") or 0) < _PROJECTS_TTL
            and limit <= int(_PROJECTS_CACHE.get("limit") or 0)):
        return [dict(x) for x in cached[:limit]]
    rows: list[Any] = []
    db = CODEX_HOME / "state_5.sqlite"
    if db.exists():
        try:
            con = _sqlite_readonly(db)
            rows = con.execute(
                "SELECT cwd, MAX(updated_at) AS last_used, COUNT(*) AS thread_count "
                "FROM threads WHERE cwd IS NOT NULL AND cwd != '' "
                "AND (archived IS NULL OR archived = 0) "
                "GROUP BY cwd ORDER BY last_used DESC LIMIT 100"
            ).fetchall()
            con.close()
        except Exception:
            rows = []
    out: list[dict[str, Any]] = []
    seen: set[str] = set()
    for cwd, last_used, thread_count in rows:
        p = clean_path(str(cwd))
        key = _project_key(p)
        if not p or key in seen:
            continue
        try:
            if not Path(p).exists() or not any(Path(p).glob("*.uproject")):
                continue
        except OSError:
            continue
        seen.add(key)
        out.append({"path": p, "name": Path(p).name, "updatedAt": int(last_used or 0), "threadCount": int(thread_count or 0)})
        if len(out) >= limit:
            break
    manual_out: list[dict[str, Any]] = []
    for mp in load_manual_projects():
        p = clean_path(mp)
        key = _project_key(p)
        if not p or key in seen:
            continue
        try:
            if not Path(p).is_dir() or not any(Path(p).glob("*.uproject")):
                continue
        except OSError:
            continue
        seen.add(key)
        manual_out.append({"path": p, "name": Path(p).name, "updatedAt": 0, "threadCount": 0, "manual": True})
    merged = manual_out + out
    cap = max(limit, len(manual_out))
    merged = merged[:cap]
    _PROJECTS_CACHE.update({"at": now, "value": merged, "limit": cap})
    return [dict(x) for x in merged]


def canonical_project(path: os.PathLike[str] | str | None = None) -> str:
    p = clean_path(path or os.environ.get("UE_CONTEXT_MONITOR_PROJECT") or _guess_default_project() or "")
    if not p:
        return ""
    # The user may pass the .uproject file rather than its folder.
    if p.lower().endswith(".uproject"):
        p = str(Path(p).parent)
    return p


def _project_key(path: str) -> str:
    return clean_path(path).replace("/", "\\").rstrip("\\").lower()


def _content_text(content: Any) -> str:
    if isinstance(content, str):
        return content
    if isinstance(content, list):
        chunks: list[str] = []
        for block in content:
            if isinstance(block, dict) and block.get("type") in ("input_text", "output_text", "text"):
                text = block.get("text")
                if isinstance(text, str):
                    chunks.append(text)
        return "\n".join(chunks)
    return ""


def _composition_text(value: Any) -> str:
    """Best-effort text extraction for context-composition estimates.

    Images/base64 are deliberately excluded: their token cost cannot be
    inferred reliably from their encoded character length.
    """
    if isinstance(value, str):
        return value
    if isinstance(value, list):
        return "".join(_composition_text(v) for v in value)
    if isinstance(value, dict):
        if value.get("type") in ("input_image", "image_url", "image"):
            return ""
        text = value.get("text")
        if isinstance(text, str):
            return text
        return "".join(
            _composition_text(v)
            for k, v in value.items()
            if k not in ("text_elements", "id", "type", "image_url")
        )
    return ""


def _log_err(message: str) -> None:
    try:
        print(f"ue-context-monitor: {message}", file=sys.stderr)
    except Exception:
        pass


# ---------------------------------------------------------------------------
# Project / Codex configuration


def _read_tomllib(path: Path) -> dict[str, Any]:
    try:
        import tomllib

        with path.open("rb") as f:
            data = tomllib.load(f)
        return data if isinstance(data, dict) else {}
    except FileNotFoundError:
        return {}
    except Exception:
        return {}


def _global_config() -> dict[str, Any]:
    return _read_tomllib(CODEX_HOME / "config.toml")


def project_trusted(project: str, global_config: dict[str, Any] | None = None) -> bool:
    if global_config is None:
        global_config = _global_config()
    wanted = _project_key(project)
    projects = global_config.get("projects")
    if not isinstance(projects, dict):
        return False
    for key, value in projects.items():
        if _project_key(str(key)) == wanted and isinstance(value, dict):
            return value.get("trust_level") == "trusted"
    return False


def threshold_info(project: str) -> dict[str, Any]:
    """Resolve the effective auto-compaction threshold and explain its origin."""
    cache_key = _project_key(project)
    now = time.time()
    cached = _THRESHOLD_CACHE.get(cache_key)
    if cached is not None and now - cached[0] < _THRESHOLD_TTL:
        return cached[1]

    env_json: dict[str, Any] = {}
    raw_env = os.environ.get("CODEX_CONFIG")
    if raw_env:
        try:
            loaded = json.loads(raw_env)
            if isinstance(loaded, dict):
                env_json = loaded
        except Exception:
            pass

    def _intval(mapping: dict[str, Any], key: str) -> int | None:
        value = mapping.get(key)
        if isinstance(value, bool):
            return None
        if isinstance(value, (int, float)) and value > 0:
            return int(value)
        return None

    env_value = _intval(env_json, "model_auto_compact_token_limit")
    glob = _global_config()
    global_value = _intval(glob, "model_auto_compact_token_limit")
    project_file = Path(project) / ".codex" / "config.toml"
    project_cfg = _read_tomllib(project_file)
    project_value = _intval(project_cfg, "model_auto_compact_token_limit")
    trusted = project_trusted(project, glob)

    if env_value is not None:
        value, source = env_value, "codex_config"
        label = "UE wrapper · CODEX_CONFIG"
        detail = "来自 UE Assistant 启动时传入的 CODEX_CONFIG；只影响经过该 wrapper 的会话。"
    elif project_value is not None and trusted:
        value, source = project_value, "project"
        label = "项目 .codex/config.toml"
        detail = f"来自 {project_file}。修改后对新对话生效。"
    elif global_value is not None:
        value, source = global_value, "global"
        label = "全局 ~/.codex/config.toml"
        detail = "来自全局 Codex 配置，会影响所有没有更高优先级覆盖的会话。"
    else:
        value, source = None, "unset"
        label = "未设置"
        detail = "当前没有检测到自动压缩阈值；Codex 会按自己的默认策略处理。"

    result = {
        "value": value,
        "source": source,
        "label": label,
        "detail": detail,
        "envValue": env_value,
        "projectValue": project_value,
        "globalValue": global_value,
        "projectTrusted": trusted,
        "projectConfigPath": str(project_file),
        "projectConfigExists": project_file.exists(),
        "anyConfigValue": any(v is not None for v in (env_value, project_value, global_value)),
    }
    _THRESHOLD_CACHE[cache_key] = (now, result)
    return result


def _write_project_threshold(project: str, tokens: int | None) -> dict[str, Any]:
    """Update model_auto_compact_token_limit in <project>/.codex/config.toml.

    Uses tomlkit when available to preserve comments/formatting. This is the
    only place the server writes Codex configuration; the global file is only
    touched to register this one project as trusted (required by Codex before
    it loads a project config file).
    """

    project_file = Path(project) / ".codex" / "config.toml"
    project_file.parent.mkdir(parents=True, exist_ok=True)
    try:
        import tomlkit
    except Exception as exc:  # pragma: no cover
        raise RuntimeError("需要 Python 包 tomlkit 才能安全修改配置，请先 pip install tomlkit") from exc

    if project_file.exists():
        doc = tomlkit.parse(project_file.read_text(encoding="utf-8-sig"))
    else:
        doc = tomlkit.document()
    if tokens is None:
        if "model_auto_compact_token_limit" in doc:
            del doc["model_auto_compact_token_limit"]
    else:
        doc["model_auto_compact_token_limit"] = int(tokens)
    text = tomlkit.dumps(doc)
    tmp = project_file.with_suffix(project_file.suffix + ".uecm.tmp")
    tmp.write_text(text, encoding="utf-8", newline="\n")
    os.replace(tmp, project_file)

    trust_added = False
    global_file = CODEX_HOME / "config.toml"
    try:
        gdoc = tomlkit.parse(global_file.read_text(encoding="utf-8-sig")) if global_file.exists() else tomlkit.document()
        projects = gdoc.get("projects")
        if projects is None:
            projects = tomlkit.table()
            gdoc["projects"] = projects
        existing_key = None
        for key in list(projects.keys()):
            if _project_key(str(key)) == _project_key(project):
                existing_key = key
                break
        entry = projects.get(existing_key) if existing_key is not None else None
        if not (isinstance(entry, dict) and entry.get("trust_level") == "trusted"):
            key = existing_key if existing_key is not None else clean_path(project).lower()
            if existing_key is None:
                projects[key] = tomlkit.table()
                entry = projects[key]
            entry["trust_level"] = "trusted"
            global_file.parent.mkdir(parents=True, exist_ok=True)
            tmp_g = global_file.with_suffix(global_file.suffix + ".uecm.tmp")
            tmp_g.write_text(tomlkit.dumps(gdoc), encoding="utf-8", newline="\n")
            os.replace(tmp_g, global_file)
            trust_added = True
    except Exception as exc:
        raise RuntimeError(f"阈值已写入，但注册项目信任失败：{exc}") from exc

    # Reload from disk so we report what is really effective now.
    _THRESHOLD_CACHE.pop(_project_key(project), None)
    after = threshold_info(project)
    after["writtenTokens"] = tokens
    after["projectFilePath"] = str(project_file)
    after["trustAdded"] = trust_added
    return after


# ---------------------------------------------------------------------------
# Codex session discovery


def _sqlite_readonly(path: Path) -> sqlite3.Connection:
    return sqlite3.connect(f"file:{path.as_posix()}?mode=ro", uri=True, timeout=1.5)


def _recent_threads_from_db(project: str, limit: int = 30) -> list[dict[str, Any]]:
    db = CODEX_HOME / "state_5.sqlite"
    if not db.exists():
        return []
    try:
        con = _sqlite_readonly(db)
        con.row_factory = sqlite3.Row
        like = "%" + Path(project).name.replace("'", "") + "%"
        rows = con.execute(
            """
            SELECT id, rollout_path, cwd, updated_at, title, model, reasoning_effort,
                   originator, created_at
            FROM threads
            WHERE cwd LIKE ? AND (archived IS NULL OR archived = 0)
            ORDER BY updated_at DESC
            LIMIT ?
            """,
            (like, limit),
        ).fetchall()
        con.close()
    except Exception as exc:
        _log_err(f"state_5.sqlite read failed: {exc}")
        return []

    wanted = _project_key(project)
    out: list[dict[str, Any]] = []
    for row in rows:
        row = dict(row)
        cwd = str(row.get("cwd") or "")
        if _project_key(cwd) != wanted:
            continue
        row["cwd"] = clean_path(cwd)
        rp = row.get("rollout_path")
        if rp:
            rp = str(rp)
            p = Path(rp)
            if not p.is_absolute():
                p = CODEX_HOME / p
            row["absolute_path"] = str(p)
        out.append(row)
    return out


def _recent_threads_from_files(project: str, limit: int = 20) -> list[dict[str, Any]]:
    wanted = _project_key(project)
    root = CODEX_HOME / "sessions"
    if not root.exists():
        return []
    files = sorted(root.rglob("*.jsonl"), key=lambda p: p.stat().st_mtime, reverse=True)[:80]
    out: list[dict[str, Any]] = []
    for path in files:
        try:
            with path.open("r", encoding="utf-8", errors="replace") as f:
                first = json.loads(f.readline())
            payload = first.get("payload") or {}
            cwd = payload.get("cwd")
            if not cwd or _project_key(cwd) != wanted:
                continue
            out.append(
                {
                    "id": payload.get("id") or path.stem,
                    "rollout_path": str(path),
                    "absolute_path": str(path),
                    "cwd": clean_path(cwd),
                    "updated_at": int(path.stat().st_mtime),
                    "title": None,
                    "model": None,
                    "reasoning_effort": None,
                    "originator": payload.get("originator"),
                    "created_at": _epoch(first.get("timestamp")),
                }
            )
            if len(out) >= limit:
                break
        except Exception:
            continue
    return out


def list_recent_sessions(project: str, limit: int = 5, rows: list[dict[str, Any]] | None = None) -> list[dict[str, Any]]:
    if rows is None:
        rows = _recent_threads_from_db(project, limit=30)
    if not rows:
        rows = _recent_threads_from_files(project, limit=limit)
    rows = rows[:limit]
    tiny = []
    for row in rows:
        tiny.append(
            {
                "id": row.get("id"),
                "shortId": str(row.get("id") or "")[:8],
                "title": (row.get("title") or "")[:120],
                "updated_at": row.get("updated_at"),
                "created_at": row.get("created_at"),
                "model": row.get("model"),
                "reasoning_effort": row.get("reasoning_effort"),
                "originator": row.get("originator"),
            }
        )
    return tiny


# ---------------------------------------------------------------------------
# Incremental session-log parser


class SessionTracker:
    """Incrementally consume one Codex rollout JSONL file and keep its summary."""

    def __init__(self, path: str | Path):
        self.path = Path(path)
        self.offset = 0
        self._reset_state()

    def _reset_state(self) -> None:
        self.offset = 0
        self.session_id: str | None = None
        self.cwd: str | None = None
        self.originator: str | None = None
        self.started_at: float | None = None
        self.last_event_at: float | None = None
        self.tokens: int | None = None
        self.window: int | None = None
        self.total_tokens: int | None = None
        self.last_usage: dict[str, Any] = {}
        self.compactions: list[dict[str, Any]] = []
        self._pending_compaction: int | None = None
        self.tool_calls = 0
        self.last_tool_call: dict[str, Any] | None = None
        self.tool_calls_since_user = 0
        self.last_user_at: float | None = None
        self.last_user_text = ""
        self.last_assistant_at: float | None = None
        self.fake_seen_since_user = False
        self.fake_snippet: str | None = None
        self.last_fake_at: float | None = None
        self.last_task_started: dict[str, Any] | None = None
        self.last_task_complete: dict[str, Any] | None = None
        self.turn_active = False
        self.model: str | None = None
        self.reasoning_effort: str | None = None
        self.images_count = 0
        self.images_bytes = 0
        self.comp_chars = {"toolOutput": 0, "toolCall": 0, "instructions": 0, "dialogue": 0, "thinking": 0}
        self.history: list[list[float]] = []
        self._last_history_ts = 0.0
        self.ever_compacted_count = 0

    def refresh(self) -> "SessionTracker":
        try:
            size = self.path.stat().st_size
        except OSError:
            return self
        if size < self.offset:
            self._reset_state()
        if size == self.offset:
            return self
        try:
            with self.path.open("rb") as fh:
                fh.seek(self.offset)
                while True:
                    raw = fh.readline()
                    if not raw or not raw.endswith(b"\n"):
                        break
                    self.offset += len(raw)
                    try:
                        self._consume(raw)
                    except Exception:
                        # One bad record must never break the monitor.
                        continue
        except OSError as exc:
            _log_err(f"session read failed: {exc}")
        return self

    def _consume(self, raw: bytes) -> None:
        try:
            obj = json.loads(raw.decode("utf-8", errors="replace"))
        except Exception:
            return
        if not isinstance(obj, dict):
            return
        typ = obj.get("type")
        payload = obj.get("payload") if isinstance(obj.get("payload"), dict) else {}
        ts = _epoch(obj.get("timestamp"))
        if ts is not None:
            self.last_event_at = ts

        if typ == "session_meta":
            self.session_id = payload.get("id") or self.session_id
            if payload.get("cwd"):
                self.cwd = clean_path(payload["cwd"])
            self.originator = payload.get("originator") or self.originator
            if ts is not None:
                self.started_at = ts
            self.comp_chars["instructions"] += len(_composition_text(payload.get("base_instructions")))
            return

        if typ == "turn_context":
            if payload.get("cwd"):
                self.cwd = clean_path(payload["cwd"])
            self.model = payload.get("model") or payload.get("model_name") or self.model
            self.reasoning_effort = payload.get("effort") or payload.get("reasoning_effort") or self.reasoning_effort
            return

        if typ == "compacted":
            self.ever_compacted_count += 1
            comp = {
                "at": ts,
                "before": self.tokens,
                "after": None,
            }
            self.compactions.append(comp)
            if len(self.compactions) > 30:
                self.compactions = self.compactions[-30:]
            self._pending_compaction = len(self.compactions) - 1
            # Image count resets with the new context window.
            self.images_count = 0
            self.images_bytes = 0
            # Keep durable instruction counts; reset the conversation-derived
            # body counters to reflect what remains in the current context.
            for key in ("toolOutput", "toolCall", "dialogue", "thinking"):
                self.comp_chars[key] = 0
            self.comp_chars["dialogue"] += len(_composition_text(payload.get("message")))
            return

        # Count embedded image data that is now part of the context (new window).
        if b"data:image/" in raw:
            matches = DATA_IMAGE_RE.findall(raw)
            if matches:
                self.images_count += len(matches)
                self.images_bytes += sum((len(m) * 3) // 4 for m in matches)

        if typ == "world_state":
            try:
                self.comp_chars["instructions"] += len(json.dumps(payload, ensure_ascii=False))
            except Exception:
                pass
            return

        if typ == "event_msg":
            ev = payload.get("type")
            if ev == "token_count":
                info = payload.get("info") if isinstance(payload.get("info"), dict) else {}
                last = info.get("last_token_usage") if isinstance(info.get("last_token_usage"), dict) else {}
                total = last.get("total_tokens")
                if isinstance(total, (int, float)) and total > 0:
                    self.tokens = int(total)
                    if self._pending_compaction is not None:
                        try:
                            self.compactions[self._pending_compaction]["after"] = self.tokens
                        except Exception:
                            pass
                        self._pending_compaction = None
                    self.last_usage = {k: last.get(k) for k in ("input_tokens", "cached_input_tokens", "output_tokens", "reasoning_output_tokens", "total_tokens")}
                    if ts is not None and (ts - self._last_history_ts > 0.05 or not self.history):
                        self.history.append([round(ts, 3), self.tokens])
                        self._last_history_ts = ts
                win = info.get("model_context_window")
                if isinstance(win, (int, float)) and win > 0:
                    self.window = int(win)
                use = info.get("total_token_usage") if isinstance(info.get("total_token_usage"), dict) else {}
                tv = use.get("total_tokens")
                if isinstance(tv, (int, float)) and tv > 0:
                    self.total_tokens = int(tv)
            elif ev == "task_started":
                self.turn_active = True
                self.last_task_started = {
                    "at": _epoch(payload.get("started_at")) or ts,
                    "turn_id": payload.get("turn_id"),
                    "window": payload.get("model_context_window"),
                }
            elif ev == "task_complete":
                self.turn_active = False
                self.last_task_complete = {
                    "at": _epoch(payload.get("completed_at")) or ts,
                    "started_at": _epoch(payload.get("started_at")),
                    "duration_ms": payload.get("duration_ms"),
                    "time_to_first_token_ms": payload.get("time_to_first_token_ms"),
                }
            return

        if typ == "response_item":
            ptyp = payload.get("type")
            if ptyp in ("custom_tool_call", "function_call"):
                self.tool_calls += 1
                self.tool_calls_since_user += 1
                self.fake_seen_since_user = False
                self.fake_snippet = None
                self.last_tool_call = {
                    "at": ts,
                    "name": payload.get("name") or ptyp,
                    "call_id": payload.get("call_id"),
                }
                arg = payload.get("input") if ptyp == "custom_tool_call" else payload.get("arguments")
                self.comp_chars["toolCall"] += len(_composition_text(arg))
                return
            if ptyp == "message":
                role = payload.get("role")
                text = _content_text(payload.get("content"))
                if role == "developer":
                    self.comp_chars["instructions"] += len(text or "")
                elif role in ("user", "assistant"):
                    self.comp_chars["dialogue"] += len(text or "")
                if role == "user":
                    self.last_user_at = ts
                    self.last_user_text = text[:900]
                    self.fake_seen_since_user = False
                    self.fake_snippet = None
                    self.tool_calls_since_user = 0
                elif role == "assistant":
                    self.last_assistant_at = ts
                    m = FAKE_CALL_RE.search(text or "")
                    if m:
                        start = max(0, m.start() - 28)
                        end = min(len(text), m.end() + 80)
                        self.fake_snippet = text[start:end].replace("\n", " ").strip()
                        self.fake_seen_since_user = True
                        self.last_fake_at = ts
                return
            if ptyp in ("custom_tool_call_output", "function_call_output"):
                self.comp_chars["toolOutput"] += len(_composition_text(payload.get("output")))
                return
            if ptyp == "reasoning":
                self.comp_chars["thinking"] += len(_composition_text(payload.get("summary")))
                return

    @property
    def fake_call_warning(self) -> bool:
        return bool(self.fake_seen_since_user and self.tool_calls_since_user == 0)

    @property
    def last_compaction(self) -> dict[str, Any] | None:
        return self.compactions[-1] if self.compactions else None

    def composition_snapshot(self) -> dict[str, Any] | None:
        """Approximate context composition from session text volume (not token attribution)."""
        c = self.comp_chars
        total = sum(c.values())
        if total <= 0:
            return None
        groups = [
            {"id": "toolOutput", "label": "工具输出", "chars": c["toolOutput"]},
            {"id": "toolCall", "label": "工具调用与代码", "chars": c["toolCall"]},
            {"id": "instructions", "label": "指令与状态", "chars": c["instructions"]},
            {"id": "dialogue", "label": "对话与推理", "chars": c["dialogue"] + c["thinking"]},
        ]
        for g in groups:
            g["share"] = round(g["chars"] * 100.0 / total, 1)
        top = max(groups, key=lambda g: g["chars"])["id"]
        return {
            "estimated": True,
            "basis": "characters",
            "totalChars": total,
            "top": top,
            "groups": groups,
            "note": "按会话原文长度估算，非官方 token 归因；不含图片 base64。",
            "afterCompaction": self.ever_compacted_count > 0,
        }

    def as_snapshot(self) -> dict[str, Any]:
        return {
            "id": self.session_id,
            "shortId": (self.session_id or "")[:8],
            "cwd": self.cwd,
            "originator": self.originator,
            "startedAt": self.started_at,
            "lastEventAt": self.last_event_at,
            "model": self.model,
            "reasoningEffort": self.reasoning_effort,
            "tokens": self.tokens,
            "window": self.window,
            "totalTokens": self.total_tokens,
            "toolCalls": self.tool_calls,
            "lastToolCall": self.last_tool_call,
            "lastTaskComplete": self.last_task_complete,
            "turnActive": self.turn_active,
            "compactions": list(self.compactions[-30:]),
            "images": {"count": self.images_count, "bytes": self.images_bytes},
            "history": self.history[-120:],
            "fakeCallWarning": self.fake_call_warning,
            "fakeCallSnippet": self.fake_snippet,
            "lastFakeAt": self.last_fake_at,
            "lastUserAt": self.last_user_at,
        }


def _get_tracker(path: str) -> SessionTracker:
    tracker = _TRACKERS.get(path)
    if tracker is None:
        tracker = SessionTracker(path)
        _TRACKERS[path] = tracker
    if len(_TRACKERS) > 8:
        # Keep memory bounded when a long-lived server follows many sessions.
        for key in list(_TRACKERS)[:-4]:
            if key != path:
                _TRACKERS.pop(key, None)
    return tracker


def open_standalone_window(project: str | None = None) -> dict[str, Any]:
    """Spawn the standalone localhost dashboard + app window, detached."""
    script = HERE / "dashboard_server.py"
    if not script.exists():
        raise FileNotFoundError("缺少 dashboard_server.py")
    exe = Path(sys.executable)
    pyw = exe.with_name("pythonw.exe")
    if os.name == "nt" and pyw.exists():
        exe = pyw
    cmd = [str(exe), str(script)]
    if project:
        cmd += ["--project", project]
    kwargs: dict[str, Any] = {"cwd": str(HERE.parent), "stdin": subprocess.DEVNULL, "stdout": subprocess.DEVNULL, "stderr": subprocess.DEVNULL}
    if os.name == "nt":
        kwargs["creationflags"] = 0x00000008 | 0x00000200  # DETACHED_PROCESS | CREATE_NEW_PROCESS_GROUP
    proc = subprocess.Popen(cmd, **kwargs)
    return {"ok": True, "pid": proc.pid, "url": "http://127.0.0.1:8877/", "project": project or ""}


# ---------------------------------------------------------------------------
# Log-derived errors (Codex writes HTTP/turn errors here, not in the JSONL)


def thread_errors(thread_id: str | None, limit: int = 8) -> list[dict[str, Any]]:
    if not thread_id:
        return []
    cache_key = (str(thread_id), int(limit))
    now = time.time()
    cached = _THREAD_ERRORS_CACHE.get(cache_key)
    if cached is not None and now - cached[0] < _THREAD_ERRORS_TTL:
        return cached[1]
    db = CODEX_HOME / "logs_2.sqlite"
    if not db.exists():
        return []
    try:
        con = _sqlite_readonly(db)
        rows = con.execute(
            """
            SELECT ts, feedback_log_body FROM logs
            WHERE thread_id = ? AND feedback_log_body LIKE '%Turn error:%'
            ORDER BY id DESC LIMIT ?
            """,
            (thread_id, limit),
        ).fetchall()
        con.close()
    except Exception as exc:
        _log_err(f"logs_2.sqlite read failed: {exc}")
        return []

    out: list[dict[str, Any]] = []
    for ts, body in rows:
        try:
            text = str(body or "")
            idx = text.find("Turn error:")
            tail = text[idx + len("Turn error:") :].strip() if idx >= 0 else text
            code: str | None = None
            message = tail[:500]
            try:
                parsed = json.loads(tail)
                err = parsed.get("error") if isinstance(parsed, dict) else None
                if isinstance(err, dict):
                    code = err.get("code")
                    message = str(err.get("message") or message)
            except Exception:
                pass
            lower = (text + " " + tail).lower()
            if code == "content_blocked" or "content_blocked" in lower or "content safety" in lower:
                category = "content_blocked"
            elif "413" in tail or "too large" in lower or "payload" in lower and "large" in lower:
                category = "payload_too_large"
            else:
                category = "other"
            out.append({"at": float(ts) if ts is not None else None, "code": code, "category": category, "message": message[:600]})
        except Exception:
            continue
    if len(_THREAD_ERRORS_CACHE) > 64:
        _THREAD_ERRORS_CACHE.clear()
    _THREAD_ERRORS_CACHE[cache_key] = (now, out[:limit])
    return out


# ---------------------------------------------------------------------------
# MCP health probes (EngineWire :3000 / built-in UE MCP :8000)


def _enginewire_token(project: str) -> str | None:
    token = os.environ.get("MCP_AUTOMATION_CAPABILITY_TOKEN")
    if token:
        return token.strip()
    token_file = Path(project) / "Saved" / "MCP" / "capability-token"
    try:
        t = token_file.read_text(encoding="utf-8", errors="replace").strip()
        return t or None
    except Exception:
        return None


def _extract_json_messages(text: str) -> list[dict[str, Any]]:
    text = text.strip()
    if not text:
        return []
    try:
        v = json.loads(text)
        if isinstance(v, dict):
            return [v]
        if isinstance(v, list):
            return [x for x in v if isinstance(x, dict)]
    except Exception:
        pass
    messages: list[dict[str, Any]] = []
    data_lines: list[str] = []
    for line in text.splitlines():
        if line.startswith("data:"):
            data_lines.append(line[5:].lstrip())
        elif line == "" and data_lines:
            try:
                v = json.loads("\n".join(data_lines))
                if isinstance(v, dict):
                    messages.append(v)
            except Exception:
                pass
            data_lines = []
    if data_lines:
        try:
            v = json.loads("\n".join(data_lines))
            if isinstance(v, dict):
                messages.append(v)
        except Exception:
            pass
    return messages


def _mcp_post(session, url: str, headers: dict[str, str], payload: dict[str, Any], timeout: tuple[float, float]):
    if requests is None:
        raise RuntimeError("requests 未安装")
    r = session.post(url, headers=headers, json=payload, timeout=timeout)
    return r


def _pick_response(messages: Iterable[dict[str, Any]], wanted_id: Any) -> dict[str, Any] | None:
    for m in messages:
        if m.get("id") == wanted_id:
            return m
    return None


def probe_mcp(url: str, token: str | None = None, timeout: float = 2.5) -> dict[str, Any]:
    """Do one initialize + tools/list against a Streamable HTTP MCP endpoint."""
    base = {"name": "", "url": url, "online": False, "auth": None, "toolCount": None, "latencyMs": None,
            "instructionsChars": None, "hasContextBudget": False, "error": None}
    if requests is None:
        return {**base, "error": "Python requests 不可用"}
    t0 = time.perf_counter()
    session = requests.Session()
    headers = {
        "Content-Type": "application/json",
        "Accept": "application/json, text/event-stream",
    }
    if token:
        headers["X-MCP-Capability-Token"] = token
    init_body = {
        "jsonrpc": "2.0",
        "id": 1,
        "method": "initialize",
        "params": {
            "protocolVersion": "2025-06-18",
            "capabilities": {},
            "clientInfo": {"name": "ue-context-monitor", "version": SERVER_VERSION},
        },
    }
    try:
        r = _mcp_post(session, url, headers, init_body, (0.8, timeout))
        if r.status_code in (401, 403):
            return {**base, "auth": False, "error": f"HTTP {r.status_code}（需要/缺少 capability token）", "latencyMs": int((time.perf_counter() - t0) * 1000)}
        if r.status_code >= 400:
            return {**base, "auth": True, "error": f"HTTP {r.status_code}"}
        msgs = _extract_json_messages(r.text)
        init = _pick_response(msgs, 1)
        if not init or init.get("error"):
            return {**base, "auth": True, "error": "initialize 返回异常"}
        result = init.get("result") if isinstance(init.get("result"), dict) else {}
        proto = result.get("protocolVersion") or "2025-06-18"
        info = result.get("serverInfo") if isinstance(result.get("serverInfo"), dict) else {}
        instr = str(result.get("instructions") or "")
        instr_chars = len(instr)
        has_budget = ENGINEWIRE_BUDGET_MARKER in instr
        sid = r.headers.get("Mcp-Session-Id") or r.headers.get("mcp-session-id")
        if sid:
            headers["Mcp-Session-Id"] = sid
        headers["MCP-Protocol-Version"] = proto
        try:
            session.post(url, headers=headers, json={"jsonrpc": "2.0", "method": "notifications/initialized", "params": {}}, timeout=(0.8, timeout))
        except Exception:
            pass
        r2 = _mcp_post(session, url, headers, {"jsonrpc": "2.0", "id": 2, "method": "tools/list", "params": {}}, (0.8, timeout))
        if r2.status_code >= 400:
            return {**base, "auth": True, "name": str(info.get("name") or ""), "error": f"tools/list HTTP {r2.status_code}",
                    "instructionsChars": instr_chars, "hasContextBudget": has_budget}
        msgs2 = _extract_json_messages(r2.text)
        lst = _pick_response(msgs2, 2)
        count = None
        tools: list[dict[str, Any]] = []
        if lst and isinstance(lst.get("result"), dict):
            tools = lst["result"].get("tools") or []
            count = len(tools)
        return {
            "name": str(info.get("name") or ""),
            "url": url,
            "online": True,
            "auth": True,
            "toolCount": count,
            "toolsPreview": [str(t.get("name")) for t in tools[:8] if isinstance(t, dict)],
            "latencyMs": int((time.perf_counter() - t0) * 1000),
            "protocolVersion": proto,
            "serverTitle": info.get("title") or info.get("name") or "",
            "instructionsChars": instr_chars,
            "hasContextBudget": has_budget,
            "error": None,
        }
    except requests.RequestException as exc:
        return {**base, "error": "连不上（端口没有监听）", "latencyMs": int((time.perf_counter() - t0) * 1000)}
    except Exception as exc:
        return {**base, "error": str(exc), "latencyMs": int((time.perf_counter() - t0) * 1000)}
    finally:
        try:
            session.close()
        except Exception:
            pass


def _configured_mcp_urls(project: str) -> list[tuple[str, str]]:
    """Return extra local MCP endpoints from Codex config that mention Unreal."""
    out: list[tuple[str, str]] = []
    cfg = _global_config()
    servers = cfg.get("mcp_servers")
    if not isinstance(servers, dict):
        return out
    for name, spec in servers.items():
        if not isinstance(spec, dict):
            continue
        url = spec.get("url")
        if not isinstance(url, str):
            continue
        low = (name + " " + url).lower()
        if ("127.0.0.1" in url or "localhost" in url) and ("unreal" in low or "enginewire" in low or "ue_" in low):
            out.append((str(name), url))
    return out


def _compute_mcp_health(project: str) -> dict[str, Any]:
    now = time.time()
    candidates: list[dict[str, Any]] = []
    seen: set[str] = set()

    def add(name: str, label: str, url: str, kind: str = ""):
        if url in seen:
            return
        seen.add(url)
        candidates.append({"id": name, "label": label, "url": url, "kind": kind})

    # EngineWire's default native endpoint. Uses the project's capability token.
    ew_url = os.environ.get("UE_CONTEXT_MONITOR_ENGINEWIRE_URL") or "http://127.0.0.1:3000/mcp"
    add("enginewire", "EngineWire", ew_url, "enginewire")
    old_url = os.environ.get("UE_CONTEXT_MONITOR_OFFICIAL_URL") or "http://127.0.0.1:8000/mcp"
    add("uemcp", "UE MCP", old_url, "official")
    for name, url in _configured_mcp_urls(project):
        add("cfg:" + name, name, url, "configured")

    token = _enginewire_token(project)
    results: list[dict[str, Any]] = []
    for c in candidates:
        t = token if c["kind"] == "enginewire" else None
        p = probe_mcp(c["url"], t)
        p.update({"id": c["id"], "label": c["label"], "kind": c["kind"]})
        results.append(p)

    online = [r for r in results if r.get("online")]
    primary = online[0] if online else results[0]
    value = {
        "checkedAt": now,
        "online": bool(online),
        "checking": False,
        "primary": primary,
        "servers": results,
    }
    return value


def _checking_mcp_health(project: str) -> dict[str, Any]:
    return {
        "checkedAt": 0.0,
        "online": False,
        "checking": True,
        "primary": {
            "id": "enginewire", "label": "EngineWire", "url": "",
            "kind": "enginewire", "online": False, "auth": None,
            "toolCount": None, "latencyMs": None, "error": "正在检测…",
        },
        "servers": [],
    }


def _health_refresh_bg(project: str) -> None:
    global _HEALTH_CACHE
    try:
        value = _compute_mcp_health(project)
    except Exception as exc:
        value = _checking_mcp_health(project)
        value["checking"] = False
        value["primary"]["error"] = "检测失败：" + str(exc)
    with _HEALTH_LOCK:
        _HEALTH_CACHE.update({"at": time.time(), "value": value, "project": project, "refreshing": False})


def get_mcp_health(project: str, force: bool = False) -> dict[str, Any]:
    """Return MCP health without blocking the UI polls.

    force=True keeps the old synchronous behaviour for the ue_mcp_health tool.
    Otherwise a stale value is returned while a background thread refreshes it:
    online entries every 10 s, offline entries every 30 s.
    """
    global _HEALTH_CACHE
    if force:
        value = _compute_mcp_health(project)
        with _HEALTH_LOCK:
            _HEALTH_CACHE.update({"at": time.time(), "value": value, "project": project, "refreshing": False})
        return value
    now = time.time()
    with _HEALTH_LOCK:
        c = _HEALTH_CACHE
        value = c.get("value")
        same_project = c.get("project") == project
        if same_project and value is not None:
            ttl = _HEALTH_TTL_ONLINE if value.get("online") else _HEALTH_TTL_OFFLINE
            if now - float(c.get("at") or 0.0) < ttl:
                return value
        start = not c.get("refreshing")
        if start:
            c["refreshing"] = True
        stale = value if same_project else None
    if start:
        threading.Thread(target=_health_refresh_bg, args=(project,), daemon=True, name="ue-health-refresh").start()
    return stale if stale is not None else _checking_mcp_health(project)


# ---------------------------------------------------------------------------
# image compression


def _open_image_bytes(data: bytes):
    if Image is None:
        raise RuntimeError("Pillow 未安装")
    return Image.open(io.BytesIO(data))


def _to_rgb(im):
    # Preserve orientation, composite transparency onto white before JPEG.
    if ImageOps is not None:
        try:
            im = ImageOps.exif_transpose(im)
        except Exception:
            pass
    if im.mode in ("RGBA", "LA") or (im.mode == "P" and "transparency" in im.info):
        rgba = im.convert("RGBA")
        bg = Image.new("RGBA", rgba.size, (255, 255, 255, 255))
        bg.alpha_composite(rgba)
        return bg.convert("RGB")
    if im.mode != "RGB":
        return im.convert("RGB")
    return im


def compress_image_bytes(data: bytes, output: Path, max_side: int = MAX_IMAGE_SIDE, quality: int = DEFAULT_JPEG_QUALITY) -> dict[str, Any]:
    if Image is None:
        raise RuntimeError("Pillow 未安装；请先 pip install pillow")
    output.parent.mkdir(parents=True, exist_ok=True)
    im = _open_image_bytes(data)
    with im:
        src_w, src_h = im.size
        rgb = _to_rgb(im)
        w, h = rgb.size
        if max(w, h) > max_side:
            ratio = max_side / float(max(w, h))
            new_size = (max(1, round(w * ratio)), max(1, round(h * ratio)))
            rgb = rgb.resize(new_size, Image.Resampling.LANCZOS)
        tmp = output.with_name(output.name + f".{os.getpid()}.tmp")
        try:
            rgb.save(tmp, "JPEG", quality=quality, optimize=True, progressive=True)
            os.replace(tmp, output)
        finally:
            try:
                tmp.unlink()
            except FileNotFoundError:
                pass
        return {"width": rgb.width, "height": rgb.height, "sourceWidth": src_w, "sourceHeight": src_h, "outputPath": str(output)}


def compress_image_path(path: str, max_side: int = 1024, quality: int = 80, output: str | None = None) -> dict[str, Any]:
    src = Path(clean_path(path))
    if not src.is_file():
        raise FileNotFoundError(f"图片不存在：{path}")
    before = src.stat().st_size
    out = Path(clean_path(output)) if output else src.with_name(src.stem + "_small.jpg")
    if out.resolve() == src.resolve():
        raise ValueError("输出路径不能和原图相同（原图永远不会被覆盖）")
    data = src.read_bytes()
    meta = compress_image_bytes(data, out, max_side=max_side, quality=quality)
    after = out.stat().st_size
    percent = round((1 - after / before) * 100, 1) if before else 0
    return {
        "ok": True,
        "input": {"path": str(src), "bytes": before},
        "output": {"path": str(out), "bytes": after, "width": meta["width"], "height": meta["height"]},
        "maxSide": max_side,
        "quality": quality,
        "savedBytes": before - after,
        "savedPercent": percent,
        "noSaving": after >= before,
        "message": f"{src.name} → {out.name}：{_fmt_bytes(before)} → {_fmt_bytes(after)}（{'+' if percent < 0 else '−'}{abs(percent):.1f}%）",
        "originalUntouched": True,
    }


def compress_image_base64(data_b64: str, filename: str | None = None, max_side: int = 1024, quality: int = 80, output: str | None = None) -> dict[str, Any]:
    payload = data_b64.strip()
    if payload.startswith("data:"):
        comma = payload.find(",")
        if comma >= 0:
            payload = payload[comma + 1 :]
    try:
        raw = base64.b64decode(payload, validate=False)
    except (binascii.Error, ValueError) as exc:
        raise ValueError("image_base64 不是有效的 base64") from exc
    before = len(raw)
    src_name = os.path.basename((filename or "image.png").replace("\\", "/")) or "image.png"
    stem = Path(src_name).stem
    if output:
        out = Path(clean_path(output))
    else:
        hashpart = __import__("hashlib").sha256(raw).hexdigest()[:8]
        out = DATA_HOME / "images" / f"{stem}_small_{hashpart}.jpg"
    meta = compress_image_bytes(raw, out, max_side=max_side, quality=quality)
    after = out.stat().st_size
    percent = round((1 - after / before) * 100, 1) if before else 0
    return {
        "ok": True,
        "input": {"path": src_name, "bytes": before},
        "output": {"path": str(out), "bytes": after, "width": meta["width"], "height": meta["height"]},
        "maxSide": max_side,
        "quality": quality,
        "savedBytes": before - after,
        "savedPercent": percent,
        "noSaving": after >= before,
        "message": f"{src_name} → {out.name}：{_fmt_bytes(before)} → {_fmt_bytes(after)}（{'+' if percent < 0 else '−'}{abs(percent):.1f}%）",
        "originalUntouched": True,
    }


# ---------------------------------------------------------------------------
# Hook state (shared with the PreToolUse hook)


def hook_state_path(session_id: str) -> Path:
    safe = re.sub(r"[^A-Za-z0-9_.-]+", "_", session_id or "unknown")[:120]
    return DATA_HOME / "hooks" / f"{safe}.json"


def load_hook_state(session_id: str) -> dict[str, Any]:
    p = hook_state_path(session_id)
    try:
        data = json.loads(p.read_text(encoding="utf-8"))
        if isinstance(data, dict):
            data.setdefault("images", {})
            data.setdefault("blocked", 0)
            data.setdefault("compressed", 0)
            return data
    except Exception:
        pass
    return {"images": {}, "blocked": 0, "compressed": 0}


def save_hook_state(session_id: str, state: dict[str, Any]) -> None:
    p = hook_state_path(session_id)
    p.parent.mkdir(parents=True, exist_ok=True)
    tmp = p.with_name(p.name + f".{os.getpid()}.tmp")
    tmp.write_text(json.dumps(state, ensure_ascii=False, indent=2), encoding="utf-8")
    os.replace(tmp, p)


# ---------------------------------------------------------------------------
# Compose the status object returned by tools and the UI


def _build_warnings(tracker: SessionTracker, threshold: dict[str, Any], err: dict[str, Any] | None, image_view: dict[str, Any]) -> list[dict[str, Any]]:
    warnings: list[dict[str, Any]] = []
    tokens = tracker.tokens
    th = threshold.get("value")
    if isinstance(tokens, int) and th:
        until = th - tokens
        if until <= 0:
            warnings.append(
                {
                    "code": "threshold_reached",
                    "severity": "warning",
                    "title": "已到自动压缩线",
                    "message": f"当前 {_fmt_int(tokens)} tokens，已到达/超过阈值 {_fmt_int(th)}。下一轮可能触发自动压缩。",
                    "fixes": [{"label": "生成交接摘要", "action": "handoff"}],
                }
            )
        elif until <= DANGER_BEFORE:
            warnings.append(
                {
                    "code": "threshold_close",
                    "severity": "warning",
                    "title": f"距自动压缩线只剩 {_fmt_int(until)} tokens",
                    "message": "马上就会触发自动压缩。可以先完成手头这一轮，或生成交接摘要。",
                    "fixes": [{"label": "生成交接摘要", "action": "handoff"}],
                }
            )
        elif until <= WARN_BEFORE:
            warnings.append(
                {
                    "code": "threshold_soon",
                    "severity": "warning",
                    "title": f"距自动压缩线还剩 {_fmt_int(until)} tokens",
                    "message": "快到自动压缩线了，先别一次塞太多图片或长输出。",
                    "fixes": [{"label": "生成交接摘要", "action": "handoff"}],
                }
            )
    if tracker.window and tokens and tokens / tracker.window >= 0.9 and not any(w["code"].startswith("threshold") for w in warnings):
        warnings.append(
            {
                "code": "context_window_high",
                "severity": "warning",
                "title": "上下文接近窗口上限",
                "message": f"已用 {tokens / tracker.window * 100:.0f}% 的窗口，容易触发 413 或强制压缩。",
                "fixes": [{"label": "生成交接摘要", "action": "handoff"}],
            }
        )
    if tracker.images_bytes > IMAGE_RECOMMENDED_BYTES:
        warnings.append(
            {
                "code": "images_large",
                "severity": "warning",
                "title": f"上下文内嵌图片约 {_fmt_bytes(tracker.images_bytes)}",
                "message": "图片会按 base64 再膨胀约 33%。建议压图，换新对话前别带上旧图片。",
                "fixes": [{"label": "去压图", "action": "focus_images"}],
            }
        )
    if tracker.fake_call_warning:
        warnings.append(
            {
                "code": "fake_tool_call",
                "severity": "warning",
                "title": "模型只写了工具名，没有真实 tool_call",
                "message": "上一条 assistant 文本出现了 to=mcp… 字样，但没有真正的工具调用。通常是压缩后工具上下文还没恢复。",
                "snippet": tracker.fake_snippet,
                "fixes": [{"label": "发送 /mcp reconnect", "action": "mcp_reconnect"}, {"label": "生成交接摘要", "action": "handoff"}],
            }
        )
    if err and err.get("category") == "content_blocked":
        warnings.append(
            {
                "code": "content_blocked",
                "severity": "warning",
                "title": "content_blocked：上游内容安全拦截",
                "message": "上一条请求被中转站拒绝。通常是同一会话里带了多张参考图（尤其是曾 view_image 的图）。建议开新对话，不要带旧图片。",
                "fixes": [{"label": "生成交接摘要", "action": "handoff"}],
            }
        )
    elif err and err.get("category") == "payload_too_large":
        warnings.append(
            {
                "code": "payload_too_large",
                "severity": "warning",
                "title": "413：请求体太大",
                "message": "上一次请求被 nginx 返回 413。通常是图片太多/太大（base64 会 +33%）。先压图，或开新对话只带压缩副本。",
                "fixes": [{"label": "去压图", "action": "focus_images"}, {"label": "生成交接摘要", "action": "handoff"}],
            }
        )
    elif err and err.get("category") == "other":
        warnings.append(
            {
                "code": "turn_error",
                "severity": "warning",
                "title": "上一轮有请求错误",
                "message": (err.get("message") or "未知错误")[:240],
                "fixes": [],
            }
        )
    return warnings


# ---------------------------------------------------------------------------
# EngineWire NativeMCPInstructions context budget (project-level, undoable)

ENGINEWIRE_BUDGET_MARKER = "UE Context Monitor budget for the unreal gateway"
ENGINEWIRE_BUDGET_TEXT = (
    "UE Context Monitor budget for the unreal gateway: always keep replies small. "
    "search: pass limit 4-6 and maxBytes 4096 (defaults are 12 and up to 24576 bytes). "
    "Use a 2-4 word verb+object query plus domain, tool or effect filters. Do not page search results unless a row fits. "
    "If a search row already has signature and executeCall, skip describe: fill params from signature and send executeCall. "
    "Otherwise send the chosen nextCall to describe; when browsing use limit 4-6; use param to inspect one parameter only. "
    "List reads: control_actor.list with params.summary=true returns counts only (about 2 KB vs 57 KB at limit 100); "
    "otherwise use filter, className, tag, folder or near, and limit 20 or less. "
    "inspect.query_object lookup=list is the same full actor list (about 60 KB at limit 100); "
    "use actorName or objectPath metadata, bounding_box or export instead, or the actor summary. "
    "manage_effect.get_niagara_info is about 8 KB per call: reuse earlier results. "
    "Reuse earlier search results and capabilities; do not repeat identical search, describe or execute calls. "
    "Read warnings[] and fix them. Never dump all actors or whole catalogs when a summary or filter answers the question."
)


def _enginewire_section_bounds(lines: list[str]) -> tuple[int, int] | None:
    start = None
    for i, line in enumerate(lines):
        m = re.match(r"^\s*\[(.+?)\]\s*$", line)
        if m and m.group(1).strip().lstrip("/").lower() == "script/enginewire.enginewiresettings":
            start = i
            break
    if start is None:
        return None
    end = len(lines)
    for j in range(start + 1, len(lines)):
        if re.match(r"^\s*\[.+?\]\s*$", lines[j]):
            end = j
            break
    return start, end


def _enginewire_setting_index(lines: list[str], bounds: tuple[int, int] | None) -> int | None:
    if not bounds:
        return None
    for i in range(bounds[0] + 1, bounds[1]):
        if lines[i].strip().lower().startswith("nativemcpinstructions="):
            return i
    return None


def _enginewire_unquote(raw: str) -> str:
    s = raw.strip()
    if len(s) >= 2 and s[0] == '"' and s[-1] == '"':
        s = s[1:-1].replace('\\"', '"').replace("\\\\", "\\")
    return s


def _enginewire_instruction_line() -> str:
    escaped = ENGINEWIRE_BUDGET_TEXT.replace("\\", "\\\\").replace('"', '\\"')
    return 'NativeMCPInstructions="' + escaped + '"'


def enginewire_budget_status(project_path: str | None) -> dict[str, Any]:
    project = canonical_project(project_path)
    if not project:
        return {"supported": False, "applied": False, "state": "no_project", "configPath": None}
    cfg = Path(project) / "Config" / "DefaultGame.ini"
    base = {"supported": False, "applied": False, "state": "unsupported", "configPath": str(cfg)}
    if not cfg.is_file():
        return base
    try:
        lines = cfg.read_text(encoding="utf-8-sig", errors="replace").splitlines()
        bounds = _enginewire_section_bounds(lines)
        if not bounds:
            return base
        idx = _enginewire_setting_index(lines, bounds)
        value = ""
        if idx is not None:
            value = _enginewire_unquote(lines[idx].split("=", 1)[1])
        if idx is None:
            state = "missing"
        elif ENGINEWIRE_BUDGET_MARKER in value:
            state = "applied"
        else:
            state = "custom"
        return {
            "supported": True,
            "applied": state == "applied",
            "state": state,
            "configPath": str(cfg),
            "customChars": len(value) if state == "custom" else None,
            "budgetChars": len(ENGINEWIRE_BUDGET_TEXT) if state == "applied" else None,
        }
    except Exception as exc:
        return {**base, "supported": True, "state": "error", "error": str(exc)}


def _enginewire_write_lines(cfg: Path, bom: bool, nl: str, lines: list[str], had_trailing_newline: bool) -> None:
    text = nl.join(lines) + (nl if had_trailing_newline else "")
    data = (b"\xef\xbb\xbf" if bom else b"") + text.encode("utf-8")
    tmp = cfg.with_name(cfg.name + ".ucm.tmp")
    tmp.write_bytes(data)
    os.replace(tmp, cfg)


def apply_enginewire_budget(project_path: str | None) -> dict[str, Any]:
    project = canonical_project(project_path)
    st = enginewire_budget_status(project)
    if not st.get("supported"):
        raise ValueError("没有找到 EngineWire 设置段 [/Script/EngineWire.EngineWireSettings]，未改动。")
    if st.get("state") == "applied":
        return st
    if st.get("state") == "custom":
        raise ValueError("项目已有自定义 NativeMCPInstructions，未覆盖。请手动合并或清空后再试。")
    if st.get("state") != "missing":
        raise ValueError(st.get("error") or "无法检查 EngineWire 配置，未改动。")
    cfg = Path(project) / "Config" / "DefaultGame.ini"
    raw = cfg.read_bytes()
    bom = raw.startswith(b"\xef\xbb\xbf")
    text = raw.decode("utf-8-sig")
    nl = "\r\n" if "\r\n" in text else "\n"
    lines = text.splitlines()
    bounds = _enginewire_section_bounds(lines)
    if not bounds:
        raise ValueError("EngineWire 设置段消失了，未改动。")
    insert_at = bounds[1]
    while insert_at > bounds[0] + 1 and not lines[insert_at - 1].strip():
        insert_at -= 1
    lines.insert(insert_at, _enginewire_instruction_line())
    _enginewire_write_lines(cfg, bom, nl, lines, text.endswith(("\n", "\r")))
    out = enginewire_budget_status(project)
    out["changed"] = True
    return out


def revert_enginewire_budget(project_path: str | None) -> dict[str, Any]:
    project = canonical_project(project_path)
    st = enginewire_budget_status(project)
    if not st.get("supported"):
        raise ValueError("没有找到 EngineWire 设置段，未改动。")
    if st.get("state") == "custom":
        raise ValueError("这个项目的 NativeMCPInstructions 不是 UE 续航写入的，不会动它。")
    if st.get("state") != "applied":
        return st
    cfg = Path(project) / "Config" / "DefaultGame.ini"
    raw = cfg.read_bytes()
    bom = raw.startswith(b"\xef\xbb\xbf")
    text = raw.decode("utf-8-sig")
    nl = "\r\n" if "\r\n" in text else "\n"
    lines = text.splitlines()
    idx = _enginewire_setting_index(lines, _enginewire_section_bounds(lines))
    if idx is None:
        return enginewire_budget_status(project)
    value = _enginewire_unquote(lines[idx].split("=", 1)[1])
    if value.strip() != ENGINEWIRE_BUDGET_TEXT:
        raise ValueError("NativeMCPInstructions 里还有额外内容，未自动撤销。请手动编辑那一行。")
    lines.pop(idx)
    _enginewire_write_lines(cfg, bom, nl, lines, text.endswith(("\n", "\r")))
    out = enginewire_budget_status(project)
    out["changed"] = True
    return out


def build_status(project_path: str | None = None, session_id: str | None = None) -> dict[str, Any]:
    project = canonical_project(project_path)
    projects = list_recent_projects()
    if not project:
        return {
            "ok": False,
            "version": SERVER_VERSION,
            "error": "project_required",
            "message": "没有指定项目路径，也找不到最近的 Codex 会话。请传入当前项目的 project_path（项目目录）。",
            "generatedAt": _now(),
        }
    threshold = threshold_info(project)
    rows = _recent_threads_from_db(project, limit=30)
    if not rows:
        rows = _recent_threads_from_files(project, limit=30)
    recent = list_recent_sessions(project, limit=8, rows=rows)
    requested_session = str(session_id or "").strip()
    selected_row = None
    if requested_session:
        selected_row = next((r for r in rows if str(r.get("id") or "").lower() == requested_session.lower()), None)
        if selected_row is None:
            more = _recent_threads_from_db(project, limit=100)
            if more:
                rows = more
                recent = list_recent_sessions(project, limit=8, rows=rows)
                selected_row = next((r for r in rows if str(r.get("id") or "").lower() == requested_session.lower()), None)
        if selected_row is None:
            for item in recent:
                item["active"] = False
            return {
                "ok": False,
                "version": SERVER_VERSION,
                "error": "session_not_found",
                "message": "没有找到指定的 Codex 会话；可能已被归档或删除。",
                "project": project,
                "threshold": threshold,
                "recentProjects": projects,
                "recentSessions": recent,
                "generatedAt": _now(),
            }
    if not rows:
        return {
            "ok": False,
            "version": SERVER_VERSION,
            "error": "no_session",
            "message": f"没有找到项目 {project} 的 Codex 会话。",
            "project": project,
            "threshold": threshold,
            "recentProjects": projects,
            "recentSessions": recent,
            "generatedAt": _now(),
        }
    row = selected_row or rows[0]
    path = row.get("absolute_path") or row.get("rollout_path")
    if not path or not Path(str(path)).exists():
        # DB row may point to a session whose file is gone; try a file scan.
        file_rows = _recent_threads_from_files(project, limit=40)
        if file_rows:
            if requested_session:
                match = next((r for r in file_rows if str(r.get("id") or "").lower() == requested_session.lower()), None)
                if match is not None:
                    row = match
            else:
                row = file_rows[0]
            path = row.get("absolute_path") or row.get("rollout_path")
    if not path:
        return {"ok": False, "version": SERVER_VERSION, "error": "no_session", "message": "没有可读取的会话文件。", "project": project, "threshold": threshold, "recentProjects": projects, "recentSessions": recent, "generatedAt": _now()}

    tracker = _get_tracker(str(path)).refresh()
    errs = thread_errors(tracker.session_id or row.get("id"))
    latest_error = None
    if errs:
        latest = errs[0]
        success_at = (tracker.last_task_complete or {}).get("at")
        latest["active"] = not (success_at and latest.get("at") and latest["at"] <= success_at)
        latest_error = latest
    active_err = latest_error if latest_error and latest_error.get("active") else None

    ledger = load_hook_state(tracker.session_id or str(row.get("id") or ""))
    image_view = {"blocked": int(ledger.get("blocked") or 0), "compressed": int(ledger.get("compressed") or 0), "seen": len(ledger.get("images") or {})}

    warnings = _build_warnings(tracker, threshold, active_err, image_view)

    tokens = tracker.tokens
    window = tracker.window
    used_pct = round(tokens / window * 100, 1) if tokens and window else None
    th = threshold.get("value")
    until = (th - tokens) if th and tokens is not None else None
    if tokens is None:
        level = "unknown"
    elif warnings:
        level = "danger" if any(w.get("severity") == "danger" for w in warnings) else "warn"
    else:
        level = "ok"

    mc = get_mcp_health(project)
    primary = mc.get("primary") or {}
    ewb = enginewire_budget_status(project)
    composition = tracker.composition_snapshot()

    active_session_id = tracker.session_id or row.get("id")
    for item in recent:
        item["active"] = str(item.get("id") or "").lower() == str(active_session_id or "").lower()
    snapshot = tracker.as_snapshot()
    # Don't expose large/noisy fields in UI payload.
    snapshot.pop("history", None)
    snapshot.pop("compactions", None)
    snapshot.pop("fakeCallSnippet", None)

    last_comp = tracker.last_compaction
    last_turn = tracker.last_task_complete

    return {
        "ok": True,
        "version": SERVER_VERSION,
        "generatedAt": _now(),
        "project": project,
        "session": snapshot,
        "usage": {
            "tokens": tokens,
            "window": window,
            "usedPct": used_pct,
            "threshold": th,
            "thresholdSource": threshold.get("source"),
            "thresholdLabel": threshold.get("label"),
            "thresholdDetail": threshold.get("detail"),
            "thresholdMeta": threshold,
            "untilThreshold": until,
            "level": level,
            "totalTokens": tracker.total_tokens,
        },
        "compaction": {
            "count": len(tracker.compactions),
            "lastAt": (last_comp or {}).get("at"),
            "lastBefore": (last_comp or {}).get("before"),
            "lastAfter": (last_comp or {}).get("after"),
        },
        "tools": {"count": tracker.tool_calls, "lastAt": (tracker.last_tool_call or {}).get("at"), "lastName": (tracker.last_tool_call or {}).get("name")},
        "timing": {
            "lastDurationMs": (last_turn or {}).get("duration_ms"),
            "lastTtftMs": (last_turn or {}).get("time_to_first_token_ms"),
            "lastCompletedAt": (last_turn or {}).get("at"),
            "turnActive": tracker.turn_active,
        },
        "images": {
            "count": tracker.images_count,
            "bytes": tracker.images_bytes,
            "ledger": image_view,
            "recommendedBytes": IMAGE_RECOMMENDED_BYTES,
            "estimated": True,
        },
        "warnings": warnings,
        "error": active_err,
        "recentErrors": errs[:5],
        "mcp": {
            "online": mc.get("online"),
            "checking": bool(mc.get("checking")),
            "name": primary.get("label"),
            "toolCount": primary.get("toolCount"),
            "latencyMs": primary.get("latencyMs"),
            "url": primary.get("url"),
            "auth": primary.get("auth"),
            "error": primary.get("error"),
            "instructionsChars": primary.get("instructionsChars"),
            "hasContextBudget": bool(primary.get("hasContextBudget")),
            "servers": mc.get("servers", []),
        },
        "enginewireBudget": ewb,
        "composition": composition,
        "history": tracker.history[-120:],
        "recentSessions": recent,
        "selectedSessionId": active_session_id,
        "recentProjects": projects,
    }



def status_text(s: dict[str, Any]) -> str:
    if not s.get("ok"):
        return f"UE 续航\n{s.get('message', '未找到当前会话')}\n项目：{s.get('project', '')}"
    u = s["usage"]
    c = s["compaction"]
    t = s["timing"]
    m = s["mcp"]
    sess = s["session"]
    lines = [f"UE 续航 · {Path(s['project']).name}"]
    lines.append(f"级别：{u['level']} · 已用 {_fmt_int(u['tokens'])} / {_fmt_int(u['window'])} tokens ({u['usedPct']}%)")
    if u.get("threshold"):
        lines.append(f"阈值 {_fmt_int(u['threshold'])}（来源 {u['thresholdLabel']}）· 距线 {_fmt_int(u['untilThreshold'])} tokens")
    else:
        lines.append("未设置自动压缩阈值")
    if c.get("count"):
        lines.append(f"自动压缩 {c['count']} 次 · 最近 {_fmt_hms(c.get('lastAt'))}" + (f" · {_fmt_int(c.get('lastBefore'))} → {_fmt_int(c.get('lastAfter'))}" if c.get("lastBefore") is not None else ""))
    lines.append(f"实际工具调用 {s['tools']['count']} 次" + (f" · 最后 {_fmt_hms(s['tools'].get('lastAt'))}" if s['tools'].get('lastAt') else ""))
    if t.get("lastTtftMs") is not None:
        lines.append(f"上次完成的轮次：首 token {t['lastTtftMs'] / 1000:.1f}s，整轮 {_fmt_duration(t['lastDurationMs'])}")
    if sess.get("model"):
        lines.append(f"模型 {sess['model']}" + (f" · reasoning {sess['reasoningEffort']}" if sess.get("reasoningEffort") else ""))
    if m.get("online"):
        lines.append(f"UE 工具：{m.get('name') or '在线'} · {m.get('toolCount') if m.get('toolCount') is not None else '?'} 个工具 · {m.get('latencyMs')} ms")
    elif m.get("checking"):
        lines.append("UE 工具：检测中…（后台探测，稍后刷新即可）")
    else:
        lines.append("UE 工具：未连接（3000 / 8000 都没在监听）")
    eb = s.get("enginewireBudget") or {}
    if eb.get("supported"):
        if eb.get("state") == "applied":
            lines.append("EngineWire 上下文优化：已写入（" + str(eb.get("budgetChars")) + " 字符说明；重启 UE 生效）")
        elif eb.get("state") == "custom":
            lines.append("EngineWire 上下文优化：已有自定义说明，不覆盖")
        elif eb.get("state") == "missing":
            lines.append("EngineWire 上下文优化：未启用（可在仪表盘点「优化」）")
    im = s["images"]
    img_line = f"上下文内嵌图片 {im['count']} 张 · {_fmt_bytes(im['bytes'])} · 重复 view_image 已拦 {im['ledger'].get('blocked', 0)} 次"
    if im.get("count") and not any(int(im["ledger"].get(k) or 0) for k in ("seen", "compressed", "blocked")):
        img_line += " · Hook 未见触发（可能尚未在 Codex/Hooks 信任）"
    lines.append(img_line)
    if s["warnings"]:
        lines.append("注意：")
        for w in s["warnings"]:
            lines.append(f"- {w['title']}：{w['message']}")
    else:
        lines.append("注意：目前没有告警")
    return "\n".join(lines)


# ---------------------------------------------------------------------------
# MCP tool definitions


def tool_definitions() -> list[dict[str, Any]]:
    status_tools = [
        {
            "name": "ue_context_status",
            "title": "UE 续航状态",
            "description": "查看当前 UE 项目的 Codex 上下文状态：tokens、阈值、自动压缩、工具调用、异常、图片账本。只读本机会话日志，返回一段简短文字摘要（不打开大面板）。请传入当前项目目录 project_path（通常是当前工作目录）。需要完整仪表盘时改用 ue_show_dashboard。",
            "inputSchema": {"type": "object", "properties": {"project_path": {"type": "string", "description": "必填：当前项目的根目录（或 .uproject 路径）；传当前工作目录 cwd。"}, "session_id": {"type": "string", "description": "可选：只看某个 Codex 会话的 thread id；不传则看该项目最近活跃的会话。"}}, "required": ["project_path"], "additionalProperties": False},
            "annotations": {"readOnlyHint": True, "openWorldHint": False},
        },
        {
            "name": "ue_show_dashboard",
            "title": "打开 UE 续航 仪表盘",
            "description": "仅当用户明确要求打开完整仪表盘/面板/监控时使用，打开 UE 续航 MCP App 大面板（实时上下文、阈值设置、图片压缩、诊断）。默认打开在右侧面板；普通的“看下 UE 续航”用 ue_context_status 的文字摘要即可。请传入当前项目目录 project_path（线程入口点打开时可省略，会回退到最近的 UE 会话）。",
            "inputSchema": {"type": "object", "properties": {"project_path": {"type": "string", "description": "当前项目的根目录（通常为当前工作目录 cwd）"}, "session_id": {"type": "string", "description": "可选：指定要查看的 Codex 会话 thread id。"}}, "additionalProperties": False},
            "annotations": {"readOnlyHint": True, "openWorldHint": False},
            "_meta": {"ui": {"resourceUri": UI_URI}, "openai/ui": {"entrypoints": [{"type": "thread"}]}},
        },
        {
            "name": "ue_open_dashboard_window",
            "title": "打开 UE 续航 独立窗口",
            "description": "打开独立的 UE 续航 窗口（本地 Edge/Chrome app 窗口，无地址栏）。用户说“打开独立窗口/弹出面板”时使用；也可以从 MCP App 的「独立窗口」按钮触发。",
            "inputSchema": {"type": "object", "properties": {"project_path": {"type": "string", "description": "当前项目目录（通常为当前工作目录 cwd）"}}, "additionalProperties": False},
            "annotations": {"readOnlyHint": False, "openWorldHint": False},
        },
        {
            "name": "ue_add_project",
            "title": "添加已有 UE 项目",
            "description": "把一个已经存在的 UE 项目目录登记到 UE 续航的项目菜单（只登记，不创建工程）。目录里必须有 .uproject。用于 Codex 还没在该项目里聊过天、最近项目列表发现不了它的情况。",
            "inputSchema": {"type": "object", "properties": {"path": {"type": "string", "description": "UE 项目根目录（包含 .uproject），也可是 .uproject 文件路径"}}, "required": ["path"], "additionalProperties": False},
            "annotations": {"readOnlyHint": False, "openWorldHint": False},
        },
        {
            "name": "ue_pick_project_folder",
            "title": "选择已有 UE 项目文件夹",
            "description": "打开系统的“选择文件夹”对话框，让用户选择一个已存在的 UE 项目根目录（包含 .uproject）。用在「添加已有项目…」里的“选择文件夹…”按钮；取消返回空 path。",
            "inputSchema": {"type": "object", "properties": {"initial": {"type": "string", "description": "可选：对话框起始目录（通常是当前项目或已填写的项目路径）"}}, "additionalProperties": False},
            "annotations": {"readOnlyHint": True, "openWorldHint": False},
        },
        {
            "name": "ue_remove_project",
            "title": "移除手动添加的项目",
            "description": "只从 UE 续航 的项目菜单移除一个手动添加的已有项目，不删除任何磁盘文件，也不影响 Codex 最近会话自动发现的项目。",
            "inputSchema": {"type": "object", "properties": {"path": {"type": "string", "description": "要移除的项目路径（必须是手动添加的）"}}, "required": ["path"], "additionalProperties": False},
            "annotations": {"readOnlyHint": False, "openWorldHint": False},
        },
    ]
    return status_tools + [
        {
            "name": "ue_compress_image",
            "title": "压缩图片",
            "description": "把本地图片压成 1024px 的 JPG 副本（原图不动）。给 Codex 看大图/参考图之前先调用；返回压缩后的 path，之后 view_image 用该 path。也支持 UI 传来的 image_base64 + filename。",
            "inputSchema": {
                "type": "object",
                "properties": {
                    "path": {"type": "string", "description": "本地图片路径（与 image_base64 二选一）"},
                    "image_base64": {"type": "string", "description": "UI 拖入图片时传入的 base64（与 path 二选一）"},
                    "filename": {"type": "string", "description": "配合 image_base64 的原始文件名"},
                    "max_side": {"type": "integer", "default": 1024, "minimum": 128, "maximum": 4096},
                    "quality": {"type": "integer", "default": 80, "minimum": 20, "maximum": 95},
                    "output": {"type": "string", "description": "可选输出路径；不传则用原目录的 <name>_small.jpg 或 UI 图片缓存目录"},
                },
                "additionalProperties": False,
            },
            "annotations": {"readOnlyHint": False, "destructiveHint": False, "openWorldHint": False},
        },
        {
            "name": "ue_open_image",
            "title": "查看原图",
            "description": "用系统默认看图应用打开本机原始图片（原图），不把图片读入 Codex 上下文。只在用户点击“看原图”或明确要求打开本机图片时使用。",
            "inputSchema": {"type": "object", "properties": {"path": {"type": "string", "description": "本地图片路径（例如压缩前的原图）"}}, "required": ["path"], "additionalProperties": False},
            "annotations": {"readOnlyHint": False, "openWorldHint": False},
        },
        {
            "name": "ue_mcp_health",
            "title": "UE MCP 健康检查",
            "description": "检查 UE 工具连接：EngineWire（127.0.0.1:3000/mcp）和内置 UE MCP（127.0.0.1:8000/mcp），返回是否可用、工具数、延迟。可传 url 单独探测。",
            "inputSchema": {"type": "object", "properties": {"url": {"type": "string", "description": "可选；不传则自动探测已知 endpoint"}, "project_path": {"type": "string", "description": "当前项目目录（用于找 EngineWire token）"}}},
            "annotations": {"readOnlyHint": True, "openWorldHint": False},
        },
        {
            "name": "ue_enginewire_budget",
            "title": "EngineWire 上下文预算",
            "description": "查看/写入当前 UE 项目里 EngineWire 的 NativeMCPInstructions（只影响发给 AI 的 MCP 说明，不改 UE 代码）。action=status 只读；action=apply 写入 UE 续航的上下文预算说明；action=revert 只撤销 UE 续航写入的那一行。遇到已有自定义 NativeMCPInstructions 不会覆盖。仅在用户明确要求优化/撤销 EngineWire 上下文时使用（仪表盘「优化」按钮也调用它）。",
            "inputSchema": {
                "type": "object",
                "properties": {
                    "action": {"type": "string", "enum": ["status", "apply", "revert"], "default": "status", "description": "status = 只读查看；apply = 写入预算说明；revert = 撤销 UE 续航写入的说明"},
                    "project_path": {"type": "string", "description": "当前项目目录（通常为当前工作目录 cwd）"},
                },
                "required": ["project_path"],
                "additionalProperties": False,
            },
            "annotations": {"readOnlyHint": False, "destructiveHint": False, "openWorldHint": False},
        },
        {
            "name": "ue_set_auto_compact_threshold",
            "title": "设置自动压缩阈值",
            "description": "仅在用户明确要求修改自动压缩阈值时使用。写入当前项目的 .codex/config.toml 的 model_auto_compact_token_limit，并把当前项目登记为 trusted。传 tokens=0 可删除项目阈值。新对话生效。",
            "inputSchema": {
                "type": "object",
                "properties": {
                    "tokens": {"type": "integer", "minimum": 0, "maximum": 1000000, "description": "新的自动压缩阈值（tokens）；0 = 删除项目阈值"},
                    "project_path": {"type": "string", "description": "当前项目目录（通常为当前工作目录 cwd）"},
                },
                "required": ["tokens", "project_path"],
                "additionalProperties": False,
            },
            "annotations": {"readOnlyHint": False, "destructiveHint": False, "openWorldHint": False},
        },
        {
            "name": "ue_digest_log",
            "title": "UE 日志压缩摘要",
            "description": "在读取 UBT / Live Coding / UnrealEditor / 崩溃日志等大文本日志之前先调用。本地去重合并 error/fatal 行，返回唯一错误类型、出现次数、首末行号与时间、示例与调用栈上下文、末尾摘要，并严格限制输出字数；原日志不会进上下文。默认也会搜索 warning（include_warnings=true 才纳入）。",
            "inputSchema": {
                "type": "object",
                "properties": {
                    "path": {"type": "string", "description": "日志 / 构建输出文本文件路径（必填）"},
                    "max_errors": {"type": "integer", "minimum": 1, "maximum": 20, "default": 6, "description": "最多显示多少类错误（按 fatal→error→warning、次数降序）"},
                    "include_warnings": {"type": "boolean", "default": False, "description": "是否也合并 warning 行"},
                    "max_chars": {"type": "integer", "minimum": 1500, "maximum": 12000, "default": 6000, "description": "摘要文字的最大字符数（含换行）；结构化内容另存"},
                },
                "required": ["path"],
                "additionalProperties": False,
            },
            "annotations": {"readOnlyHint": True, "openWorldHint": False},
        },
        {
            "name": "ue_handoff_prompt",
            "title": "生成交接摘要提示",
            "description": "返回一段可直接发给 Codex 的“交接摘要”提示，以及当前上下文状态。用于换新对话前保留进度。",
            "inputSchema": {"type": "object", "properties": {"focus": {"type": "string", "description": "可选，想特别强调的内容"}, "project_path": {"type": "string", "description": "当前项目目录（通常为当前工作目录 cwd）"}}},
            "annotations": {"readOnlyHint": True, "openWorldHint": False},
        },
    ]


HANDOFF_TEMPLATE = (
    "请根据当前对话里已有的信息，写一份可以直接粘贴到新对话里的交接摘要。\n"
    "要求：\n"
    "1. 只使用当前对话里已有的信息；不要调用工具、不要读文件、不要执行命令。\n"
    "2. 只写事实，不要编造。以最新已确认的结论为准，被推翻的方案不要写进已完成。\n"
    "3. 分成：当前目标 / 已完成 / 关键文件与路径 / 尚未完成 / 下一步 / 注意事项。\n"
    "4. 关键文件用绝对路径；保留关键工具、参数、报错原文和失败原因；区分已验证和未验证。\n"
    "5. 保留用户明确的偏好与限制；不要把计划写成已完成。\n"
    "6. 用中文、紧凑的要点分条；1000 字以内；直接输出摘要正文，不要开场白或额外解释。\n"
    "7. 不要修改任何文件。\n"
)


# ---------------------------------------------------------------------------
# JSON-RPC handling


def _text_content(text: str) -> list[dict[str, Any]]:
    return [{"type": "text", "text": text}]


def _ok_result(structured: dict[str, Any], text: str) -> dict[str, Any]:
    return {"content": _text_content(text), "structuredContent": structured}


def _tool_error(message: str) -> dict[str, Any]:
    return {"isError": True, "content": _text_content(message)}


def open_local_image(path: str) -> dict[str, Any]:
    src = Path(clean_path(path))
    if not src.is_file():
        raise FileNotFoundError(f"图片不存在：{path}")
    if src.suffix.lower() not in (".png", ".jpg", ".jpeg", ".webp", ".bmp", ".gif", ".tif", ".tiff"):
        raise ValueError("只能打开图片文件")
    if os.name == "nt":
        os.startfile(str(src))  # type: ignore[attr-defined]
    elif sys.platform == "darwin":
        subprocess.Popen(["open", str(src)])
    else:
        subprocess.Popen(["xdg-open", str(src)])
    return {"ok": True, "path": str(src)}


# ---------------------------------------------------------------------------
# Log digest (ue_digest_log): compress huge UBT / Editor / crash logs locally

_DIGEST_MAX_READ = 64 * 1024 * 1024
_DIGEST_HEAD_READ = 16 * 1024 * 1024
_DIGEST_ANSI_RE = re.compile(r"\x1b\[[0-9;]*[A-Za-z]")
_DIGEST_PREFILTER_WORDS = (
    "error", "fatal", "fail", "exception", "assert", "ensure", "violation",
    "unhandled", "crash", "denied", "refused", "timeout", "timed out", "warn",
    "错误", "失败", "异常", "崩溃", "警告",
)
_DIGEST_TS_RE = re.compile(r"^\[(\d{4})[.-](\d{2})[.-](\d{2})[.-](\d{2})\.(\d{2})\.(\d{2}):(\d{3})\]")
_DIGEST_FRAME_RE = re.compile(r"^\[\s*\d+\]\s*")
_DIGEST_CAT_RE = re.compile(r"^Log[A-Za-z0-9_]+:\s*")
_DIGEST_SEV_PREFIX_RE = re.compile(r"^(?:Fatal error|Error|Warning|Warn|Display|Verbose|VeryVerbose):\s*", re.I)
_DIGEST_ERROR_RE = re.compile(
    r"(?i)(?:\b(?:fatal error|fatal|error|failed|failure|exception|assertion failed|assert failed|"
    r"ensure condition failed|ensure failed|check failed|unhandled|access violation|crash|"
    r"timed out|timeout|denied|refused)\b|\b(?:lnk|uht)\d+\b|\b[Cc]\d{4}\b|错误|失败|异常|崩溃)"
)
_DIGEST_WARN_RE = re.compile(r"(?i)(?:\bwarning\b|\bwarn\b|警告)")
_DIGEST_FATAL_RE = re.compile(
    r"(?i)(?:\bfatal\b|unhandled exception|access violation|assertion failed|assert failed|"
    r"ensure condition failed|ensure failed|check failed|crash|崩溃)"
)
_DIGEST_ZERO_RE = re.compile(
    r"(?i)(?:\b0\s*(?:error|warning)s?\b|\b(?:errors?|warnings?)\s*[:=]\s*0\b|\bno\s+(?:errors?|warnings?)\b)"
)
_DIGEST_CONTEXT_RE = re.compile(
    r"(?i)(?:^\s*at\s|^\[callstack\]|^0x[0-9a-f]+|^[A-Za-z0-9_.\-]+\.(?:dll|exe)!|"
    r"^(?:file|line|stack|caused by|note):|^\s{4,}\S|^while compiling|^with\s+)"
)


def _digest_timestamp(line: str) -> str | None:
    m = _DIGEST_TS_RE.match(_DIGEST_ANSI_RE.sub("", line).strip())
    if not m:
        return None
    return f"{m.group(1)}-{m.group(2)}-{m.group(3)} {m.group(4)}:{m.group(5)}:{m.group(6)}"


def _digest_severity(line: str, include_warnings: bool = False) -> str | None:
    clean = _DIGEST_ANSI_RE.sub("", line) if "\x1b" in line else line
    low = clean.strip().lower()
    if not low:
        return None
    if not any(word in low for word in _DIGEST_PREFILTER_WORDS):
        return None
    if _DIGEST_ZERO_RE.search(low):
        return None
    if _DIGEST_FATAL_RE.search(low):
        return "fatal"
    if _DIGEST_WARN_RE.search(low):
        return "warning" if include_warnings else None
    if _DIGEST_ERROR_RE.search(low):
        return "error"
    return None


def _digest_body(line: str) -> str:
    """Strip UE timestamp/frame/log-category/level prefixes from one log line."""
    s = _DIGEST_ANSI_RE.sub("", line).strip()
    for _ in range(4):
        before = s
        s = _DIGEST_TS_RE.sub("", s).lstrip()
        s = _DIGEST_FRAME_RE.sub("", s).lstrip()
        s = _DIGEST_CAT_RE.sub("", s).lstrip()
        s = _DIGEST_SEV_PREFIX_RE.sub("", s).lstrip()
        if s == before:
            break
    return s.strip()


def _digest_signature(body: str) -> str:
    s = re.sub(r"0x[0-9a-fA-F]+", "0x#", body)
    s = re.sub(r"\b[0-9a-fA-F]{8}(?:-[0-9a-fA-F]{4}){3}-[0-9a-fA-F]{12}\b", "<guid>", s)
    s = re.sub(r"\b\d+(?:\.\d+)?\b", "#", s)
    s = re.sub(r"\s+", " ", s).strip()
    return s[:200] or body[:200]


def _digest_context(lines: list[str], index: int, include_warnings: bool, limit: int = 4) -> list[str]:
    out: list[str] = []
    end = min(len(lines), index + 1 + limit + 3)
    for j in range(index + 1, end):
        raw = lines[j]
        if not raw.strip():
            break
        if _digest_severity(raw, include_warnings) is not None:
            break
        body = _digest_body(raw)
        if not _DIGEST_CONTEXT_RE.search(body):
            break
        out.append(body[:320])
        if len(out) >= limit:
            break
    return out


def digest_log(path: str, max_errors: int = 6, include_warnings: bool = False, max_chars: int = 6000) -> tuple[dict[str, Any], str]:
    """Read a (possibly huge) UE log, group errors, and return a bounded digest."""
    src = Path(clean_path(str(path or "")))
    if not src.exists():
        raise FileNotFoundError(f"日志文件不存在: {src}")
    if not src.is_file():
        raise ValueError(f"不是文件: {src}")
    size = src.stat().st_size
    truncated = size > _DIGEST_MAX_READ
    if truncated:
        with src.open("rb") as fh:
            head = fh.read(_DIGEST_HEAD_READ)
            fh.seek(size - (_DIGEST_MAX_READ - _DIGEST_HEAD_READ))
            raw = head + b"\n... [UE digest: middle omitted] ...\n" + fh.read()
    else:
        raw = src.read_bytes()
    encoding = "utf-16" if raw[:2] in (b"\xff\xfe", b"\xfe\xff") else "utf-8"
    text = raw.decode(encoding if encoding == "utf-16" else "utf-8-sig", errors="replace")
    lines = text.splitlines()
    groups: dict[str, dict[str, Any]] = {}
    for i, line in enumerate(lines, 1):
        severity = _digest_severity(line, include_warnings)
        if severity is None:
            continue
        body = _digest_body(line)
        sig = _digest_signature(body)
        key = sig.casefold()
        ts = _digest_timestamp(line)
        g = groups.get(key)
        if g is None:
            groups[key] = {
                "signature": sig,
                "severity": severity,
                "count": 1,
                "firstLine": i,
                "lastLine": i,
                "firstAt": ts,
                "lastAt": ts,
                "example": body[:500],
                "context": _digest_context(lines, i - 1, include_warnings),
            }
        else:
            g["count"] += 1
            g["lastLine"] = i
            if ts:
                g["lastAt"] = ts
            if g["firstAt"] is None and ts:
                g["firstAt"] = ts
    rank = {"fatal": 0, "error": 1, "warning": 2}
    ordered = sorted(groups.values(), key=lambda g: (rank.get(g["severity"], 9), -g["count"], g["firstLine"]))
    error_count = sum(g["count"] for g in ordered if g["severity"] != "warning")
    warning_count = sum(g["count"] for g in ordered if g["severity"] == "warning")
    kept = ordered[:max_errors]
    omitted_groups = len(ordered) - len(kept)
    omitted_lines = sum(g["count"] for g in ordered[max_errors:])
    tail: list[str] = []
    for line in reversed(lines):
        b = _digest_body(line).strip()
        if b:
            tail.append(b[:280])
            if len(tail) >= 3:
                break
    tail.reverse()
    result: dict[str, Any] = {
        "ok": True,
        "path": str(src),
        "bytes": size,
        "lines": len(lines),
        "encoding": encoding,
        "truncated": truncated,
        "includeWarnings": bool(include_warnings),
        "matched": error_count + warning_count,
        "errorCount": error_count,
        "warningCount": warning_count,
        "unique": len(ordered),
        "shown": len(kept),
        "omittedGroups": omitted_groups,
        "omittedLines": omitted_lines,
        "groups": kept,
        "tail": tail,
    }
    head = f"UE 日志摘要：{src.name} · {_fmt_bytes(size)} · {len(lines):,} 行"
    if truncated:
        head += " · 文件过大，仅扫描头尾 64MB（行号基于读取窗口）"
    out = [head]
    if not result["matched"]:
        out.append("未发现 error / fatal 行。" + ("（已包含 warning 搜索）" if include_warnings else ""))
    else:
        extra = f"（其中 warning {warning_count}）" if include_warnings and warning_count else ""
        out.append(
            f"匹配 {result['matched']} 行（error/fatal {error_count}{extra}）→ 合并为 {len(ordered)} 类，显示 {len(kept)} 类："
        )
        for i, g in enumerate(kept, 1):
            out.append(f"{i}) ×{g['count']} [{g['severity']}] {g['example']}")
            loc = f"   行 {g['firstLine']}" if g["firstLine"] == g["lastLine"] else f"   行 {g['firstLine']}–{g['lastLine']}"
            if g.get("firstAt") or g.get("lastAt"):
                loc += " · " + (g.get("firstAt") or "—") + " → " + (g.get("lastAt") or "—")
            out.append(loc)
            for c in g.get("context", []):
                out.append("   " + c)
        if omitted_groups:
            out.append(f"未显示：{omitted_groups} 类 / {omitted_lines} 条。")
    if tail:
        out.append("末尾：" + " | ".join(tail))
    out.append("原文没有读入上下文；需要原文时只读指定行号附近的小段。")
    summary = "\n".join(out)
    if len(summary) > max_chars:
        summary = summary[: max_chars - 14].rstrip() + "\n…（摘要已截断）"
    return result, summary


def handle_tool(name: str, arguments: dict[str, Any] | None) -> dict[str, Any]:
    args = arguments if isinstance(arguments, dict) else {}
    try:
        if name in ("ue_context_status", "ue_show_dashboard"):
            s = build_status(args.get("project_path"), args.get("session_id"))
            return _ok_result(s, status_text(s))
        if name == "ue_open_dashboard_window":
            project = canonical_project(args.get("project_path")) if args.get("project_path") else (canonical_project(None) or None)
            res = open_standalone_window(project)
            return _ok_result(res, f"已请求打开 UE 续航 独立窗口：{res['url']}" + (f"（项目 {project}）" if project else ""))
        if name == "ue_add_project":
            path = str(args.get("path") or "").strip()
            if not path:
                return _tool_error("请提供项目目录路径：传入包含 .uproject 的 UE 项目根目录。")
            try:
                res = add_manual_project(path)
            except Exception as exc:
                return _tool_error(str(exc))
            more = "" if res.get("added") else "\n（这个项目已在项目菜单里）"
            return _ok_result(res, f"已添加项目：{res['name']}\n路径：{res['path']}{more}")
        if name == "ue_pick_project_folder":
            try:
                picked = pick_project_folder(str(args.get("initial") or ""))
            except Exception as exc:
                return _tool_error(f"打开文件夹选择框失败：{exc}")
            return _ok_result({"path": picked}, ("已选择文件夹：" + picked) if picked else "已取消文件夹选择。")
        if name == "ue_remove_project":
            path = str(args.get("path") or "").strip()
            if not path:
                return _tool_error("请提供要移除的项目路径。")
            try:
                res = remove_manual_project(path)
            except Exception as exc:
                return _tool_error(str(exc))
            if res.get("removed"):
                return _ok_result(res, f"已从项目菜单移除：{res.get('name') or path}\n（只移除菜单登记，磁盘文件未动。）")
            return _ok_result(res, "这个项目不在手动添加的列表里；最近会话自动发现的项目不能从菜单移除。")
        if name == "ue_compress_image":
            max_side = int(args.get("max_side") or 1024)
            quality = int(args.get("quality") or 80)
            if args.get("image_base64"):
                res = compress_image_base64(str(args["image_base64"]), args.get("filename"), max_side, quality, args.get("output"))
            elif args.get("path"):
                res = compress_image_path(str(args["path"]), max_side, quality, args.get("output"))
            else:
                return _tool_error("请提供 path 或 image_base64。")
            text = res["message"]
            if res.get("noSaving"):
                text += "\n（压缩副本没有变小；仍可让 Codex 查看该文件 / 也可保留原图。）"
            text += f"\n压缩后路径（给 view_image 用）：{res['output']['path']}"
            text += f"\n原图路径（用户要看细节时用 ue_open_image 打开，不要再用 view_image 重读）：{res['input']['path']}"
            return _ok_result(res, text)
        if name == "ue_open_image":
            res = open_local_image(str(args.get("path") or ""))
            return _ok_result(res, f"已用系统看图打开：{res['path']}（原图未读入 Codex 上下文）")
        if name == "ue_mcp_health":
            project = canonical_project(args.get("project_path"))
            if args.get("url"):
                p = probe_mcp(str(args["url"]), _enginewire_token(project))
                p.update({"id": "custom", "label": "自定义 endpoint", "kind": "custom"})
                res = {"checkedAt": _now(), "online": bool(p.get("online")), "primary": p, "servers": [p]}
            else:
                res = get_mcp_health(project, force=True)
            lines = ["UE MCP 健康检查："]
            for item in res["servers"]:
                if item.get("online"):
                    lines.append(f"- {item['label']} 在线 · {item.get('toolCount')} 工具 · {item.get('latencyMs')} ms · {item['url']}")
                else:
                    lines.append(f"- {item['label']} 未连接：{item.get('error') or 'unknown'}（{item['url']}）")
            return _ok_result(res, "\n".join(lines))
        if name == "ue_enginewire_budget":
            project = canonical_project(args.get("project_path"))
            action = str(args.get("action") or "status").lower()
            if action not in ("status", "apply", "revert"):
                return _tool_error("action 必须是 status / apply / revert。")
            try:
                if action == "apply":
                    res = apply_enginewire_budget(project)
                elif action == "revert":
                    res = revert_enginewire_budget(project)
                else:
                    res = enginewire_budget_status(project)
            except ValueError as exc:
                return _tool_error(str(exc))
            if not res.get("supported"):
                return _tool_error("当前项目没有找到 EngineWire 设置段 [/Script/EngineWire.EngineWireSettings]，未改动。")
            state = res.get("state")
            if state == "applied":
                if action == "revert":
                    msg = f"已撤销 EngineWire 上下文预算说明（改动 {ENGINEWIRE_BUDGET_MARKER} 那行）。重启 UE 编辑器后生效。"
                elif res.get("changed"):
                    msg = f"已写入 EngineWire 上下文预算说明（{len(ENGINEWIRE_BUDGET_TEXT)} 字符）。重启 UE 编辑器后生效。"
                else:
                    msg = "EngineWire 上下文预算说明已经是启用状态（重启 UE 编辑器后生效）。"
            elif state == "missing":
                if action == "revert":
                    msg = "没有需要撤销的 EngineWire 上下文预算说明（当前未启用）。"
                elif action == "apply":
                    msg = "写入后仍未找到预算说明，请检查项目配置。"
                else:
                    msg = "EngineWire 上下文预算未启用。可用 action=apply 写入，重启 UE 生效。"
            elif state == "custom":
                msg = "项目已有自定义 NativeMCPInstructions；不会覆盖或撤销它。"
            else:
                msg = str(res.get("error") or "无法检查 EngineWire 配置。")
            return _ok_result(res, msg)
        if name == "ue_set_auto_compact_threshold":
            tokens = args.get("tokens")
            if tokens is None:
                return _tool_error("tokens 必填；0 表示删除项目阈值。")
            try:
                n = int(tokens)
            except Exception:
                return _tool_error("tokens 必须是整数")
            if n < 0 or n > 1_000_000:
                return _tool_error("阈值必须在 0 ~ 1,000,000 之间。")
            project = canonical_project(args.get("project_path"))
            # Validate against the live context window where possible.
            st = build_status(project)
            window = st.get("usage", {}).get("window") if isinstance(st.get("usage"), dict) else None
            if n and window and n >= window:
                return _tool_error(f"阈值 {n} 不能大于/等于当前窗口 {window}。")
            if n and window and n > int(window * 0.95):
                return _tool_error(f"阈值太高：必须小于窗口的 95%（≤ {int(window * 0.95)}）。")
            if 0 < n < 50000:
                return _tool_error("阈值太低（<50,000）会过于频繁压缩；若确实需要，请直接编辑项目配置。")
            after = _write_project_threshold(project, None if n == 0 else n)
            msg = f"已把项目 {project} 的 model_auto_compact_token_limit 设为 {n}（新对话生效）。"
            if n == 0:
                msg = f"已删除项目 {project} 的 model_auto_compact_token_limit（恢复默认）。"
            if after.get("envValue") is not None:
                msg += f"\n注意：当前 UE wrapper 的 CODEX_CONFIG 仍把阈值固定为 {after['envValue']}，它会优先覆盖项目配置；要让它生效，请先移除 wrapper 的阈值或改用 Codex 桌面版。"
            if after.get("source") != "project":
                msg += f"\n当前实际生效来源仍是：{after.get('label')}（{after.get('value')}）。"
            msg += "\n新对话生效；当前对话的阈值不会立刻改变。"
            return _ok_result(after, msg)
        if name == "ue_handoff_prompt":
            focus = str(args.get("focus") or "").strip()
            prompt = HANDOFF_TEMPLATE + (f"\n特别强调：{focus}\n" if focus else "")
            st = build_status(args.get("project_path"))
            return _ok_result({"prompt": prompt, "status": st}, prompt + "\n\n" + status_text(st))
        if name == "ue_digest_log":
            file_path = str(args.get("path") or "").strip()
            if not file_path:
                return _tool_error("path 必填：传入 UBT / Editor / 崩溃日志的本机文件路径。")
            try:
                max_errors = max(1, min(20, int(args.get("max_errors") or 6)))
                max_chars = max(1500, min(12000, int(args.get("max_chars") or 6000)))
            except Exception:
                return _tool_error("max_errors / max_chars 必须是整数。")
            try:
                res, text = digest_log(file_path, max_errors=max_errors,
                                       include_warnings=bool(args.get("include_warnings")),
                                       max_chars=max_chars)
            except FileNotFoundError as exc:
                return _tool_error(str(exc))
            except ValueError as exc:
                return _tool_error(str(exc))
            return _ok_result(res, text)
        return _tool_error(f"未知工具：{name}")
    except Exception as exc:
        _log_err(traceback.format_exc())
        return _tool_error(f"工具 {name} 执行失败：{exc}")


def make_response(req_id: Any, result: dict[str, Any]) -> dict[str, Any]:
    return {"jsonrpc": "2.0", "id": req_id, "result": result}


def make_error(req_id: Any, code: int, message: str) -> dict[str, Any]:
    return {"jsonrpc": "2.0", "id": req_id, "error": {"code": code, "message": message}}


def handle_message(message: dict[str, Any]) -> dict[str, Any] | None:
    method = message.get("method")
    req_id = message.get("id")
    params = message.get("params") if isinstance(message.get("params"), dict) else {}

    if method is None:
        return None
    if req_id is None:
        # Notifications need no response.
        return None
    try:
        if method == "initialize":
            client_proto = params.get("protocolVersion") or "2025-06-18"
            # Echo the client's supported protocol if it's a known MCP version;
            # otherwise announce our own.
            supported = {"2024-11-05", "2025-03-26", "2025-06-18", "2025-11-25", "2026-01-26"}
            proto = client_proto if client_proto in supported else "2025-06-18"
            return make_response(
                req_id,
                {
                    "protocolVersion": proto,
                    "capabilities": {"tools": {"listChanged": False}, "resources": {"subscribe": False, "listChanged": False}},
                    "serverInfo": {"name": SERVER_NAME, "version": SERVER_VERSION},
                    "instructions": "UE 续航: call ue_context_status to inspect the local Codex context window and show the dashboard. Before view_image on a local image, call ue_compress_image and use its output path. Before reading a large UBT/Editor/crash log, call ue_digest_log with its path and use the bounded digest instead of reading the raw log. When using EngineWire's unreal gateway: search with limit 4-6 and maxBytes 4096; prefer summary/filter for list queries and skip describe when signature plus executeCall is present.",
                },
            )
        if method == "tools/list":
            return make_response(req_id, {"tools": tool_definitions()})
        if method == "tools/call":
            name = params.get("name")
            if not isinstance(name, str):
                return make_error(req_id, _INVALID_PARAMS, "tools/call 需要 name")
            return make_response(req_id, handle_tool(name, params.get("arguments")))
        if method == "resources/list":
            return make_response(
                req_id,
                {
                    "resources": [
                        {
                            "uri": UI_URI,
                            "name": "UE 续航 Dashboard",
                            "description": "UE 续航监控仪表盘（MCP App）",
                            "mimeType": "text/html;profile=mcp-app",
                        }
                    ]
                },
            )
        if method == "resources/templates/list":
            # Codex probes this after connecting even when the server exposes
            # no templates; an empty list avoids a scary -32601 warning.
            return make_response(req_id, {"resourceTemplates": []})
        if method == "resources/read":
            uri = params.get("uri")
            if uri != UI_URI:
                return make_error(req_id, _INVALID_PARAMS, f"未知资源：{uri}")
            try:
                text = read_dashboard_html()
            except Exception as exc:
                return make_error(req_id, -32603, f"无法读取仪表盘 UI：{exc}")
            return make_response(
                req_id,
                {"contents": [{"uri": UI_URI, "mimeType": "text/html;profile=mcp-app", "text": text,
                               "_meta": {"openai/ui": {"availableDisplayModes": ["inline", "fullscreen"], "preferredDisplayMode": "fullscreen"},
                                         "ui": {"availableDisplayModes": ["inline", "fullscreen"], "preferredDisplayMode": "fullscreen"}}}]},
            )
        if method == "ping":
            return make_response(req_id, {})
        if method == "prompts/list":
            return make_response(req_id, {"prompts": []})
        return make_error(req_id, _TOOL_NOT_FOUND, f"未知方法：{method}")
    except Exception as exc:
        _log_err(traceback.format_exc())
        return make_error(req_id, -32603, f"server error: {exc}")


def serve() -> int:
    # Force a predictable UTF-8 JSON-RPC transport on Windows where stdin/stdout
    # would otherwise use the console code page.
    try:
        sys.stdin.reconfigure(encoding="utf-8", errors="replace")
    except Exception:
        pass
    try:
        sys.stdout.reconfigure(encoding="utf-8", newline="\n")
    except Exception:
        pass
    for raw in sys.stdin.buffer:
        line = raw.decode("utf-8", errors="replace").strip()
        if not line:
            continue
        try:
            msg = json.loads(line)
        except Exception:
            continue
        if not isinstance(msg, dict):
            continue
        resp = handle_message(msg)
        if resp is not None:
            try:
                sys.stdout.buffer.write(json.dumps(resp, ensure_ascii=False).encode("utf-8") + b"\n")
                sys.stdout.buffer.flush()
            except BrokenPipeError:
                break
    return 0


if __name__ == "__main__":
    raise SystemExit(serve())
