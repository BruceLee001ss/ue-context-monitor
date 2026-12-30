#!/usr/bin/env python3
"""Build a distributable zip for UE 续航.

Usage (from any directory):
    python build_release.py
Output:
    ../ue-context-monitor-<version>.zip   (beside this folder)
"""

from __future__ import annotations

import ast
import json
import zipfile
from pathlib import Path

ROOT = Path(__file__).resolve().parent
EXCLUDE_DIRS = {".git", "__pycache__", "dist", ".pytest_cache"}
EXCLUDE_SUFFIX = {".lnk", ".pyc", ".pyo", ".tmp"}


def main() -> int:
    manifest = json.loads((ROOT / ".codex-plugin" / "plugin.json").read_text(encoding="utf-8"))
    version = manifest.get("version", "0.0.0")
    for py in ("server/ue_context_monitor.py", "server/dashboard_server.py", "hooks/image_guard.py", "build_release.py"):
        ast.parse((ROOT / py).read_text(encoding="utf-8"))
    for j in (".mcp.json", ".codex-plugin/plugin.json", ".agents/plugins/marketplace.json", "hooks/hooks.json"):
        json.loads((ROOT / j).read_text(encoding="utf-8"))

    out = ROOT.parent / f"ue-context-monitor-{version}.zip"
    with zipfile.ZipFile(out, "w", zipfile.ZIP_DEFLATED, compresslevel=9) as z:
        for p in sorted(ROOT.rglob("*")):
            if not p.is_file():
                continue
            rel = p.relative_to(ROOT)
            if any(part in EXCLUDE_DIRS for part in rel.parts):
                continue
            if p.suffix.lower() in EXCLUDE_SUFFIX:
                continue
            z.write(p, arcname="ue-context-monitor/" + rel.as_posix())
    print(f"wrote {out} ({out.stat().st_size:,} bytes)")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
