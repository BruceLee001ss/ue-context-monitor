#!/usr/bin/env python3
"""Preserve user-level Codex plugin enable flags across plugin installs.

`codex plugin add` enables the plugin at user scope. The updater should not
silently undo an explicit `enabled = false` (for example, keeping the UE plugin
limited to project-level activation). This helper snapshots only explicit
boolean values before the Codex CLI runs, then restores those exact lines.

The TOML is edited as text on purpose: formatting, comments, CRLF line endings
and every unrelated section stay untouched.
"""
from __future__ import annotations

import argparse
import json
import os
import re
from pathlib import Path

MARKETPLACE = "local-tools"
_ENABLED = re.compile(r"^(\s*enabled\s*=\s*)(true|false)(\s*(?:#.*)?(?:\r?\n)?)$")


def config_path() -> Path:
    home = Path(os.environ.get("CODEX_HOME") or (Path.home() / ".codex"))
    return home / "config.toml"


def _section_bounds(lines: list[str], header: str) -> tuple[int, int] | None:
    start = next((i for i, line in enumerate(lines) if line.strip() == header), None)
    if start is None:
        return None
    end = next((i for i in range(start + 1, len(lines)) if lines[i].lstrip().startswith("[")), len(lines))
    return start, end


def _header(plugin_id: str) -> str:
    return f'[plugins."{plugin_id}@{MARKETPLACE}"]'


def _read_lines(path: Path) -> list[str]:
    if not path.exists():
        return []
    with path.open("r", encoding="utf-8", newline="") as handle:
        return handle.read().splitlines(keepends=True)


def snapshot(plugin_ids: list[str], path: Path | None = None) -> dict[str, bool]:
    path = path or config_path()
    lines = _read_lines(path)
    result: dict[str, bool] = {}
    for plugin_id in plugin_ids:
        bounds = _section_bounds(lines, _header(plugin_id))
        if bounds is None:
            continue
        start, end = bounds
        for line in lines[start + 1:end]:
            match = _ENABLED.match(line)
            if match:
                result[plugin_id] = match.group(2) == "true"
                break
    return result


def restore(states: dict[str, bool], path: Path | None = None) -> int:
    path = path or config_path()
    lines = _read_lines(path)
    if not lines or not states:
        return 0
    changed = 0
    for plugin_id, enabled in states.items():
        bounds = _section_bounds(lines, _header(plugin_id))
        if bounds is None:
            continue
        start, end = bounds
        for index in range(start + 1, end):
            match = _ENABLED.match(lines[index])
            if match:
                replacement = match.group(1) + ("true" if enabled else "false") + match.group(3)
                if replacement != lines[index]:
                    lines[index] = replacement
                    changed += 1
                break
    if changed:
        temporary = path.with_name(path.name + ".ucm-tmp")
        with temporary.open("w", encoding="utf-8", newline="") as handle:
            handle.write("".join(lines))
        os.replace(temporary, path)
    return changed


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(description=__doc__)
    commands = parser.add_subparsers(dest="command", required=True)
    take = commands.add_parser("snapshot", help="remember explicit enabled flags")
    take.add_argument("state_file")
    take.add_argument("plugin_ids", nargs="+")
    put = commands.add_parser("restore", help="restore remembered enabled flags")
    put.add_argument("state_file")
    args = parser.parse_args(argv)

    if args.command == "snapshot":
        states = snapshot(args.plugin_ids)
        Path(args.state_file).write_text(json.dumps(states), encoding="utf-8")
        return 0
    states = json.loads(Path(args.state_file).read_text(encoding="utf-8"))
    if not isinstance(states, dict):
        raise SystemExit("invalid plugin state snapshot")
    restore({str(key): bool(value) for key, value in states.items()})
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
