#!/usr/bin/env python3
"""Codecaine File Manager Studio launcher (`applications/file_manager_studio.py`)."""
from __future__ import annotations

import pathlib
import sys

ROOT = pathlib.Path(__file__).resolve().parent.parent
if str(ROOT) not in sys.path:
    sys.path.insert(0, str(ROOT))

from py_simplegui.filemanager.fm_studio import main

if __name__ == "__main__":
    raise SystemExit(main())
