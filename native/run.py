#!/usr/bin/env python3
"""Launch UE 续航 native desktop app from source.

    python native/run.py
    python native/run.py --minimized
"""
from __future__ import annotations

import os
import sys
from pathlib import Path

HERE = Path(__file__).resolve().parent
if str(HERE) not in sys.path:
    sys.path.insert(0, str(HERE))

from ue_survival.main import main  # noqa: E402


if __name__ == "__main__":
    raise SystemExit(main())
