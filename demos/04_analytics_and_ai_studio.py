"""Demo 04: Analytics & AI Assistant Studio."""

import sys
from pathlib import Path

_REPO_ROOT = str(Path(__file__).resolve().parent.parent)
if _REPO_ROOT not in sys.path:
    sys.path.insert(0, _REPO_ROOT)

from py_simplegui import SimpleWindow, create_window


def create_analytics_ai_studio() -> SimpleWindow:
    win = create_window("🤖 Analytics & AI DevOps Studio", 1040, 720, theme="tokyo_night")
    win.add_heading("🤖 AI & Telemetry Command Center", "Streaming chat, query builder, cron status, and live metrics")

    with win.grid(cols=2, gap=16):
        with win.card("AI Assistant Thread"):
            win.add_chat_thread(
                "chat_ai",
                messages=[
                    {"role": "assistant", "content": "Hello! Ask me to summarize telemetry or inspect a SQL query."},
                ],
            )
            win.add_prompt_composer(
                "prm_ai",
                "Ask a question...",
                on_send=lambda w, msg: (
                    w.append_chat_message("chat_ai", "user", str(msg)),
                    w.append_chat_message("chat_ai", "assistant", f"Analyzed request: {msg}"),
                ),
            )

        with win.card("Live Cluster Metrics"):
            win.add_stat_grid(
                [
                    {"label": "Active Nodes", "value": "12"},
                    {"label": "Avg Latency", "value": "14 ms"},
                    {"label": "Error Rate", "value": "0.02%"},
                ]
            )
            win.add_chart("crt_rps", "bar", 160, series=[{"name": "RPS", "data": [42, 68, 54, 88, 95, 76]}], labels=["Mon", "Tue", "Wed", "Thu", "Fri", "Sat"])
            win.add_activity_feed(
                "feed_events",
                120,
                items=[
                    {"time": "10:15:02", "message": "Model inference worker warmed up"},
                    {"time": "10:14:40", "message": "Snapshot saved to /tmp/demo"},
                ],
            )

    win.add_status_bar("AI Studio Connected | Theme: Tokyo Night")
    return win


if __name__ == "__main__":
    create_analytics_ai_studio().run()
