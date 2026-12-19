"""Demo 02: All Controls Showcase — every py_simplegui control type across 6 tabs."""

import sys
from pathlib import Path

_REPO_ROOT = str(Path(__file__).resolve().parent.parent)
if _REPO_ROOT not in sys.path:
    sys.path.insert(0, _REPO_ROOT)

from examples.all_components_copy_paste import create_all_components_window
from py_simplegui import SimpleWindow


def create_all_controls_showcase() -> SimpleWindow:
    win = create_all_components_window()
    win.set_title("py_simplegui — All Controls Showcase")
    return win


if __name__ == "__main__":
    create_all_controls_showcase().run()
