#!/usr/bin/env python3
"""Compile the Windows Setup EXE with Inno Setup 6.

Usage:
    python native/build.py
    python build_installer.py

Output:
    dist/installer/UE-Context-Monitor-<version>-Setup.exe
    ../ue-context-monitor-<version>-Setup.exe
"""
from __future__ import annotations

import json
import os
import shutil
import subprocess
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parent


def find_iscc() -> Path | None:
    candidates = []
    if os.environ.get("INNO_SETUP_ISCC"):
        candidates.append(Path(os.environ["INNO_SETUP_ISCC"]))
    for command in ("ISCC.exe", "iscc"):
        found = shutil.which(command)
        if found:
            candidates.append(Path(found))
    local = os.environ.get("LOCALAPPDATA")
    if local:
        candidates.append(Path(local) / "Programs" / "Inno Setup 6" / "ISCC.exe")
    candidates.extend(
        [
            Path(r"C:\Program Files (x86)\Inno Setup 6\ISCC.exe"),
            Path(r"C:\Program Files\Inno Setup 6\ISCC.exe"),
        ]
    )
    return next((path for path in candidates if path.is_file()), None)


def numeric_version(version: str) -> str:
    parts = [part for part in version.split(".") if part.isdigit()]
    parts.extend(["0"] * (4 - len(parts)))
    return ".".join(parts[:4])


def main() -> int:
    manifest = json.loads(
        (ROOT / "plugins" / "ue-context-monitor" / ".codex-plugin" / "plugin.json").read_text(encoding="utf-8")
    )
    version = str(manifest.get("version") or "0.0.0")
    app_dir = ROOT / "dist" / "UE-Context-Monitor"
    if not (app_dir / "UE-Context-Monitor.exe").is_file():
        print("native app build is missing; run: python native/build.py", file=sys.stderr)
        return 1
    required = [
        ROOT / "install.ps1",
        ROOT / "uninstall.ps1",
        ROOT / "install.cmd",
        ROOT / "uninstall.cmd",
        ROOT / "installer" / "codex_state.py",
        ROOT / "installer" / "ChineseSimplified.isl",
        ROOT / "plugins" / "ue-context-monitor" / ".codex-plugin" / "plugin.json",
        ROOT / "plugins" / "image-compressor" / ".codex-plugin" / "plugin.json",
        ROOT / ".agents" / "plugins" / "marketplace.json",
    ]
    missing = [str(path.relative_to(ROOT)) for path in required if not path.is_file()]
    if missing:
        print("missing installer inputs: " + ", ".join(missing), file=sys.stderr)
        return 1

    iscc = find_iscc()
    if not iscc:
        print(
            "Inno Setup 6 not found. Install it or set INNO_SETUP_ISCC to ISCC.exe.",
            file=sys.stderr,
        )
        return 1

    script = ROOT / "installer" / "UE-Context-Monitor.iss"
    command = [
        str(iscc),
        "/Q",
        f"/DAppVersion={version}",
        f"/DAppVersionNumeric={numeric_version(version)}",
        str(script),
    ]
    print(f"Compiling {script.name} with {iscc} ...")
    completed = subprocess.run(command, cwd=str(ROOT), capture_output=True, text=True)
    if completed.stdout.strip():
        print(completed.stdout.strip())
    if completed.stderr.strip():
        print(completed.stderr.strip(), file=sys.stderr)
    if completed.returncode != 0:
        print("Inno Setup compilation failed.", file=sys.stderr)
        return completed.returncode

    setup = ROOT / "dist" / "installer" / f"UE-Context-Monitor-{version}-Setup.exe"
    if not setup.is_file():
        print(f"setup output not found: {setup}", file=sys.stderr)
        return 1
    deliverable = ROOT.parent / setup.name
    shutil.copy2(setup, deliverable)
    print(f"wrote {deliverable} ({deliverable.stat().st_size:,} bytes)")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
