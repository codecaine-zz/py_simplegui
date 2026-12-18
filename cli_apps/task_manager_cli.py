#!/usr/bin/env python3
"""Terminal Task Checklist & Productivity Manager."""

from __future__ import annotations

import sys
from pathlib import Path

_ROOT = str(Path(__file__).resolve().parent.parent)
if _ROOT not in sys.path:
    sys.path.insert(0, _ROOT)

from py_simplegui.simplecli import SimpleCLI, TaskStatus


def main(argv: list[str] | None = None) -> int:
    app = SimpleCLI.newApp("taskmanager-cli", "1.0.0").setDescription(
        "Terminal Task Checklist & Productivity Manager"
    )
    app.addFlagString("add", "a", "", "Add new task item")
    app.addFlagBool("list", "l", True, "List all tasks")

    if not app.parseCli(argv):
        return 0

    app.banner("Task Manager CLI", "v1.0.0 - Productivity Checklist")

    app.taskItem("Set up Python SimpleGUI workspace", TaskStatus.DONE, 120)
    app.taskItem("Implement ANSI TrueColor styling", TaskStatus.DONE, 85)
    app.taskItem("Build zero-dependency prompt suite", TaskStatus.DONE, 140)
    app.taskItem("Port production CLI tools", TaskStatus.DONE, 210)
    app.taskItem("Run full automated test suite", TaskStatus.RUNNING, 0)

    new_task = app.getFlagString("add").strip()
    if new_task:
        app.taskItem(new_task, TaskStatus.PENDING, 0)
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
