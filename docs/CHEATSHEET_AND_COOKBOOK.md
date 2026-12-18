# 💡 Cheat Sheet, Cookbook & Troubleshooting

Practical copy-pasteable recipes for everyday tasks, answers to common pitfalls, and a complete production-style Studio workspace template.

---

## 1. "How Do I...?" Cookbook (20 Recipes)

### 1. Read text from an input box when a button is clicked
```python
from py_simplegui import create_window

win = create_window("Input Demo", 520, 300)
win.add_text_input("Type your name...").id("txt_name")
win.add_button("Greet", lambda w: w.info("Hi!", f"Hello, {w.get_text('txt_name') or 'Friend'}!"))
```

### 2. Update a label live when clicking a button
```python
from py_simplegui import create_window

win = create_window("Label Demo", 520, 300)
win.add_label("lbl_msg", "Waiting...")
win.add_button("Run", lambda w: w.set_text("lbl_msg", "Task completed!"))
```

### 3. Style a primary action button blue and bold
```python
from py_simplegui import create_window

win = create_window("Style Demo", 520, 300)
win.add_button("Save Changes", lambda w: w.toast("Saved!")).bg("#0284c7").color("#ffffff").bold().radius(8)
```

### 4. Disable or hide a button at runtime
```python
from py_simplegui import create_window

win = create_window("Toggle Control", 520, 300)
win.add_button("Submit", lambda w: w.disable_controls(["btn_submit"])).id("btn_submit")
win.add_button("Re-enable", lambda w: w.enable_controls(["btn_submit"]))
win.add_button("Hide Submit", lambda w: w.hide_controls(["btn_submit"]))
```

### 5. Place controls side by side (`row`) or in columns (`grid`)
```python
from py_simplegui import create_window

win = create_window("Layouts", 700, 400)
with win.row():
    win.add_text_input("Query...").id("txt_q").expand_fill()
    win.add_button("Search", lambda w: None)

with win.grid(cols=2, gap=16):
    with win.card("Left"):
        win.add_label("Column 1")
    with win.card("Right"):
        win.add_label("Column 2")
```

### 6. Build a multi-tab interface
```python
from py_simplegui import create_window

win = create_window("Tabs", 700, 420)
with win.tabs():
    with win.tab("General"):
        win.add_form_field("Project:", "txt_proj", "MyApp")
    with win.tab("Output"):
        win.add_console("con_out", height=160, lines=["Ready."])
```

### 7. Trigger an action when the user presses Enter in an input
```python
from py_simplegui import create_window

win = create_window("Enter Handler", 520, 300)
win.add_text_input("Type command and press Enter").id("txt_cmd").on_enter(
    lambda w, val: w.toast(f"Ran: {val}")
)
```

### 8. Handle double-clicks on a Table or ListBox
```python
from py_simplegui import create_window

win = create_window("Double Click", 640, 420)
win.add_list_box("lst_files", ["README.md", "main.py", "config.json"]).on_double_click(
    lambda w, item: w.info("Open File", f"Opening {item}")
)
win.add_table("tbl_jobs", ["ID", "Name"], [["1", "Build"], ["2", "Test"]]).on_double_click(
    lambda w, row_id: w.toast(f"Inspecting row {row_id}")
)
```

### 9. Filter a table live as the user types in a search box
```python
from py_simplegui import create_window

ALL_ROWS = [["app.py", "Python"], ["style.css", "CSS"], ["notes.md", "Markdown"]]


def filter_table(w, query):
    q = (query or "").strip().lower()
    rows = [r for r in ALL_ROWS if q in r[0].lower() or q in r[1].lower()]
    w.set_table_rows("tbl_items", rows)


win = create_window("Live Filter", 680, 420)
win.add_search_input("Filter files...", on_change=filter_table).id("txt_search")
win.add_table("tbl_items", ["File", "Type"], ALL_ROWS)
```

### 10. Ask for confirmation (`ask`) and text input (`prompt`) safely
```python
from py_simplegui import create_window


def on_delete(w):
    w.ask(
        "Delete temporary cache?",
        title="Confirm Cleanup",
        callback=lambda win, ok: win.toast("Deleted!" if ok else "Cancelled"),
    )


def on_rename(w):
    w.prompt(
        "New item name:",
        default="untitled.txt",
        title="Rename",
        callback=lambda win, name: win.toast(f"Renamed to {name}") if name else None,
    )


win = create_window("Dialogs", 520, 300)
win.add_button("Delete Cache", on_delete)
win.add_button("Rename Item", on_rename)
```

### 11. Build a validated multi-step dialog wizard (`queue_dialogs`)
```python
from py_simplegui import create_window


def run_wizard(w):
    w.queue_dialogs(
        [
            {"title": "Step 1: Email", "input": "email", "validate": "email", "showCancelButton": True},
            {"title": "Step 2: Environment", "input": "select", "inputOptions": ["dev", "prod"], "showCancelButton": True},
        ],
        callback=lambda win, results: win.toast(f"Collected {len(results)} step(s)"),
    )


win = create_window("Wizard", 520, 300)
win.add_button("Launch Wizard", run_wizard)
```

### 12. Pick a file or folder (native desktop + browser fallback)
```python
from py_simplegui import create_window

win = create_window("File Picker", 620, 300)
win.add_file_picker_field("txt_path", "/tmp/demo/data.csv")
win.add_button(
    "Pick Folder",
    lambda w: w.open_folder({"title": "Choose Output Folder"}, callback=lambda _w, p: w.set_text("txt_path", p or "")),
)
```

### 13. Sync a control two-way with reactive `state_store`
```python
from py_simplegui import create_window

win = create_window("Two-Way Binding", 600, 340)
win.add_text_input("Project Name").id("txt_proj").bind_state("project")
win.add_label("lbl_mirror", "Project: (empty)")
win.on_state_change("project", lambda w, v: w.set_text("lbl_mirror", f"Project: {v}"))
win.add_button("Set Preset", lambda w: w.set_state("project", "AlphaRelease"))
```

### 14. Auto-generate an entire form from a schema dict (`auto_form`)
```python
from py_simplegui import AUTOFORM_PRESETS, create_window

win = create_window("AutoForm", 640, 440)
win.auto_form(
    AUTOFORM_PRESETS["user_profile"],
    on_submit=lambda w, data: w.info("Saved Profile", str(data)),
    submit_label="Save Profile",
    card_title="User Profile",
)
```

### 15. Add Ctrl+Z / Cmd+Z undo/redo & keyboard shortcuts help
```python
from py_simplegui import create_window

win = create_window("Undo Demo", 620, 380)
win.add_form_field("Title:", "txt_title", "Initial")
undo = win.enable_undo_redo()
win.on_shortcut("ctrl+s", lambda w: w.toast("Saved!", icon="success"))

with win.row():
    win.add_button("Undo", lambda w: undo.undo())
    win.add_button("Redo", lambda w: undo.redo())
    win.add_shortcut_help_modal()
```

### 16. Run slow work off the UI thread (`with_busy_state`)
```python
from py_simplegui import create_window


def start_sync(w):
    def _worker(win_ref, done):
        win_ref.sleep(1000)
        done("Sync complete!")

    w.with_busy_state(["btn_sync"], "Syncing...", _worker)


win = create_window("Busy Worker", 560, 300)
win.add_button("Start Sync", start_sync).id("btn_sync")
win.add_status_bar("Idle")
```

### 17. Stream AI / chat messages chunk by chunk
```python
from py_simplegui import create_window

win = create_window("Chat Stream", 680, 460)
win.add_chat_thread("chat_box", [{"role": "assistant", "content": "Ask me anything."}])
win.add_prompt_composer(
    "prm_input",
    placeholder="Type a prompt...",
    on_send=lambda w, text: w.append_chat_message("chat_box", "user", str(text)),
)
```

### 18. Let users switch & persist themes at runtime
```python
from py_simplegui import create_window

win = create_window("Theme Switcher", 600, 340, theme="apple_dark")
win.add_theme_selector("dd_theme", "Active Theme:")
win.add_button("Next Theme", lambda w: w.toast(f"Switched -> {w.cycle_theme()}"))
```

### 19. Add a desktop menu bar + right-click context menus
```python
from py_simplegui import create_window

win = create_window("Menus", 640, 360)
win.add_menu_bar("menu_top", [{"label": "File", "items": ["New", "---", "Quit"]}], on_click=lambda w, m: w.toast(m))
win.set_global_context_menu(["Refresh", "About"])
win.on_global_context_menu(lambda w, act: w.toast(f"Clicked {act}"))
```

### 20. Launch in Browser Mode (Zero `pywebview` Needed)
```python
from py_simplegui import create_window

win = create_window("Web Mode", 700, 400)
win.add_heading("Served over HTTP + SSE")

if __name__ == "__main__":
    # Or set SIMPLEGUI_BACKEND=browser and call win.run()
    win.serve(port=8765, open_browser=True)
```

---

## 2. Troubleshooting & Common Pitfalls

| Symptom / Question | Cause | Fix |
| :--- | :--- | :--- |
| `ModuleNotFoundError: No module named 'webview'` | Multiple Python installs (e.g., Homebrew Python vs Framework Python); `pywebview` isn't in the active interpreter | Run `python3 -m pip install "pywebview>=5.0"` using your active `python3`, or run with `SIMPLEGUI_BACKEND=browser` / `win.serve()` |
| Importing my app file pops open a GUI window during `pytest` | `win.run()` is at top-level without a guard | Always wrap launch in `if __name__ == "__main__": win.run()` |
| Why did `win.set_text("hv_1", "<b>Hi</b>")` show literal `<b>Hi</b>`? | `set_text()` escapes HTML intentionally via `textContent` to prevent XSS | Use `win.set_html("hv_1", "<b>Hi</b>")` for HTML views (`add_html_view`) |
| `win.ask(...)` or `win.prompt(...)` inside a button callback returned immediately without waiting | Calling blocking waits on the native UI thread would deadlock the window | Pass `callback=lambda w, res: ...` in UI callbacks, or call synchronously from a background thread (`with_busy_state` / `threading.Thread`) |
| A password or console control didn't restore from `form_state.json` | Intentional security & hygiene filter in `should_persist_control()` | Password controls (`password_input`, `form_password`, IDs containing `password`/`secret`/`token`/`pin`), buttons, labels, tables, charts, and logs are excluded automatically |
| Screenshots show `developer`, `studio-workstation`, or `/tmp/demo` | `SCREENSHOT_MODE=1` or `?demo=1` is set | Unset `SCREENSHOT_MODE` in normal use; keep it enabled when sharing screenshots |

---

## 3. Complete Production Studio Template

Save as `my_studio.py` and run with `python3 my_studio.py` (or `SIMPLEGUI_BACKEND=browser python3 my_studio.py`):

```python
"""Complete Production Studio Template built with py_simplegui."""

from __future__ import annotations

import datetime as _dt
from py_simplegui import create_window

INITIAL_TASKS = [
    ["TSK-101", "API Gateway", "Healthy", "12 ms"],
    ["TSK-102", "Worker Queue", "Running", "38 ms"],
    ["TSK-103", "SQLite Sync", "Healthy", "6 ms"],
    ["TSK-104", "Asset Builder", "Idle", "0 ms"],
]


def build_studio_window():
    win = create_window(
        "PySimpleGUI Operations Studio",
        width=980,
        height=700,
        theme="oled_obsidian_pro",
        app_id="ops_studio_template",
        auto_save_state=True,
    )
    win.set_state_int("ops_runs", 0)

    # Top Menu & Toolbar
    def _on_menu(w, item):
        if item == "Quit":
            w.close()
        elif item == "Refresh":
            _refresh_tasks(w)
        else:
            w.toast(f"Menu: {item}")

    win.add_menu_bar(
        "menu_main",
        [
            {"label": "File", "items": ["Refresh", "---", "Quit"]},
            {"label": "Tools", "items": ["Reset Filters", "Export Summary"]},
        ],
        on_click=_on_menu,
    )
    win.add_toolbar("tb_main", ["Refresh", "New Task", "Health Check"], on_click=_on_menu)

    win.add_heading("Operations Studio", "Monitor services, edit settings, and run tasks")

    with win.row():
        win.add_health_pill("badge_health", lambda: (True, "Engine Online"), interval_ms=5000)
        win.add_label("lbl_runs", "Completed Runs: 0").bold()
        win.add_horizontal_spacer(16)
        win.add_shortcut_help_modal()

    win.on_state_change("ops_runs", lambda w, val: w.set_text("lbl_runs", f"Completed Runs: {val}"))

    with win.tabs(selected_index=0):
        with win.tab("Services & Queue"):
            with win.row():
                win.add_search_input(
                    "Filter services...",
                    on_change=lambda w, q: _filter_tasks(w, q),
                ).id("txt_filter").expand_fill()
                win.add_button("Run Selected", _run_selected).bg("#0284c7").color("#ffffff").bold()
                win.add_button("Add Row", _prompt_add_task)

            win.add_table(
                "tbl_tasks",
                ["ID", "Service", "Status", "Latency"],
                INITIAL_TASKS,
                on_select=lambda w, row_id: w.set_status(f"Selected service: {row_id}"),
            ).context_menu(["Inspect", "Run Now", "---", "Copy ID"], on_select=lambda w, act: w.toast(f"Row action: {act}"))

        with win.tab("Telemetry & Logs"):
            with win.grid(cols=2, gap=16):
                with win.card("Latency Trend"):
                    win.add_chart(
                        "cht_latency",
                        chart_type="line",
                        height=170,
                        labels=["10:00", "10:05", "10:10", "10:15", "10:20"],
                        series=[{"name": "p50 (ms)", "values": [14, 18, 12, 16, 11]}],
                    )
                with win.card("Live Activity"):
                    win.add_activity_feed("feed_ops", height=170, items=[{"time": "10:00", "message": "Studio initialized"}])

        with win.tab("Settings"):
            with win.card("Workspace Preferences", "Persisted safely to form_state.json"):
                win.add_form_field("Workspace:", "txt_workspace", "/tmp/demo/studio")
                win.add_form_dropdown("Environment:", "dd_env", ["development", "staging", "production"], "development")
                win.add_form_switch("Auto-Refresh:", "swt_auto", "Enabled", True)
                win.add_theme_selector("dd_theme", "Theme:")

    win.enable_undo_redo()
    win.on_shortcut("ctrl+r", lambda w: _refresh_tasks(w))
    win.set_global_context_menu(["Refresh", "Cycle Theme", "About"])
    win.on_global_context_menu(_on_global_context)
    win.add_status_bar("Ready — Ctrl+R to refresh")
    return win


def _filter_tasks(w, query):
    q = (query or "").strip().lower()
    rows = [r for r in INITIAL_TASKS if not q or any(q in cell.lower() for cell in r)]
    w.set_table_rows("tbl_tasks", rows)
    w.set_status(f"Showing {len(rows)} of {len(INITIAL_TASKS)} services")


def _refresh_tasks(w):
    now = _dt.datetime.now().strftime("%H:%M:%S")
    w.increment_state_int("ops_runs", 1)
    w.add_activity_feed_item("feed_ops", now, "Refreshed service telemetry")
    w.set_status(f"Refreshed at {now}")
    w.toast("Telemetry refreshed", icon="success")


def _run_selected(w):
    sel = w.get_selected_rows("tbl_tasks")
    target = sel[0] if sel else "TSK-101"
    w.ask(
        f"Execute service task {target}?",
        title="Confirm Execution",
        callback=lambda win_ref, ok: _refresh_tasks(win_ref) if ok else win_ref.toast("Cancelled"),
    )


def _prompt_add_task(w):
    w.prompt(
        "Enter service name:",
        default="Cache Warmer",
        title="New Service",
        callback=lambda win_ref, name: (
            win_ref.append_table_row("tbl_tasks", ["TSK-NEW", name, "Queued", "0 ms"])
            if name
            else None
        ),
    )


def _on_global_context(w, action):
    if action == "Refresh":
        _refresh_tasks(w)
    elif action == "Cycle Theme":
        w.toast(f"Theme -> {w.cycle_theme()}")
    elif action == "About":
        w.info("PySimpleGUI Studio", "Built with py_simplegui")


if __name__ == "__main__":
    app = build_studio_window()
    app.run()
```
