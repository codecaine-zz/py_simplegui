"""Demo 05: Launch the built-in Visual RAD Form Designer Studio."""

import sys
from pathlib import Path

_REPO_ROOT = str(Path(__file__).resolve().parent.parent)
if _REPO_ROOT not in sys.path:
    sys.path.insert(0, _REPO_ROOT)

from py_simplegui.designer import create_rad_designer

if __name__ == "__main__":
    create_rad_designer().run()
