"""Copy-and-paste RAD reference: runnable window showcasing every py_simplegui component type."""

from __future__ import annotations

import base64
import struct
import sys
import zlib
from pathlib import Path

_REPO_ROOT = str(Path(__file__).resolve().parent.parent)
if _REPO_ROOT not in sys.path:
    sys.path.insert(0, _REPO_ROOT)

from py_simplegui import SimpleWindow, create_window

_SVG_ICON = (
    "data:image/svg+xml,%3Csvg xmlns='http://www.w3.org/2000/svg' width='24' height='24' viewBox='0 0 24 24'%3E"
    "%3Crect width='24' height='24' rx='6' fill='%230284c7'/%3E"
    "%3Cpath d='M9 7l8 5-8 5V7z' fill='%23ffffff'/%3E%3C/svg%3E"
)
_SVG_SAMPLE = (
    "data:image/svg+xml,%3Csvg xmlns='http://www.w3.org/2000/svg' width='320' height='200' viewBox='0 0 320 200'%3E"
    "%3Cdefs%3E%3ClinearGradient id='g' x1='0' y1='0' x2='1' y2='1'%3E"
    "%3Cstop offset='0%25' stop-color='%230ea5e9'/%3E%3Cstop offset='100%25' stop-color='%236366f1'/%3E"
    "%3C/linearGradient%3E%3C/defs%3E%3Crect width='320' height='200' rx='12' fill='url(%23g)'/%3E"
    "%3Ctext x='160' y='108' text-anchor='middle' font-family='sans-serif' font-size='22' font-weight='700' fill='%23ffffff'%3Epy_simplegui%3C/text%3E%3C/svg%3E"
)
def _make_png_data_uri(
    width: int,
    height: int,
    rgb_start: tuple[int, int, int],
    rgb_end: tuple[int, int, int],
) -> str:
    """Create a tiny self-contained base64 PNG data URI accepted by SimpleUI safeSrc()."""
    rows: list[bytes] = []
    denom = max(1, width - 1)
    for _ in range(height):
        row = bytearray([0])
        for x in range(width):
            t = x / denom
            row.append(int(rgb_start[0] * (1.0 - t) + rgb_end[0] * t))
            row.append(int(rgb_start[1] * (1.0 - t) + rgb_end[1] * t))
            row.append(int(rgb_start[2] * (1.0 - t) + rgb_end[2] * t))
        rows.append(bytes(row))
    raw = b"".join(rows)

    def _chunk(tag: bytes, data: bytes) -> bytes:
        return struct.pack(">I", len(data)) + tag + data + struct.pack(">I", zlib.crc32(tag + data) & 0xFFFFFFFF)

    ihdr = struct.pack(">IIBBBBB", width, height, 8, 2, 0, 0, 0)
    png = b"\x89PNG\r\n\x1a\n" + _chunk(b"IHDR", ihdr) + _chunk(b"IDAT", zlib.compress(raw, 9)) + _chunk(b"IEND", b"")
    return "data:image/png;base64," + base64.b64encode(png).decode("ascii")


_PNG_BEFORE = _make_png_data_uri(240, 140, (51, 65, 85), (100, 116, 139))
_PNG_AFTER = _make_png_data_uri(240, 140, (14, 165, 233), (16, 185, 129))


def create_all_components_window() -> SimpleWindow:
    win = create_window(
        "py_simplegui — All Component Examples (RAD Copy & Paste)",
        1180,
        820,
        theme="apple_dark",
        auto_save_state=False,
    )

    win.add_menu_bar(
        "menu_main",
        [
            {"label": "File", "items": ["New", "Open", "---", "Quit"]},
            {"label": "Help", "items": ["Docs", "About"]},
        ],
        on_click=lambda w, item: w.toast(f"Menu: {item}"),
    )
    win.add_toolbar("tb_main", ["New", "Save", "Run", "Export"], on_click=lambda w, item: w.toast(f"Tool: {item}"))

    with win.row():
        win.add_heading("All Component Examples", "Copy-and-paste snippets for rapid RAD development")
        win.add_theme_selector("dd_theme", "Theme:")

    with win.tabs(selected_index=0):
        with win.tab("Typography & Buttons"):
            with win.grid(cols=2, gap=16):
                with win.card("Typography & Spacing"):
                    win.add_subheading("Subheading Example")
                    win.add_section_header("Section Header", "Subtitle text")
                    win.add_label("lbl_env", "Environment: Staging")
                    win.add_caption("Last synced 2 minutes ago")
                    win.add_divider()
                    win.add_vertical_spacer(8)
                    with win.row():
                        win.add_label("Left")
                        win.add_horizontal_spacer(24)
                        win.add_label("Right")
                with win.card("Buttons & Toolbars"):
                    with win.row():
                        win.add_button("btn_deploy", "Deploy", lambda w: w.toast("Deploying...")).bg("#0284c7").color("#ffffff").bold()
                        win.add_loading_button("Syncing...", on_click=lambda w: w.toast("Synced"))
                        win.add_copy_button("Copy Token", copy_text="demo-token-123")
                        win.add_help_button("Open documentation", on_click=lambda w: w.info("Help", "RAD quick reference"))
                        win.add_badge_button("Alerts", badge_count=3, on_click=lambda w: w.toast("3 alerts"))
                    win.add_split_button("Export", menu_items=["CSV", "JSON", "PDF"])
                    win.add_image_button(_SVG_ICON, caption="Launch")
                    win.add_button_group(["Day", "Week", "Month"], on_click=lambda w, label: w.toast(label))
                    win.add_quick_action_bar(["New", "Open", "Save", "Run"])
                    win.add_floating_toolbar(["Select", "Pen", "Text", "Zoom"])
                    win.add_toolbar_item("Refresh", icon="🔄")
                    win.add_app_launcher_tile("SQL Studio", icon="⚡", description="Run local queries")

        with win.tab("Inputs & Pickers"):
            with win.grid(cols=2, gap=16):
                with win.card("Text & Specialized Inputs"):
                    win.add_text_input("Enter name...", initial_val="Alex").id("txt_name")
                    win.add_input("txt_city", "Austin", "City")
                    win.add_password_input("Enter secret...").id("txt_pw")
                    win.add_password("txt_api_key", "API Key", "")
                    win.add_text_area("Write notes...", initial_val="Line 1\nLine 2").id("txt_notes")
                    win.add_search_input("Filter users...").id("txt_search")
                    win.add_animated_input("Quick search...")
                    win.add_inline_editable_label("lbl_edit", "Click to rename")
                    win.add_file_picker_field("txt_import", "/tmp/demo/data.csv")
                    win.add_file_path_bar("txt_path", "/tmp/demo/project")
                    win.add_pin_code("pin_2fa", digits=6)
                    win.add_masked_input("txt_phone", "(999) 999-9999")
                    win.add_tag_input("tags_demo", tags=["python", "rad"])
                    win.add_shortcut_recorder("shortcut_rec", initial="Ctrl+K")
                    win.add_fields_row([
                        {"label": "First", "id": "txt_first", "placeholder": "Jane", "value": ""},
                        {"label": "Last", "id": "txt_last", "placeholder": "Doe", "value": ""},
                    ])
                with win.card("Selection, Toggles & Pickers"):
                    win.add_checkbox("Enable auto-save", checked=True).id("chk_save")
                    win.add_switch("Dark mode", checked=True).id("swt_dark")
                    win.add_radio("Option A", "grp_single", checked=True)
                    win.add_radio_group("rad_env", ["Development", "Staging", "Production"], "Development")
                    win.add_segmented_control(["List", "Grid", "Board"], selected_index=0)
                    win.add_pill_toggle("pill_mode", ["Fast", "Balanced", "Accurate"], selected_index=1)
                    win.add_mode_control("mode_run", ["Edit", "Preview"], selected_index=0)
                    win.add_dropdown("dd_region", ["us-east", "us-west", "eu-central"], "us-east")
                    win.add_list_box("lst_items", ["Alpha", "Beta", "Gamma"], "Alpha")
                    win.add_color_well("#38bdf8")
                    win.add_color_palette("pal_accent", ["#0a84ff", "#10b981", "#f59e0b", "#ef4444"], "#0a84ff")
                    win.add_color_swatch("swt_colors", ["#0284c7", "#8b5cf6", "#ec4899"], "#0284c7")
                    win.add_date_picker("2026-12-18")
                    win.add_time_picker("14:30")
                    win.add_date_time_picker("dt_start", "2026-12-18T14:30")
                    win.add_date_range_picker("dt_range", "2026-12-01", "2026-12-18")
                    win.add_filter_chips("fchip_demo", ["All", "Open", "Closed"], selected=["Open"])
                    win.add_star_rating("sr_demo", value=4, max_val=5)
                    win.add_feedback_mood("mood_demo", selected="happy")

        with win.tab("Sliders, Forms & Badges"):
            with win.grid(cols=2, gap=16):
                with win.card("Sliders, Numbers & Progress"):
                    win.add_slider(0, 100, 60).id("sld_main")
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
                with win.card("Compound Form Builders & Badges"):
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
                    with win.row():
                        win.add_badge("Live", "success")
                        win.add_status_indicator("API Online", "success")
                        win.add_count_badge("Notifications", count=7)
                        win.add_hotkey_badge(["Ctrl", "Shift", "P"])
                    win.add_banner("All services operational", "success")
                    win.add_info_callout("Heads Up", "Scheduled maintenance tonight.", "info")
                    win.add_hero_banner("RAD Studio", "Build desktop tools fast", badge="v1.0")
                    win.add_link("Documentation", "https://example.com/docs")
                    win.add_tooltip_box("Hover Me", "Helpful tooltip text")
                    win.add_tag_cloud(["Python", "HTML", "CSS", "SQLite"])

        with win.tab("Navigation & Data"):
            with win.grid(cols=2, gap=16):
                with win.card("Navigation & Containers"):
                    win.add_breadcrumbs("bc_main", ["Home", "Projects", "Demo"])
                    win.add_pagination("pg_main", total_pages=10, current_page=1)
                    win.add_nav_rail(["Home", "Search", "Metrics", "Settings"])
                    win.add_sidebar("sb_nav", "Workspace", ["Overview", "Data", "Logs"])
                    win.add_dropdown_menu("ddm_actions", "Actions", ["Duplicate", "Archive", "Delete"])
                    win.add_command_palette("cmd_pal", ["Open File", "Switch Theme", "Export CSV"])
                    win.add_disclosure("Advanced Options", "Debug logging panel.", expanded=False)
                    win.add_accordion_group([
                        {"title": "Section 1", "content": "First panel"},
                        {"title": "Section 2", "content": "Second panel"},
                    ])
                    win.add_tabs(["General", "About"], selected_index=0, panels=["General info", "About info"])
                    win.add_list_group(["Inbox", "Starred", "Sent"])
                    win.add_split_pane("split_demo", left_text="Left Pane", right_text="Right Pane")
                    win.add_status_dock([
                        {"icon": "🟢", "label": "API", "value": "Online"},
                        {"icon": "⚡", "label": "Latency", "value": "12ms"},
                    ])
                with win.card("Tables, Trees & Boards"):
                    win.add_table(
                        "tbl_services",
                        ["ID", "Service", "Latency", "Status"],
                        [
                            ["api-1", "Gateway", "12 ms", "Healthy"],
                            ["db-1", "SQLite Store", "3 ms", "Healthy"],
                        ],
                    )
                    win.spreadsheet_grid(
                        "grid_demo",
                        ["Service", "Region", "Latency", "State"],
                        [
                            ["Auth API", "us-east", "12ms", "Healthy"],
                            ["Queue", "eu-west", "28ms", "Active"],
                        ],
                        height=140,
                    )
                    win.add_tree_view([
                        {"label": "src", "children": [{"label": "main.py"}]},
                        {"label": "README.md"},
                    ])
                    win.add_tree_node("Config", children=["settings.json"])
                    win.add_property_grid("prop_demo", {"Host": "127.0.0.1", "Port": "8080"})
                    win.add_key_value_card("kv_demo", "Runtime", ["Python", "Backend"], ["3.13", "pywebview"])
                    win.add_json_tree({"service": "gateway", "status": "ok"})
                    win.add_transfer_list("xfer_demo", left_items=["Read", "Write"], right_items=["Admin"])
                    win.add_kanban_board([
                        {"title": "Todo", "cards": ["Add export"]},
                        {"title": "Done", "cards": ["Theme picker"]},
                    ])

        with win.tab("Code, Media & Charts"):
            with win.grid(cols=2, gap=16):
                with win.card("Code, Logs & Media"):
                    win.add_console("con_demo", height=100, lines=["$ ready", "[INFO] Connected"])
                    win.add_terminal_view(["$ ls -la", "main.py"], height=90)
                    win.add_log_viewer("log_demo", entries=["[INFO] Started"], height=100)
                    win.add_code_view('def hello():\n    return "world"', language="python")
                    win.add_code_editor('print("edit me")', language="python", height=90)
                    win.add_code_studio("Snippet", "x = [i * 2 for i in range(5)]", language="python")
                    win.add_diff_view("timeout = 30", "timeout = 60")
                    win.add_markdown_view("md_demo", "### Release Notes\n- Ready to **copy & paste**")
                    win.add_html_view("hv_demo", "<div><b>Custom HTML Block</b></div>")
                    win.add_image(_SVG_SAMPLE, width=160, height=100)
                    win.add_image_gallery([_SVG_SAMPLE, _PNG_AFTER])
                    win.add_carousel(["Slide 1", "Slide 2"])
                    win.add_media_player("", title="Sample Track")
                    win.add_audio_waveform("audio_wave", bars=24)
                    win.add_qr_code("qr_demo", "https://example.com", size=110)
                    win.add_browser_view("about:blank", width=360, height=120)
                    win.add_drop_zone("drop_demo", "Drop files here")
                with win.card("Charts, Telemetry & AI Chat"):
                    win.add_chart("crt_line", "line", 140, series=[{"name": "Req", "data": [15, 28, 34, 52]}])
                    win.multi_series_chart(
                        [
                            {"name": "API rps", "data": [120, 148, 172]},
                            {"name": "Worker", "data": [64, 78, 91]},
                        ],
                        labels=["10:00", "10:05", "10:10"],
                        height=140,
                    )
                    win.add_resource_monitor("res_demo", cpu=34, ram=58, disk=46)
                    win.add_rating_breakdown("rating_bd", score=4.6, reviews=128)
                    win.add_sparkline("spk_demo", [10, 14, 12, 18, 22], height=32)
                    win.add_circular_progress("cp_demo", value=78, title="Build", subtitle="78%")
                    win.add_donut_chart("dnt_cpu", "CPU", 72, "8 Cores")
                    win.add_gauge("gge_mem", "Memory", 58)
                    win.add_stat_grid([{"label": "Users", "value": "1,482", "delta": "+18%"}])
                    win.add_score_card("Quality Score", 94, subtitle="Passing", grade="A")
                    win.add_activity_feed("act_demo", height=100, items=[{"time": "12:04", "text": "Done"}])
                    win.add_timeline("tl_demo", height=100, items=[{"time": "10:00", "title": "Deploy"}])
                    win.add_http_request_card("GET", "https://api.example.com/v1/health", 200, "12ms")
                    win.add_env_vars("env_demo", {"ENV": "staging"})
                    win.add_calendar_view("cal_demo")
                    win.add_user_profile_card({"name": "Alex Rivera", "role": "Developer", "email": "alex@example.com"})
                    win.add_chat_thread("chat_demo", messages=[{"role": "assistant", "content": "Hello!"}])
                    win.add_prompt_composer("prompt_demo", placeholder="Ask anything...")

        with win.tab("Enterprise & Packs"):
            with win.grid(cols=2, gap=16):
                with win.card("Enterprise SimpleUI Widgets"):
                    win.skeleton()
                    win.paper("Paper Card", "Elevated surface block")
                    win.empty_state("No Records", "Try adjusting your filters")
                    win.result("success", "Deployment Complete", "Service is live")
                    win.avatar_group(["A", "B", "C"])
                    win.descriptions("Service Metadata", [{"label": "Owner", "value": "Platform"}])
                    win.statistic("Active Users", "1,482", trend="+18%")
                    win.countdown("Release Window")
                    win.watermark("CONFIDENTIAL", "Internal preview")
                    win.masonry(["Card A", "Card B"])
                    win.image_compare(_PNG_BEFORE, _PNG_AFTER)
                    win.marquee(["Build Passed", "Zero Errors"])
                    win.typography("h6", "Typography Variant")
                    win.chips(["Python 3.13", "pywebview", "RAD"])
                    win.virtual_list([f"Row {i}" for i in range(1, 21)], height=120)
                    win.anchor(["Overview", "Inputs", "Charts"])
                    win.scroll_progress()
                with win.card("Overlays, Advanced Inputs & Packs"):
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
                    win.autocomplete(["Apple", "Banana", "Cherry"])
                    win.cascader([{"label": "US", "children": [{"label": "TX"}]}])
                    win.tree_select([{"label": "Root", "children": [{"label": "Child"}]}])
                    win.mentions(["alex", "jordan"])
                    win.signature_pad(height=120)
                    win.rich_text(height=120)
                    win.query_builder(["status", "region"])
                    win.node_graph(
                        [{"id": "n1", "label": "Ingest", "status": "success"}, {"id": "n2", "label": "Run", "status": "running"}],
                        [{"from": "n1", "to": "n2"}],
                        id="ng_demo",
                        height=140,
                    )
                    win.cron_builder("*/15 * * * *")
                    win.hex_viewer(b"py_simplegui")
                    win.gantt_timeline(
                        [
                            {"label": "Design", "start": "2026-12-18", "end": "2026-12-20"},
                            {"label": "Build", "start": "2026-12-20", "end": "2026-12-24"},
                        ]
                    )
                    win.image_cropper(_PNG_AFTER, height=140)
                    win.mic_recorder()

    win.add_status_bar("All component examples loaded cleanly")
    return win


if __name__ == "__main__":
    create_all_components_window().run()
