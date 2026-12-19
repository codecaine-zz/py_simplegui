"""Demo 06: Enterprise & Pack Components Parity Showcase."""

import sys
from pathlib import Path

_REPO_ROOT = str(Path(__file__).resolve().parent.parent)
if _REPO_ROOT not in sys.path:
    sys.path.insert(0, _REPO_ROOT)

from py_simplegui import SimpleWindow, create_window


def create_enterprise_parity_showcase() -> SimpleWindow:
    win = create_window(
        "py_simplegui — Enterprise & Pack Parity Showcase",
        1180,
        780,
        theme="oled_obsidian_pro",
        auto_save_state=False,
    )

    with win.grid(cols=2, gap=16):
        with win.card("Enterprise & Pack Studio", "49 SimpleUI widgets & extension pack controls (/tmp/demo)"):
            with win.row():
                win.statistic("Active Users", "1,482", trend="+18%")
                win.result("success", "100% Parity", "All 49 SimpleUI widgets ready", height=120)
            win.chips(["Python 3.13", "pywebview", "409 Themes", "SSE Hosted"])
            win.multi_series_chart(
                [
                    {"name": "API rps", "data": [120, 148, 139, 172, 195]},
                    {"name": "Worker", "data": [64, 78, 82, 91, 108]},
                ],
                labels=["10:00", "10:05", "10:10", "10:15", "10:20"],
                height=160,
            )
            win.node_graph(
                [
                    {"id": "n1", "label": "Ingest", "status": "success"},
                    {"id": "n2", "label": "Transform", "status": "running"},
                    {"id": "n3", "label": "Export", "status": "idle"},
                ],
                [{"from": "n1", "to": "n2"}, {"from": "n2", "to": "n3"}],
                id="ng_demo",
                height=190,
            )

        with win.card("Mid-Tier, Data Grid & System Telemetry", "Interactive grid, telemetry bars, HTTP card & status dock"):
            win.add_resource_monitor("res_demo", cpu=34, ram=58, disk=46)
            win.add_segment_distribution_bar(
                "seg_demo",
                [
                    {"label": "Python", "value": 62, "color": "#0284c7"},
                    {"label": "JS/CSS", "value": 24, "color": "#10b981"},
                    {"label": "JSON", "value": 14, "color": "#f59e0b"},
                ],
            )
            win.spreadsheet_grid(
                ["Service", "Region", "Latency", "State"],
                [
                    ["Auth API", "us-east", "12ms", "Healthy"],
                    ["Queue", "eu-west", "28ms", "Active"],
                    ["Search", "us-west", "19ms", "Healthy"],
                ],
                height=150,
            )
            win.add_http_request_card("GET", "https://api.example.com/v1/health", 200, "12ms")
            with win.row():
                win.add_star_rating("sr_demo", 5, 5)
                win.add_hotkey_badge(["Ctrl", "Shift", "P"])
            win.add_status_dock()

    win.add_status_bar("py_simplegui Enterprise Parity Demo | SCREENSHOT_MODE=1")
    return win


if __name__ == "__main__":
    create_enterprise_parity_showcase().run()
