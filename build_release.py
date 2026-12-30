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
EXCLUDE_DIRS = {".git", "__pycache__", "build", "dist", ".pytest_cache"}
EXCLUDE_REL_DIRS = (Path("docs/superpowers"),)
EXCLUDE_SUFFIX = {".lnk", ".pyc", ".pyo", ".tmp"}


def main() -> int:
    manifest = json.loads((ROOT / "plugins" / "ue-context-monitor" / ".codex-plugin" / "plugin.json").read_text(encoding="utf-8"))
    version = manifest.get("version", "0.0.0")
    for py in (
        "server/ue_context_monitor.py",
        "server/dashboard_server.py",
        "server/image_core.py",
        "plugins/ue-context-monitor/server/ue_context_monitor.py",
        "plugins/image-compressor/server/image_server.py",
        "plugins/image-compressor/server/image_core.py",
        "plugins/image-compressor/hooks/image_guard.py",
        "installer/codex_state.py",
        "build_installer.py",
        "build_msi.py",
        "build_release.py",
    ):
        ast.parse((ROOT / py).read_text(encoding="utf-8"))
    for j in (
        "plugins/ue-context-monitor/.mcp.json",
        "plugins/ue-context-monitor/.codex-plugin/plugin.json",
        ".agents/plugins/marketplace.json",
        "plugins/image-compressor/.mcp.json",
        "plugins/image-compressor/.codex-plugin/plugin.json",
        "plugins/image-compressor/hooks/hooks.json",
    ):
        json.loads((ROOT / j).read_text(encoding="utf-8"))
    root_server = ROOT / "server"
    ue_server = ROOT / "plugins/ue-context-monitor/server"
    expected = sorted(p.name for p in root_server.iterdir() if p.is_file() and p.suffix.lower() in {".py", ".html"})
    actual = sorted(p.name for p in ue_server.iterdir() if p.is_file() and p.suffix.lower() in {".py", ".html"})
    if expected != actual:
        raise SystemExit("plugins/ue-context-monitor/server must mirror server/; sync the plugin before packaging")
    for name in expected:
        if (root_server / name).read_bytes() != (ue_server / name).read_bytes():
            raise SystemExit(f"{name} differs between server/ and plugins/ue-context-monitor/server/; sync the plugin before packaging")
    if (ROOT / "server/image_core.py").read_bytes() != (ROOT / "plugins/image-compressor/server/image_core.py").read_bytes():
        raise SystemExit("server/image_core.py and plugins/image-compressor/server/image_core.py differ; sync them before packaging")

    out = ROOT.parent / f"ue-context-monitor-{version}.zip"
    with zipfile.ZipFile(out, "w", zipfile.ZIP_DEFLATED, compresslevel=9) as z:
        for p in sorted(ROOT.rglob("*")):
            if not p.is_file():
                continue
            rel = p.relative_to(ROOT)
            if any(part in EXCLUDE_DIRS for part in rel.parts):
                continue
            if any(rel == prefix or prefix in rel.parents for prefix in EXCLUDE_REL_DIRS):
                continue
            if p.suffix.lower() in EXCLUDE_SUFFIX:
                continue
            z.write(p, arcname="ue-context-monitor/" + rel.as_posix())
    print(f"wrote {out} ({out.stat().st_size:,} bytes)")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
