# Copy-and-Paste RAD Component Examples

Ready-to-paste Python snippets for every component type in `py_simplegui`.

For a runnable showcase containing every category in one window, see [all_components_copy_paste.py](file:///Users/codecaine/py_simplegui/examples/all_components_copy_paste.py).

## Starter Template

```python
from py_simplegui import create_window

win = create_window("My RAD App", 1040, 740, theme="apple_dark")

# Paste any component snippet below

win.add_status_bar("Ready")

if __name__ == "__main__":
    win.run()
```

---

## 1. Layout & Containers

```python
# Horizontal row
with win.row():
    win.add_text_input("Search...").id("txt_q").expand_fill()
    win.add_button("Search", lambda w: w.toast(w.get_text("txt_q")))

# Equal-width grid
with win.grid(cols=3, gap=16):
    with win.card("CPU"):
        win.add_gauge("g_cpu", "Load", 42)
    with win.card("Memory"):
        win.add_gauge("g_mem", "RAM", 68)
    with win.card("Disk"):
        win.add_gauge("g_disk", "SSD", 54)

# Titled card
with win.card("Server Settings", "Changes apply on restart"):
    win.add_form_field("Host:", "txt_host", "127.0.0.1")
    win.add_form_number("Port:", "num_port", 8080)

# Multi-tab container
with win.tabs(selected_index=0):
    with win.tab("Overview"):
        win.add_label("Overview tab content")
    with win.tab("Logs"):
        win.add_log_viewer("log_main", entries=["[INFO] Boot complete"], height=180)

# Standalone visual layout widgets
win.add_grid(columns=2, gap=12)
win.add_group_box("Group Box", height=120)
win.add_scroll_view(height=180)
win.add_split_pane("split_demo", left_text="Left Pane", right_text="Right Pane")
```

---

## 2. Typography & Spacing

```python
win.add_heading("Deployment Console", "Manage release targets")
win.add_subheading("Environment Details")
win.add_section_header("Release Notes", "v1.0.0")
win.add_label("lbl_env", "Environment: Staging")
win.add_caption("Last synced 2 minutes ago")
win.add_divider()
win.add_vertical_spacer(12)
with win.row():
    win.add_label("Left")
    win.add_horizontal_spacer(24)
    win.add_label("Right")
```

---

## 3. Buttons & Toolbars

```python
with win.row():
    win.add_button("btn_deploy", "Deploy", lambda w: w.toast("Deploying...")).bg("#0284c7").color("#ffffff").bold()
    win.add_loading_button("Syncing...", on_click=lambda w: w.toast("Synced"))
    win.add_copy_button("Copy Token", copy_text="demo-token-123")
    win.add_help_button("Open documentation", on_click=lambda w: w.info("Help", "RAD quick reference"))
    win.add_badge_button("Alerts", badge_count=3, on_click=lambda w: w.toast("3 alerts"))

win.add_split_button("Export", menu_items=["CSV", "JSON", "PDF"], on_click=lambda w: w.toast("Exporting..."))
_ICON_SVG = "data:image/svg+xml,%3Csvg xmlns='http://www.w3.org/2000/svg' width='24' height='24' viewBox='0 0 24 24'%3E%3Crect width='24' height='24' rx='6' fill='%230284c7'/%3E%3Cpath d='M9 7l8 5-8 5V7z' fill='%23fff'/%3E%3C/svg%3E"
win.add_image_button(_ICON_SVG, caption="Launch", on_click=lambda w: w.toast("Image button clicked"))
win.add_button_group(["Day", "Week", "Month"], on_click=lambda w, label: w.toast(label))
win.add_quick_action_bar(["New", "Open", "Save", "Run"], on_select=lambda w, act: w.toast(act))
win.add_floating_toolbar(["Select", "Pen", "Text", "Zoom"], on_select=lambda w, tool: w.toast(tool))
win.add_toolbar_item("Refresh", icon="🔄", on_click=lambda w: w.toast("Refreshed"))
win.add_app_launcher_tile("SQL Studio", icon="⚡", description="Run local queries", on_click=lambda w: w.toast("Opening..."))
```

---

## 4. Text & Specialized Inputs

```python
win.add_text_input("Enter name...", initial_val="Alex").id("txt_name")
win.add_input("txt_city", "Austin", "City")
win.add_password_input("Enter secret...").id("txt_pw")
win.add_password("txt_api_key", "API Key", "")
win.add_text_area("Write notes...", initial_val="Line 1\nLine 2").id("txt_notes")
win.add_search_input("Filter users...", on_change=lambda w, q: w.set_status(f"Filter: {q}")).id("txt_search")
win.add_animated_input("Quick search...", value="", on_change=lambda w, v: w.set_status(v))
win.add_inline_editable_label("lbl_edit", "Click to rename")
win.add_file_picker_field("txt_import", "/tmp/demo/data.csv")
win.add_file_path_bar("txt_path", "/tmp/demo/project")
win.add_pin_code("pin_2fa", digits=6, on_change=lambda w, code: w.set_status(f"PIN: {code}"))
win.add_masked_input("txt_phone", "(999) 999-9999")
win.add_tag_input("tags_demo", tags=["python", "rad"], on_change=lambda w, t: w.set_status(str(t)))
win.add_shortcut_recorder("shortcut_rec", initial="Ctrl+K", on_change=lambda w, k: w.toast(k))
win.add_fields_row([
    {"label": "First", "id": "txt_first", "placeholder": "Jane", "value": ""},
    {"label": "Last", "id": "txt_last", "placeholder": "Doe", "value": ""},
])
```

---

## 5. Selection, Toggles & Pickers

```python
win.add_checkbox("Enable auto-save", checked=True, on_change=lambda w, v: w.set_status(f"Auto-save: {v}")).id("chk_save")
win.add_switch("Dark mode", checked=True, on_change=lambda w, v: w.set_status(f"Switch: {v}")).id("swt_dark")
win.add_radio("Option A", "grp_single", checked=True)
win.add_radio_group("rad_env", ["Development", "Staging", "Production"], "Development")
win.add_segmented_control(["List", "Grid", "Board"], selected_index=0, on_change=lambda w, v: w.toast(str(v)))
win.add_pill_toggle("pill_mode", ["Fast", "Balanced", "Accurate"], selected_index=1)
win.add_mode_control("mode_run", ["Edit", "Preview"], selected_index=0)
win.add_dropdown("dd_region", ["us-east", "us-west", "eu-central"], "us-east", lambda w, v: w.toast(v))
win.add_theme_selector("dd_theme", "Theme:")
win.add_list_box("lst_items", ["Alpha", "Beta", "Gamma"], "Alpha", lambda w, v: w.set_status(str(v)))
win.add_color_well("#38bdf8", on_change=lambda w, c: w.set_status(c))
win.add_color_palette("pal_accent", ["#0a84ff", "#10b981", "#f59e0b", "#ef4444"], "#0a84ff")
win.add_color_swatch("swt_colors", ["#0284c7", "#8b5cf6", "#ec4899"], "#0284c7")
win.add_date_picker("2026-12-18")
win.add_time_picker("14:30")
win.add_date_time_picker("dt_start", "2026-12-18T14:30")
win.add_date_range_picker("dt_range", "2026-12-01", "2026-12-18")
win.add_filter_chips("fchip_demo", ["All", "Open", "Closed"], selected=["Open"])
win.add_star_rating("sr_demo", value=4, max_val=5)
win.add_feedback_mood("mood_demo", selected="happy")
```

---

## 6. Sliders, Numbers & Progress

```python
win.add_slider(0, 100, 60, on_change=lambda w, v: w.set_status(f"Slider: {v}")).id("sld_main")
win.add_vertical_slider("sld_vert", 0, 100, 45)
win.add_range_slider("sld_range", 0, 100, low=20, high=80)
win.add_knob("knob_gain", min_val=0, max_val=100, val=65)
win.add_stepper(0, 100, 15).id("stp_count")
win.add_unit_input("ui_timeout", value=250, unit="ms")
win.add_progress_bar(72, 100).id("prg_main")
win.add_segment_distribution_bar(
    "seg_demo",
    [
        {"label": "Python", "value": 62, "color": "#0284c7"},
        {"label": "JS/CSS", "value": 24, "color": "#10b981"},
        {"label": "JSON", "value": 14, "color": "#f59e0b"},
    ],
)
win.add_spinner(size=24, text="Loading...")
```

---

## 7. Badges, Banners, Callouts & Links

```python
with win.row():
    win.add_badge("Live", "success")
    win.add_badge("Beta", "warning")
    win.add_status_indicator("API Online", "success")
    win.add_count_badge("Notifications", count=7)
    win.add_hotkey_badge(["Ctrl", "Shift", "P"])

win.add_banner("All services operational", "success")
win.add_info_callout("Heads Up", "Scheduled maintenance tonight at 02:00 UTC.", "info")
win.add_hero_banner("RAD Studio", "Build desktop tools fast", badge="v1.0")
win.add_link("Documentation", "https://example.com/docs")
win.add_tooltip_box("Hover Me", "Helpful tooltip text")
win.add_tag_cloud(["Python", "HTML", "CSS", "SQLite", "Webview"])
```

---

## 8. Navigation, Menus & Window Bars

```python
win.add_menu_bar(
    "menu_main",
    [
        {"label": "File", "items": ["New", "Open", "---", "Quit"]},
        {"label": "Help", "items": ["Docs", "About"]},
    ],
    on_click=lambda w, item: w.toast(f"Menu: {item}"),
)
win.add_toolbar("tb_main", ["New", "Save", "Run", "Export"], on_click=lambda w, item: w.toast(f"Tool: {item}"))
win.add_breadcrumbs("bc_main", ["Home", "Projects", "Demo"], on_click=lambda w, seg: w.toast(seg))
win.add_pagination("pg_main", total_pages=10, current_page=1, on_change=lambda w, p: w.set_status(f"Page {p}"))
win.add_nav_rail(["Home", "Search", "Metrics", "Settings"], on_select=lambda w, item: w.toast(item))
win.add_sidebar("sb_nav", "Workspace", ["Overview", "Data", "Logs", "Settings"])
win.add_dropdown_menu("ddm_actions", "Actions", ["Duplicate", "Archive", "Delete"])
win.add_command_palette("cmd_pal", ["Open File", "Switch Theme", "Export CSV"])
win.add_disclosure("Advanced Options", "Toggle debug logging and verbose output.", expanded=False)
win.add_accordion_group([
    {"title": "Section 1", "content": "First collapsible panel"},
    {"title": "Section 2", "content": "Second collapsible panel"},
])
win.add_tabs(["General", "Security", "About"], selected_index=0, panels=["General info", "Security info", "About info"])
win.add_list_group(["Inbox", "Starred", "Sent", "Archive"], on_select=lambda w, item: w.toast(item))
win.add_status_dock([
    {"icon": "🟢", "label": "API", "value": "Online"},
    {"icon": "⚡", "label": "Latency", "value": "12ms"},
])
win.add_status_bar("Ready")
```

---

## 9. Tables, Trees, Properties & Boards

```python
win.add_table(
    "tbl_services",
    ["ID", "Service", "Latency", "Status"],
    [
        ["api-1", "Gateway", "12 ms", "Healthy"],
        ["db-1", "SQLite Store", "3 ms", "Healthy"],
    ],
    lambda w, row_id: w.set_status(f"Selected: {row_id}"),
)

win.spreadsheet_grid(
    "grid_demo",
    ["Service", "Region", "Latency", "State"],
    [
        ["Auth API", "us-east", "12ms", "Healthy"],
        ["Queue", "eu-west", "28ms", "Active"],
    ],
    height=150,
)

win.add_tree_view([
    {"label": "src", "children": [{"label": "main.py"}, {"label": "utils.py"}]},
    {"label": "README.md"},
])
win.add_tree_node("Config", children=["settings.json", "themes.json"])

win.add_property_grid("prop_demo", {"Host": "127.0.0.1", "Port": "8080", "TLS": "Enabled"})
win.add_key_value_card("kv_demo", "Runtime Info", ["Python", "Backend"], ["3.13", "pywebview"])
win.add_json_tree({"service": "gateway", "status": "ok", "nodes": [1, 2, 3]})
win.add_transfer_list("xfer_demo", left_items=["Read", "Write"], right_items=["Admin"])

win.add_kanban_board([
    {"title": "Todo", "cards": ["Add export", "Write tests"]},
    {"title": "Doing", "cards": ["Build dashboard"]},
    {"title": "Done", "cards": ["Theme picker"]},
])
```

---

## 10. Code, Logs, Markdown & Media

```python
win.add_console("con_demo", height=120, lines=["$ ready", "[INFO] Connected"])
win.add_terminal_view(["$ ls -la", "main.py  README.md"], height=120)
win.add_log_viewer("log_demo", entries=["[INFO] Started", "[WARN] High latency"], height=140)
win.add_code_view('def hello():\n    return "world"', language="python")
win.add_code_editor('print("edit me")', language="python", height=120)
win.add_code_studio("Snippet", 'x = [i * 2 for i in range(5)]', language="python")
win.add_diff_view("timeout = 30\nretries = 1", "timeout = 60\nretries = 3")
win.add_markdown_view("md_demo", "### Release Notes\n- Added **copy-paste** examples\n- Fast `RAD` workflow")
win.add_html_view("hv_demo", "<div style='padding:8px'><b>Custom HTML Block</b></div>")
_SAMPLE_IMG = "data:image/svg+xml,%3Csvg xmlns='http://www.w3.org/2000/svg' width='320' height='200' viewBox='0 0 320 200'%3E%3Crect width='320' height='200' rx='12' fill='%230284c7'/%3E%3Ctext x='160' y='108' text-anchor='middle' font-family='sans-serif' font-size='22' fill='%23fff'%3ESample%3C/text%3E%3C/svg%3E"
win.add_image(_SAMPLE_IMG, width=160, height=100)
win.add_image_gallery([_SAMPLE_IMG, _SAMPLE_IMG])
win.add_carousel(["Slide 1", "Slide 2", "Slide 3"])
win.add_media_player("", title="Sample Track")
win.add_audio_waveform("audio_wave", bars=32)
win.add_qr_code("qr_demo", "https://example.com", size=120)
win.add_browser_view("about:blank", width=480, height=180)
win.add_drop_zone("drop_demo", "Drop CSV or JSON files here")
```

---

## 11. Charts, Gauges & Telemetry

```python
win.add_chart("crt_line", "line", 150, series=[{"name": "Requests", "data": [15, 28, 34, 52, 48, 76]}])
win.multi_series_chart(
    [
        {"name": "API rps", "data": [120, 148, 139, 172, 195]},
        {"name": "Worker", "data": [64, 78, 82, 91, 108]},
    ],
    labels=["10:00", "10:05", "10:10", "10:15", "10:20"],
    height=160,
)
win.add_resource_monitor("res_demo", cpu=34, ram=58, disk=46)
win.add_rating_breakdown("rating_bd", score=4.6, reviews=128)
win.add_sparkline("spk_demo", [10, 14, 12, 18, 22, 19, 26], height=34)
win.add_circular_progress("cp_demo", value=78, title="Build", subtitle="78%")
win.add_donut_chart("dnt_cpu", "CPU", 72, "8 Cores")
win.add_gauge("gge_mem", "Memory", 58)
win.add_stat_grid([
    {"label": "Users", "value": "1,482", "delta": "+18%"},
    {"label": "Uptime", "value": "99.98%", "delta": "+0.02%"},
])
win.add_score_card("Quality Score", 94, subtitle="All checks passing", grade="A")
win.add_activity_feed("act_demo", height=120, items=[{"time": "12:04", "text": "Build finished"}])
win.add_timeline("tl_demo", height=130, items=[{"time": "10:00", "title": "Deploy", "subtitle": "v1.0.0"}])
win.add_http_request_card("GET", "https://api.example.com/v1/health", 200, "12ms")
win.add_env_vars("env_demo", {"ENV": "staging", "PORT": "8080"})
win.add_calendar_view("cal_demo")
win.add_user_profile_card({"name": "Alex Rivera", "role": "Developer", "email": "alex@example.com"})
```

---

## 12. AI & Chat

```python
win.add_chat_thread(
    "chat_demo",
    messages=[
        {"role": "user", "content": "Summarize today's build status."},
        {"role": "assistant", "content": "All 12 checks passed with zero regressions."},
    ],
)
win.add_prompt_composer(
    "prompt_demo",
    placeholder="Ask anything...",
    on_send=lambda w, text: w.append_chat_message("chat_demo", "user", text),
)
```

---

## 13. Compound Labeled Form Builders

```python
win.add_form_field("Project:", "f_proj", "rad_demo", "Enter name")
win.add_form_password("Secret:", "f_pw", "")
win.add_form_textarea("Description:", "f_desc", "Internal tool")
win.add_form_dropdown("Region:", "f_reg", ["us-east", "us-west"], "us-east")
win.add_form_slider("Threads:", "f_thr", 4, 1, 16)
win.add_form_number("Retries:", "f_ret", 3)
win.add_form_date_picker("Target Date:", "f_dt", "2026-12-31")
win.add_form_progress("Completion:", "f_prg", 65, 100)
win.add_form_switch("Notifications:", "f_swt", "Enabled", True)
win.add_form_link("Docs:", "f_lnk", "Open Guide", "https://example.com")
```

---

## 14. Nameless Shorthand Helpers

```python
win.donut("CPU", 72, "8 Cores")
win.score_card("Health", 98, "Optimal", "A+")
win.search_field("Quick filter...")
win.code_box('print("hello")', "python")
win.banner("Shorthand banner", "info")
win.stat_card("Orders", "412")
win.stat_grid([{"label": "MRR", "value": "$12.4k"}])
win.radial_gauge("Disk", 54)
win.nav_rail(["Home", "Files", "Settings"])
win.floating_toolbar(["Cut", "Copy", "Paste"])
win.password("Secret...")
```

---

## 15. Enterprise & Extension Pack SimpleUI Widgets

```python
# Feedback, Display & Layout
win.skeleton()
win.paper("Paper Card", "Elevated surface block")
win.empty_state("No Records", "Try adjusting your filters")
win.result("success", "Deployment Complete", "Service is live")
win.avatar_group(["A", "B", "C"])
win.descriptions("Service Metadata", [{"label": "Owner", "value": "Platform"}])
win.statistic("Active Users", "1,482", trend="+18%")
win.countdown("Release Window")
win.watermark("CONFIDENTIAL", "Internal preview")
win.masonry(["Card A", "Card B", "Card C"])
_BEFORE_IMG = "data:image/svg+xml,%3Csvg xmlns='http://www.w3.org/2000/svg' width='320' height='180' viewBox='0 0 320 180'%3E%3Crect width='320' height='180' fill='%23334155'/%3E%3Ctext x='160' y='96' text-anchor='middle' font-family='sans-serif' font-size='20' fill='%23fff'%3EBefore%3C/text%3E%3C/svg%3E"
_AFTER_IMG = "data:image/svg+xml,%3Csvg xmlns='http://www.w3.org/2000/svg' width='320' height='180' viewBox='0 0 320 180'%3E%3Crect width='320' height='180' fill='%230f766e'/%3E%3Ctext x='160' y='96' text-anchor='middle' font-family='sans-serif' font-size='20' fill='%23fff'%3EAfter%3C/text%3E%3C/svg%3E"
win.image_compare(_BEFORE_IMG, _AFTER_IMG)
win.marquee(["Build Passed", "Zero Errors", "409 Themes"])
win.typography("h6", "Typography Variant")
win.chips(["Python 3.13", "pywebview", "RAD"])
win.virtual_list([f"Row {i}" for i in range(1, 51)], height=160)
win.anchor(["Overview", "Inputs", "Charts"])
win.scroll_progress()

# Navigation & Overlays
win.app_bar("RAD Studio", items=["Home", "Docs"])
win.bottom_nav(["Feed", "Search", "Profile"])
win.fab("add")
win.speed_dial(["New", "Upload", "Share"])
win.back_to_top()
win.drawer("Menu", id="drw_main", items=["Dashboard", "Settings"])
win.backdrop(id="bd_main")
win.popover("More Info", content="Quick details popover")
win.hover_card("Hover Details", content="Appears on hover")
win.popconfirm("Delete", "Delete this item?")
win.tour(
    [{"target": "#btn_deploy", "title": "Deploy", "text": "Click to deploy"}],
    id="tour_main",
    trigger="Start Tour",
)
win.add_modal("mdl_demo", "Confirm Action", "Proceed with update?")

# Advanced Inputs
win.autocomplete(["Apple", "Banana", "Cherry"])
win.cascader([{"label": "US", "children": [{"label": "TX"}, {"label": "CA"}]}])
win.tree_select([{"label": "Root", "children": [{"label": "Child"}]}])
win.mentions(["alex", "jordan", "taylor"])
win.signature_pad(height=140)
win.rich_text(height=160)

# AI/Dev & Grid/Viz Extension Pack
win.query_builder(["status", "region", "latency"])
win.node_graph(
    [
        {"id": "n1", "label": "Ingest", "status": "success"},
        {"id": "n2", "label": "Transform", "status": "running"},
    ],
    [{"from": "n1", "to": "n2"}],
    id="ng_demo",
    height=180,
)
win.cron_builder("*/15 * * * *")
win.hex_viewer(b"py_simplegui")
win.gantt_timeline(
    [
        {"label": "Design", "start": "2026-12-18", "end": "2026-12-20"},
        {"label": "Build", "start": "2026-12-20", "end": "2026-12-24"},
    ]
)
win.image_cropper(_BEFORE_IMG, height=160)
win.mic_recorder()
```

---

## 16. Dialogs & Toasts (Inside Callbacks)

```python
win.toast("Saved successfully!", "success")
win.info("Info", "Operation completed.")
win.warning("Warning", "Disk space is getting low.")
win.error("Error", "Could not connect to server.")
win.confirm("Proceed?", "Apply changes now?", lambda ok: win.toast(f"Confirmed: {ok}"))
win.prompt("Rename", "New name:", lambda text: win.toast(f"Renamed to {text}"))
```
