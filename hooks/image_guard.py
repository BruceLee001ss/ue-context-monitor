#!/usr/bin/env python3
"""Codex PreToolUse / PostCompact hook for image budgeting.

Before Codex's built-in view_image runs, this hook:
  1. compresses the image into a local 1024px JPEG copy and rewrites the tool
     input path to that copy (the original is never modified), and
  2. denies the call if identical image content (SHA-256) was already read in
     the same context cycle. The per-session state is reset on compact.

It is deliberately fail-open: any error is printed to stderr and the original
tool call is allowed to proceed.
"""

from __future__ import annotations

import hashlib
import json
import os
import sys
import time
from pathlib import Path

HERE = Path(__file__).resolve().parent
PLUGIN_ROOT = HERE.parent
sys.path.insert(0, str(PLUGIN_ROOT / "server"))
import ue_context_monitor as ucm  # noqa: E402


def _sha256(path: Path) -> str:
    h = hashlib.sha256()
    with path.open("rb") as f:
        for block in iter(lambda: f.read(1024 * 1024), b""):
            h.update(block)
    return h.hexdigest()


def _emit(obj: dict) -> None:
    try:
        sys.stdout.buffer.write(json.dumps(obj, ensure_ascii=False).encode("utf-8") + b"\n")
        sys.stdout.buffer.flush()
    except Exception as exc:  # pragma: no cover
        print(f"ue-context-monitor image guard: stdout error: {exc}", file=sys.stderr)


def _image_keys(tool_input: dict) -> list[str]:
    # Codex's built-in view_image currently takes `path`. Claude Code's Read
    # uses file_path; accept it too so the same hook works if imported.
    return [k for k in ("path", "file_path") if isinstance(tool_input.get(k), str) and tool_input.get(k)]


def handle_pre_read(event: dict) -> None:
    tool_input = event.get("tool_input")
    if not isinstance(tool_input, dict):
        return
    keys = _image_keys(tool_input)
    if not keys:
        return
    key = keys[0]
    source = Path(ucm.clean_path(tool_input[key]))
    if source.suffix.lower() not in ucm.SUPPORTED_IMAGE_SUFFIXES or not source.is_file():
        return

    session_id = str(event.get("session_id") or event.get("thread_id") or "unknown")
    state = ucm.load_hook_state(session_id)
    digest = _sha256(source)
    previous = (state.get("images") or {}).get(digest)
    if isinstance(previous, dict):
        state["blocked"] = int(state.get("blocked") or 0) + 1
        state["lastBlockedAt"] = time.time()
        state["lastBlockedPath"] = str(source)
        ucm.save_hook_state(session_id, state)
        _emit(
            {
                "hookSpecificOutput": {
                    "hookEventName": "PreToolUse",
                    "permissionDecision": "deny",
                    "permissionDecisionReason": (
                        "Duplicate view_image blocked: the same image content was already read in this "
                        "context cycle (sha256 " + digest[:12] + "). Use the earlier image already in "
                        "context, or start a new conversation. Do not retry view_image on this path."
                    ),
                }
            }
        )
        return

    cache_dir = ucm.DATA_HOME / "view-cache" / ucm.hook_state_path(session_id).stem
    cache_file = cache_dir / (digest[:20] + ".jpg")
    before = source.stat().st_size
    optimized = source
    compressed = False
    try:
        res = ucm.compress_image_path(str(source), max_side=1024, quality=80, output=str(cache_file))
        if not res.get("noSaving"):
            optimized = cache_file
            compressed = True
    except Exception as exc:
        # Fail open: do not let image handler errors block normal work.
        print(f"ue-context-monitor image guard: compress failed: {exc}", file=sys.stderr)

    after = optimized.stat().st_size if optimized.exists() else before
    record = {
        "source": str(source),
        "optimized": str(optimized),
        "sourceBytes": before,
        "optimizedBytes": after,
        "at": time.time(),
    }
    images = state.setdefault("images", {})
    images[digest] = record
    # The first call is rewritten to the compressed file. If the model (or a
    # follow-up view) uses that returned path next time, its content hash is
    # different from the source file; register both so it is still blocked.
    if optimized != source:
        images[_sha256(optimized)] = {**record, "sourceDigest": digest}
    if compressed:
        state["compressed"] = int(state.get("compressed") or 0) + 1
    ucm.save_hook_state(session_id, state)

    updated = dict(tool_input)
    updated[key] = str(optimized)
    reason = (
        "Image prepared locally before view_image: " + str(source) + " -> " + str(optimized)
        + f" ({before} -> {after} bytes). Original left untouched."
    )
    _emit(
        {
            "hookSpecificOutput": {
                "hookEventName": "PreToolUse",
                "permissionDecision": "allow",
                "permissionDecisionReason": reason,
                "updatedInput": updated,
            }
        }
    )


def handle_post_compact(event: dict) -> None:
    session_id = str(event.get("session_id") or event.get("thread_id") or "unknown")
    try:
        ucm.hook_state_path(session_id).unlink()
    except FileNotFoundError:
        pass
    except Exception as exc:
        print(f"ue-context-monitor image guard: state cleanup failed: {exc}", file=sys.stderr)


def main() -> int:
    action = sys.argv[1] if len(sys.argv) > 1 else "pre-read"
    try:
        try:
            sys.stdin.reconfigure(encoding="utf-8", errors="replace")
        except Exception:
            pass
        try:
            sys.stdout.reconfigure(encoding="utf-8", newline="\n")
        except Exception:
            pass
        event = json.load(sys.stdin)
        if not isinstance(event, dict):
            return 0
        debug_path = os.environ.get("UCM_HOOK_DEBUG")
        if debug_path:
            try:
                with open(debug_path, "a", encoding="utf-8") as fh:
                    fh.write(json.dumps(event, ensure_ascii=False) + "\n")
            except Exception:
                pass
        if action == "pre-read":
            handle_pre_read(event)
        elif action == "post-compact":
            handle_post_compact(event)
    except Exception as exc:
        print(f"ue-context-monitor image guard: {exc}", file=sys.stderr)
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
