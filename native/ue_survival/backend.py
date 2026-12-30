"""Thread-safe bridge to the existing Python core.

Codex session parsing, image compression, threshold writing and EngineWire
budgeting already live in ``server/ue_context_monitor.py``. The native UI
reuses that code instead of maintaining a second implementation.
"""
from __future__ import annotations

import traceback
from typing import Any, Callable

from PySide6.QtCore import QObject, QRunnable, QThreadPool, Signal, Slot

from .paths import LOG_PATH

import ue_context_monitor as core  # noqa: E402


def _log(message: str) -> None:
    try:
        LOG_PATH.parent.mkdir(parents=True, exist_ok=True)
        with LOG_PATH.open("a", encoding="utf-8") as fh:
            fh.write(message.rstrip() + "\n")
    except OSError:
        pass


class _Task(QRunnable):
    def __init__(self, runner: "BackendRunner", task_id: int, fn: Callable[[], Any]):
        super().__init__()
        self._runner = runner
        self._task_id = task_id
        self._fn = fn

    def run(self) -> None:  # executed by QThreadPool
        try:
            value = self._fn()
        except Exception as exc:  # keep the GUI alive and show a useful message
            _log(f"task {self._task_id} failed: {exc}\n{traceback.format_exc()}")
            self._runner._taskFailed.emit(self._task_id, str(exc))
        else:
            self._runner._taskDone.emit(self._task_id, value)


class BackendRunner(QObject):
    """One serialized worker so cached core trackers are never raced."""

    _taskDone = Signal(int, object)
    _taskFailed = Signal(int, str)

    def __init__(self, parent: QObject | None = None) -> None:
        super().__init__(parent)
        self._pool = QThreadPool(self)
        self._pool.setMaxThreadCount(1)
        self._pool.setExpiryTimeout(100)
        self._next_id = 0
        self._callbacks: dict[int, tuple[Callable[[Any], None] | None, Callable[[str], None] | None]] = {}
        self._taskDone.connect(self._on_done)
        self._taskFailed.connect(self._on_failed)

    def submit(
        self,
        fn: Callable[[], Any],
        on_ok: Callable[[Any], None] | None = None,
        on_error: Callable[[str], None] | None = None,
    ) -> int:
        self._next_id += 1
        task_id = self._next_id
        self._callbacks[task_id] = (on_ok, on_error)
        self._pool.start(_Task(self, task_id, fn))
        return task_id

    @Slot(int, object)
    def _on_done(self, task_id: int, value: Any) -> None:
        callbacks = self._callbacks.pop(task_id, None)
        if callbacks and callbacks[0]:
            try:
                callbacks[0](value)
            except Exception:
                _log("callback failed\n" + traceback.format_exc())

    @Slot(int, str)
    def _on_failed(self, task_id: int, message: str) -> None:
        callbacks = self._callbacks.pop(task_id, None)
        if callbacks and callbacks[1]:
            try:
                callbacks[1](message)
            except Exception:
                _log("error callback failed\n" + traceback.format_exc())

    def shutdown(self, timeout_ms: int = 1200) -> None:
        self._pool.clear()
        self._pool.waitForDone(timeout_ms)


# ---------------------------------------------------------------------------
# Thin, UI-friendly core accessors


def version() -> str:
    return str(getattr(core, "SERVER_VERSION", ""))


def canonical_project(project: str | None = None) -> str | None:
    return core.canonical_project(project)


def load_dashboard(project: str | None, session_id: str | None) -> tuple[dict[str, Any], list[dict[str, Any]]]:
    """Read a full status snapshot and its project menu.

    ``build_status`` already returns the merged recent + manual project list;
    re-scanning the Codex SQLite database here on every poll was redundant.
    """
    status = core.build_status(project, session_id)
    projects = status.get("recentProjects") or []
    return status, projects


def call_tool(name: str, arguments: dict[str, Any]) -> dict[str, Any]:
    return core.handle_tool(name, arguments)


def tool_text(result: dict[str, Any]) -> str:
    content = result.get("content") if isinstance(result, dict) else None
    if isinstance(content, list):
        for item in content:
            if isinstance(item, dict) and item.get("text"):
                return str(item["text"])
    return ""


def add_project(path: str) -> dict[str, Any]:
    return core.add_manual_project(path)


def remove_project(path: str) -> dict[str, Any]:
    return core.remove_manual_project(path)


def is_manual_project(path: str, projects: list[dict[str, Any]]) -> bool:
    low = (path or "").lower()
    return any(str(p.get("path") or "").lower() == low and bool(p.get("manual")) for p in projects)


def open_local_image(path: str) -> dict[str, Any]:
    return core.open_local_image(path)
