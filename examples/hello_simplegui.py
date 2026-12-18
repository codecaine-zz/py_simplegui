"""Your first SimpleGUI app in Python. Run with: python3 examples/hello_simplegui.py"""

import sys
from pathlib import Path

_REPO_ROOT = str(Path(__file__).resolve().parent.parent)
if _REPO_ROOT not in sys.path:
    sys.path.insert(0, _REPO_ROOT)

from py_simplegui import SimpleWindow, new_simple_window


def create_hello() -> SimpleWindow:
    win = new_simple_window("My First App", 760, 420, {"theme": "apple_dark"})
    win.add_label("⚡ Welcome to py_simplegui!").font(24, "#38bdf8", "700")
    win.add_input("txtName", "", "Type your name…").width(320)

    def _say_hello(w: SimpleWindow) -> None:
        name = str(w.get_value("txtName") or "").strip() or "friend"
        w.set_text("lblGreeting", f"Hello, {name}!")
        w.toast(f"Nice to meet you, {name}")

    win.add_button("🚀 Say hello", _say_hello).bg("#0284c7").color("#ffffff").bold().width(160).height(40)
    win.add_label("lblGreeting", "Your greeting will appear here.").font(18, "#e2e8f0", "600")
    return win


if __name__ == "__main__":
    create_hello().run()
