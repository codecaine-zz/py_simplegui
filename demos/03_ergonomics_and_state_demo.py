"""Demo 03: Ergonomics, Batch Operations, Reactive State Store, Two-Way Binding & Persistence."""

import sys
from pathlib import Path

_REPO_ROOT = str(Path(__file__).resolve().parent.parent)
if _REPO_ROOT not in sys.path:
    sys.path.insert(0, _REPO_ROOT)

from py_simplegui import SimpleWindow, create_window, temp_dir


def create_ergonomics_demo() -> SimpleWindow:
    win = create_window("⚡ py_simplegui Ergonomics & State Demo", 960, 720, theme="apple_dark")
    win.add_heading("🚀 Ergonomics, Reactive State & Persistence", "Batch ops, list managers, state binding, and atomic JSON persistence")
    win.add_divider()

    with win.grid(cols=2, gap=16):
        with win.card("1. Reactive State & Batch Ops"):
            win.add_form_field("Username:", "txt_user", "Ada Lovelace").bind_state("username")
            win.add_label("Mirrored State:").bold()
            win.add_label("Ada Lovelace").id("lbl_mirror").font(14, "#38bdf8", "700")
            win.on_state_change("username", lambda w, val: w.set_text("lbl_mirror", f"State -> {val}"))

            with win.row():
                win.add_stepper(0, 100, 10).id("num_score")
                win.add_button("+5", lambda w: w.set_status(f"Score: {w.increment('num_score', 5)}"))
                win.add_button("-5", lambda w: w.set_status(f"Score: {w.increment('num_score', -5)}"))

            with win.row():
                win.add_button("Disable Input", lambda w: w.disable_controls(["txt_user"]), opts={"variant": "danger", "appearance": "soft"})
                win.add_button("Enable Input", lambda w: w.enable_controls(["txt_user"]), opts={"variant": "success", "appearance": "soft"})

        with win.card("2. Dynamic ListBox & Dialogs"):
            with win.row():
                win.add_text_input("New item...").id("txt_new_item")
                win.add_button(
                    "+ Add",
                    lambda w: (
                        w.add_list_item("lst_items", w.get_text("txt_new_item").strip() or "New Item"),
                        w.set_value("txt_new_item", ""),
                    ),
                )
                win.add_button("Remove", lambda w: w.remove_selected_list_item("lst_items"), opts={"variant": "danger", "appearance": "soft"})
            win.add_list_box("lst_items", ["Python 3.13", "pywebview", "py_simplegui", "SQLite"], "py_simplegui", opts={"size": 4})

            with win.row():
                win.add_button("Info Dialog", lambda w: w.info("Info", "Native <dialog> popup!"))
                win.add_button("Toast", lambda w: w.toast("Saved successfully!", icon="success"))
                win.add_button(
                    "Save JSON",
                    lambda w: (
                        w.save_values_to_file(Path(temp_dir()) / "py_simplegui_demo.json"),
                        w.toast("Saved JSON state", icon="info"),
                    ),
                )

    win.add_status_bar("System Ready")
    return win


if __name__ == "__main__":
    create_ergonomics_demo().run()
