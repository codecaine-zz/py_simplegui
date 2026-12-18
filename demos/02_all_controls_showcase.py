"""Demo 02: All Controls Showcase (Tabs, Tables, Charts, Pickers, Badges, Steppers, Kanban)."""

import sys
from pathlib import Path

_REPO_ROOT = str(Path(__file__).resolve().parent.parent)
if _REPO_ROOT not in sys.path:
    sys.path.insert(0, _REPO_ROOT)

from py_simplegui import SimpleWindow, create_window


def create_all_controls_showcase() -> SimpleWindow:
    win = create_window("py_simplegui — All Controls Showcase", 1040, 740, theme="apple_dark")

    with win.row():
        win.add_heading("🎛️ py_simplegui Controls Showcase", "409 Themes • Native Webview • Modern HTML5 Components")
        win.add_theme_selector("dd_theme", "Theme:")

    with win.tabs():
        with win.tab("Inputs & Pickers"):
            with win.grid(cols=2, gap=16):
                with win.card("Form Inputs"):
                    win.add_form_field("Project Name:", "txt_proj", "py_simplegui_demo")
                    win.add_form_dropdown("Target OS:", "dd_os", ["macOS", "Windows", "Linux"], "macOS")
                    win.add_form_slider("Concurrency:", "sld_conc", 8, 1, 32)
                    win.add_form_switch("Telemetry:", "swt_tel", "Stream Live Metrics", True)
                    win.add_form_date_picker("Release Date:", "dt_rel", "2026-12-17")
                with win.card("Selection & Pickers"):
                    win.add_radio_group("rad_env", ["Development", "Staging", "Production"], "Development")
                    win.add_color_palette("pal_accent", ["#0a84ff", "#10b981", "#f59e0b", "#ef4444", "#a855f7"], "#0a84ff")
                    win.add_stepper(0, 100, 15).id("stp_count")
                    win.add_pin_code("pin_code", 4)

        with win.tab("Data & Telemetry"):
            with win.grid(cols=2, gap=16):
                with win.card("Service Table"):
                    win.add_table(
                        "tbl_services",
                        ["ID", "Service", "Latency", "Status"],
                        [
                            ["api-1", "Gateway", "12 ms", "Healthy"],
                            ["db-1", "SQLite Store", "3 ms", "Healthy"],
                            ["wk-1", "Async Worker", "19 ms", "Active"],
                        ],
                        lambda w, pid: w.set_status(f"Selected row: {pid}"),
                    )
                with win.card("Charts & Gauges"):
                    win.add_chart("crt_traffic", "area", 160, series=[{"name": "Requests", "data": [15, 28, 34, 52, 48, 76, 89]}])
                    with win.row():
                        win.add_donut_chart("dnt_cpu", "CPU", 72, "8 Cores")
                        win.add_gauge("gge_mem", "Memory", 58)

        with win.tab("Kanban & Code"):
            win.add_kanban_board(
                [
                    {"title": "Backlog", "cards": ["Add SQLite Studio", "Theme Exporter"]},
                    {"title": "In Progress", "cards": ["Visual RAD Designer", "pywebview IPC"]},
                    {"title": "Done", "cards": ["409 Themes", "Modern Dialogs"]},
                ]
            )
            win.add_code_view('from py_simplegui import create_window\nwin = create_window("App")\nwin.run()', "python")

    win.add_status_bar("Showcase Ready | Select tabs or switch themes above")
    return win


if __name__ == "__main__":
    create_all_controls_showcase().run()
