"""Filesystem locations shared by the native shell and the Python core."""
from __future__ import annotations

import os
import sys
from pathlib import Path

FROZEN = bool(getattr(sys, "frozen", False))
if FROZEN:
    BUNDLE_ROOT = Path(getattr(sys, "_MEIPASS", Path(sys.executable).resolve().parent))
else:
    BUNDLE_ROOT = Path(__file__).resolve().parents[2]

NATIVE_DIR = BUNDLE_ROOT if FROZEN else BUNDLE_ROOT / "native"
SERVER_DIR = BUNDLE_ROOT / "server"
ASSETS_DIR = BUNDLE_ROOT / "assets"
DATA_HOME = Path(
    os.environ.get("UE_CONTEXT_MONITOR_DATA")
    or (Path.home() / ".codex" / "ue-context-monitor")
)
LOG_PATH = DATA_HOME / "native.log"

if not FROZEN and str(SERVER_DIR) not in sys.path:
    sys.path.insert(0, str(SERVER_DIR))

APP_NAME = "UE 续航"
APP_ID = "ue-survival"
ORG_NAME = "UE Context Monitor"


def asset(*parts: str) -> Path:
    return ASSETS_DIR.joinpath(*parts)
