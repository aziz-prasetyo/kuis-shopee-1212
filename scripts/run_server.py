#!/usr/bin/env python3
"""Thin wrapper delegating directly to quiz_assistant.cli:main."""

from __future__ import annotations

import sys
from pathlib import Path

SRC_DIR = Path(__file__).resolve().parents[1] / "src"
if str(SRC_DIR) not in sys.path:
    sys.path.insert(0, str(SRC_DIR))

from quiz_assistant.cli import main

if __name__ == "__main__":
    raise SystemExit(main())
