"""Comprehensive tests for full Bun SimpleGUI parity: 49 components, 28 mid-tier controls, native window APIs, test triggers, and OS system helpers."""

from __future__ import annotations

import json
from pathlib import Path
import time

from py_simplegui import (
    create_window,
    get_system_appearance,
    get_ui_default_sizes,
    is_keychain_available,
    request_single_instance_lock,
    set_dock_badge,
    watch_path,
)


def test_all_49_ui_components_and_lazy_asset_injection() -> None:
    sizes = get_ui_default_sizes()
    assert len(sizes) == 49

    # Window WITHOUT sgu components must NOT inject sgu-style / sgu-script
    plain = create_window("Plain", 600, 400, auto_save_state=False)
    plain.add_button("Go", lambda w: None)
    plain_html = plain.generate_html(hosted_mode=True)
    assert 'id="sgu-style"' not in plain_html
    assert 'id="sgu-script"' not in plain_html

    # Window WITH all 33 enterprise + 7 pack components + ui() calls
    win = create_window("Enterprise Parity", 1000, 720, auto_save_state=False)
    win.skeleton({"lines": 3})
    win.paper("Paper", "Hello <world>")
    win.empty_state("No rows")
    win.result("success", "OK", "Done")
    win.app_bar("Studio", ["Home", "Docs"])
    win.bottom_nav(["Home", "Search"])
    win.fab("add")
    win.speed_dial([{"label": "New", "icon": "+"}])
    win.back_to_top()
    win.drawer("Nav", id="drw_nav")
    win.backdrop(id="bd_busy")
    win.popover("Info", content="Tooltip body")
    win.popconfirm("Delete", "Confirm?", id="pc_del")
    win.tour([{"title": "Step 1", "text": "Start here"}], id="tr_onboard")
    win.autocomplete(["apple", "apricot"])
    win.cascader([{"label": "US", "children": [{"label": "TX"}]}])
    win.tree_select([{"label": "Root", "children": []}])
    win.mentions(["@alex", "@sam"])
    win.signature_pad()
    win.rich_text(value="<p>Hello</p>")
    win.avatar_group([{"name": "Ada"}, {"name": "Alan"}])
    win.descriptions("Specs", [{"label": "OS", "value": "macOS"}])
    win.statistic("Users", 1280)
    win.countdown("Launch", seconds=120)
    win.watermark("DRAFT", "Preview body")
    win.masonry(["A", "B", "C"])
    win.image_compare("a.png", "b.png")
    win.marquee(["Build green", "Tests pass"])
    win.typography("h2", "Heading Text")
    win.chips(["Python", "WebView"])
    win.virtual_list([f"Row {i}" for i in range(100)])
    win.anchor(["#top", "#bottom"])
    win.scroll_progress()

    # Pack AI/Dev & Grid/Viz widgets
    win.query_builder(["status", "latency"], id="qb_main")
    win.node_graph([{"id": "n1", "label": "Start"}], [], id="ng_pipe")
    win.cron_builder("*/5 * * * *", id="cb_sched")
    win.hex_viewer(b"HELLO", id="hv_bytes")
    win.gantt_timeline([{"id": "t1", "name": "Build", "start": 0, "end": 5}])
    win.image_cropper("sample.png")
    win.mic_recorder()

    html = win.generate_html(hosted_mode=True)
    assert 'id="sgu-style"' in html
    assert 'id="sgu-script"' in html
    assert 'data-sgu="skeleton"' in html
    assert 'data-sgu="queryBuilder"' in html
    assert 'data-sgu="hexViewer"' in html
    assert 'data-sgu="micRecorder"' in html
    assert 'window["on_"+cid+"_"+k]' in html
    # Verify node_graph normalized missing x/y and title
    ng_spec = win.find_control("ng_pipe")
    assert ng_spec is not None and "&quot;x&quot;: 24" in ng_spec["text"] and "&quot;title&quot;: &quot;Start&quot;" in ng_spec["text"]

    # ui_call dispatches window.SimpleUI.call(...) when running
    captured: list[str] = []
    win.is_window_running = True
    win.eval_js = lambda code: captured.append(code)  # type: ignore[method-assign]
    win.open_drawer("drw_nav")
    win.close_drawer("drw_nav")
    win.toggle_drawer("drw_nav")
    win.show_backdrop("bd_busy")
    win.hide_backdrop("bd_busy")
    win.start_tour("tr_onboard", 1)
    win.stop_tour("tr_onboard")
    win.set_node_graph_status("ng_pipe", "n1", "running", "10ms")
    assert len(captured) == 8
    assert 'SimpleUI.call("drw_nav","open",[])' in captured[0]
    assert 'SimpleUI.call("ng_pipe","setNodeStatus",["n1", "running", "10ms"])' in captured[-1]


def test_28_mid_tier_controls_and_xss_escaping() -> None:
    win = create_window("Mid Tier Controls", 900, 700, auto_save_state=False)
    win.add_audio_waveform("wave1", 16)
    win.add_browser_view("https://example.com")
    win.add_calendar_view("cal1", "2026-12-18")
    win.add_carousel(["One", "Two <script>bad</script>"])
    win.add_command_palette("cmd1", ["Open", "Save"])
    win.add_date_time_picker("dt1", "2026-12-18T09:00")
    win.add_date_range_picker("dr1", "2026-01-01", "2026-01-31")
    win.add_drop_zone("dz1", "Drop <script>xss</script>")
    win.add_dropdown_menu("dm1", ["Alpha", "Beta"])
    win.add_env_vars("ev1", {"MODE": "test"})
    win.add_filter_chips("fc1", ["All", "Open"], ["All"])
    win.add_hotkey_badge(["Ctrl", "S"])
    win.add_http_request_card("POST", "https://api.example.com/run", 201, "18ms")
    win.add_image_gallery(["img1.png", {"src": "img2.png", "caption": "Pic <2>"}])
    win.add_knob("kn1", 0, 100, 40)
    win.add_masked_input("msk1", "(999) 999-9999")
    win.add_media_player("clip.mp4", "Demo Clip")
    win.add_shortcut_recorder("sr1", "ctrl+k")
    win.add_sidebar("sb1", ["Home", "Settings"])
    win.add_split_pane("sp1", "Left <script>1</script>", "Right")
    win.add_star_rating("star1", 5, 5)
    win.add_feedback_mood("mood1", "🙂 Good")
    win.add_tag_input("tags1", ["gui", "python"])
    win.add_tag_cloud(["rad", "desktop"])
    win.add_timeline("tl1", 150, [{"time": "10:00", "title": "Init", "subtitle": "Ready"}])
    win.add_timeline_item("tl1", "10:05", "Done", "All good")
    win.add_transfer_list("tr1", ["A", "B"], ["C"])
    win.add_user_profile_card({"name": "Ada Lovelace", "handle": "@ada", "bio": "First coder"})
    win.add_accordion_group([{"title": "Q1", "content": "Answer", "expanded": True}])
    win.add_modal("mod1", "Notice", "Hello")

    html = win.generate_html(hosted_mode=True)
    assert "<script>bad</script>" not in html
    assert "<script>xss</script>" not in html
    assert "<script>1</script>" not in html
    assert "Ada Lovelace" in html
    assert "sg-wave-bar" in html
    assert "sg-star-btn" in html


def test_aliases_triggers_control_ref_and_native_window_apis() -> None:
    win = create_window("Triggers & Native", 800, 600, auto_save_state=False)
    clicks: list[object] = []
    changes: list[object] = []
    enters: list[object] = []
    shortcuts: list[str] = []

    with win.flex():
        with win.group_box("Panel"):
            ref_txt = win.add_text_field("User...").id("txt_u").cursor("text")
            ref_chk = win.add_toggle("Active", False).id("chk_a")
            ref_btn = win.add_button("Go").id("btn_go")

    ref_btn.on("click", lambda w, v: clicks.append(v))
    ref_txt.on_change(lambda w, v: changes.append(v)).on_enter(lambda w, v: enters.append(v))
    win.on_shortcut("cmd+k", lambda w, c: shortcuts.append(c))

    ref_btn.trigger_click("ok")
    ref_txt.trigger_change("Alex")
    ref_txt.trigger_enter("submit")
    win.trigger_shortcut("cmd+k")
    assert clicks == ["ok"]
    assert changes == ["Alex"]
    assert enters == ["submit"]
    assert shortcuts == ["meta+k"]

    # Check ControlRef extensions & master-detail / tab-views / filter_table
    assert ref_chk.checked() is False
    ref_chk.set_checked(True)
    assert ref_chk.is_checked() is True
    assert ref_btn.toggle_enabled() is False
    assert ref_btn.is_enabled() is False
    assert ref_btn.toggle_visible() is False
    assert ref_btn.is_visible() is False

    tbl = win.add_table("tbl_items", ["ID", "Name"], [["1", "Alpha"], ["2", "Beta"]])
    win.add_input("txt_detail_id", "")
    win.add_input("txt_detail_name", "")
    tbl.bind_detail(["txt_detail_id", "txt_detail_name"])
    win.trigger_click("tbl_items", "2")
    assert win.get_text("txt_detail_name") == "Beta"
    assert "Alpha" in win.export_table_csv("tbl_items")
    assert json.loads(win.export_table_json("tbl_items"))[1]["Name"] == "Beta"

    tbl.filter_table("Alp")
    assert win.table_row_count("tbl_items") == 1
    win.set_many_texts({"txt_detail_name": "Gamma"})
    assert win.get_text("txt_detail_name") == "Gamma"
    assert win.validate_form({"txt_u": {"required": True}}) == {}

    # Headless native window state mutators
    win.set_bounds(100, 120, 900, 650).set_opacity(0.95).set_vibrancy("hud").set_resizable(False).set_min_size(400, 300).shake_window().add_tray_icon("App")
    assert win.get_bounds() == {"x": 100, "y": 120, "width": 900, "height": 650}
    win.center()
    assert win.get_position()[0] >= 0


def test_new_system_helpers(tmp_path: Path, monkeypatch) -> None:
    monkeypatch.setenv("SIMPLEGUI_STATE_DIR", str(tmp_path))

    app = get_system_appearance()
    assert app["mode"] in ("dark", "light")
    assert isinstance(is_keychain_available(), bool)
    assert isinstance(set_dock_badge(None), bool)

    # Single-instance advisory lock + contention without deleting held lock
    l1 = request_single_instance_lock("parity_test_app")
    assert l1.acquired is True
    l2 = request_single_instance_lock("parity_test_app")
    assert l2.acquired is False
    assert l1.lock_path.exists()
    l1.release()
    l3 = request_single_instance_lock("parity_test_app")
    assert l3.acquired is True
    l3.release()

    # PathWatcher detects file creation cleanly
    watch_dir = tmp_path / "watched"
    watch_dir.mkdir()
    events: list[tuple[str, str]] = []
    w = watch_path(watch_dir, lambda ev, p: events.append((ev, p)), interval_ms=60)
    try:
        (watch_dir / "hello.txt").write_text("hi", encoding="utf-8")
        for _ in range(25):
            if events:
                break
            time.sleep(0.05)
        assert any(ev == "created" and p.endswith("hello.txt") for ev, p in events)
    finally:
        w.stop()


def test_simpleui_pack_wiring_and_upgrades() -> None:
    win = create_window("Pack Wiring", 1000, 720, auto_save_state=False)

    wm = win.watermark("CONFIDENTIAL", "Sensitive Report")
    assert "&quot;watermark&quot;: &quot;CONFIDENTIAL&quot;" in wm.spec["text"]
    assert "&quot;text&quot;: &quot;Sensitive Report&quot;" in wm.spec["text"]

    anc = win.anchor_links(["#overview", "#metrics"])
    assert "&quot;links&quot;: [&quot;#overview&quot;, &quot;#metrics&quot;]" in anc.spec["text"]

    hc = win.hover_card("Profile", content="Hover body")
    assert 'data-sgu="popover"' in hc.spec["text"]
    assert "&quot;trigger&quot;: &quot;hover&quot;" in hc.spec["text"]
    assert "&quot;variant&quot;: &quot;text&quot;" in hc.spec["text"]

    # 2/3-arg and 3-arg with ID for spreadsheet_grid / editable_table
    sg1 = win.spreadsheet_grid(["Name", "Role"], [["Ada", "Lead"]], height=180)
    assert 'data-sgu="spreadsheetGrid"' in sg1.spec["text"]
    assert sg1.spec["height"] == 180

    sg2 = win.editable_table("sg_team", ["ColA", "ColB"], [["x", "y"]])
    assert sg2.control_id == "sg_team"
    assert 'data-sgu="spreadsheetGrid"' in sg2.spec["text"]
    win.grid_add_row("sg_team", ["z", "w"])
    assert win.table_row_count("sg_team") == 2
    win.grid_delete_row("sg_team", 0)
    assert win.table_row_count("sg_team") == 1

    # Both (series, opts) and legacy (id, chart_type, height, series, labels) for multi_series_chart
    msc1 = win.multi_series_chart(
        [{"name": "API", "data": [10, 20]}],
        labels=["T1", "T2"],
        height=160,
    )
    assert 'data-sgu="multiSeriesChart"' in msc1.spec["text"]
    assert "&quot;labels&quot;: [&quot;T1&quot;, &quot;T2&quot;]" in msc1.spec["text"]

    msc2 = win.add_multi_series_chart("msc_legacy", "bar", 200, [{"name": "W", "data": [5, 9]}], ["Q1", "Q2"])
    assert msc2.control_id == "msc_legacy"
    assert 'data-sgu="multiSeriesChart"' in msc2.spec["text"]
    assert "&quot;variant&quot;: &quot;bar&quot;" in msc2.spec["text"]

    html = win.generate_html(hosted_mode=True)
    assert 'data-sgu="spreadsheetGrid"' in html
    assert 'data-sgu="multiSeriesChart"' in html


def test_20_remaining_visual_components() -> None:
    win = create_window("Visual Components", 1100, 800, auto_save_state=False)
    clicked: list[object] = []

    tile = win.add_app_launcher_tile("Launch <script>x</script>", "🚀", "Fast start", lambda w, v: clicked.append(v))
    tile.trigger_click("Launch")
    assert clicked == ["Launch"]

    sw1 = win.add_color_swatch(["#0284c7", "#10b981"], "#10b981")
    sw2 = win.color_swatch("sw_id", ["#ef4444", "#f59e0b"], "#ef4444")
    assert win.get_value(sw2.control_id) == "#ef4444"
    assert "sg-swatch-btn" in sw1.spec["text"]

    win.add_data_table("dt_tbl", ["A", "B"], [["1", "2"]])
    win.add_diff_editor("old line", "new line")
    win.add_display_container("Hero Title", "Sub")

    win.add_fields_row([
        {"label": "Host", "id": "fld_host", "placeholder": "127.0.0.1", "value": "localhost"},
        {"label": "Port", "id": "fld_port", "value": "8080"},
    ])
    assert win.get_value("fld_host") == "localhost"
    assert win.find_control("fld_port") is not None
    win.trigger_change("fld_host", "example.com")
    assert win.get_value("fld_host") == "example.com"

    win.add_grid(3, 10)
    win.add_group_box("Group <script>xss</script>", height=120)
    win.add_key_value_card("kv1", "Metadata", ["Env", "Region"], ["prod", "us-east"])
    win.add_rating_breakdown("rb1", 4.8, 240, [80, 12, 5, 2, 1])
    win.add_resource_monitor("rm1", cpu=42, ram=61, disk=73)
    win.add_scroll_view(height=160)
    win.add_segment_distribution_bar("sdb1", [{"label": "Py", "value": 70}, {"label": "JS", "value": 30}])
    win.add_segmented_progress("sdb2", [{"label": "Done", "value": 100}])
    win.add_spinner(24, "Working...")
    win.add_status_dock()
    tbi = win.add_toolbar_item("Run", "▶", lambda w, v: clicked.append(v))
    tbi.trigger_click("Run")
    assert "Run" in clicked
    win.add_tooltip_box("Hover", "Helpful tip")
    win.add_tree_node("src/", ["main.py", "utils.py"])

    html = win.generate_html(hosted_mode=True)
    assert "<script>x</script>" not in html
    assert "<script>xss</script>" not in html
    assert "window.sgEmit('fld_host','change',this.value)" in html
    assert "4.8" in html and "240 reviews" in html
    assert "sg-dlg-spinner" in html


def test_dialogs_and_window_getters_presets() -> None:
    import threading

    win = create_window("Dialogs & Getters", 900, 640, auto_save_state=False)

    # Headless dialog shortcuts
    assert win.dialogs.success("Saved", "All changes stored").is_confirmed is True
    assert win.dialogs.warning("Careful", "Check config").is_confirmed is True
    assert win.dialogs.question("Proceed?") is True
    assert win.dialogs.confirm_delete("old backup") is True
    assert win.confirm_delete("temp file") is True
    assert len(win.dialogs.queue([{"title": "Step 1"}, {"title": "Step 2"}])) == 2
    assert win.dialogs.is_visible() is False
    assert win.dialogs.file_dialog("open_file") is None

    # Live running dialog visibility tracking, update, close, close_all, bind_ipc, safe_bind
    js_calls: list[str] = []
    win.is_window_running = True
    win.eval_js = lambda code: js_calls.append(code)  # type: ignore[method-assign]
    assert win.dialogs.safe_bind("customFn", lambda *a: None) is True
    win.dialogs.bind_ipc()

    t = threading.Thread(target=lambda: win.dialogs.fire({"title": "Working"}), daemon=True)
    t.start()
    for _ in range(30):
        if win.dialogs.is_visible():
            break
        time.sleep(0.01)
    assert win.dialogs.is_visible() is True
    win.dialogs.update({"title": "Updated Title"})
    assert any("SimpleDialogClient.update" in c for c in js_calls)
    win.dialogs.close_all()
    t.join(timeout=1.0)
    assert win.dialogs.is_visible() is False
    win.dialogs.show_loading("Busy")
    assert win.dialogs.is_visible() is True
    win.dialogs.close()
    assert win.dialogs.is_visible() is False
    win.is_window_running = False

    # Window control/batch/list/state/event/getter/preset parity
    win.row_start()
    inp = win.add_input("txt_a", "hello")
    win.onclick(lambda w, v: None)
    chk = win.add_checkbox("Enable", True).id("chk_b")
    win.onchange(lambda w, v: None)
    win.row_end()

    with win.card_with_title("c1", "Card Title"):
        win.add_list_box(["One", "Two", "Three"], "One").id("lst_1")
    win.set_list_multi_select("lst_1", True)
    win.set_list_selected_indexes("lst_1", [0, 2])
    assert win.get_list_selected_indexes("lst_1") == [0, 2]
    assert win.get_list_selected_texts("lst_1") == ["One", "Three"]
    removed = win.remove_selected_list_items("lst_1")
    assert removed == ["One", "Three"]
    assert win.get_list_items("lst_1") == ["Two"]

    assert win.require_control("txt_a") == "txt_a"
    assert win.control("txt_a").control_id == "txt_a"
    assert win.ref("txt_a").control_id == "txt_a"
    assert win.get_ref("missing") is None
    assert win.get_control_kind("txt_a") == "text_input"
    assert win.get_control_spec("txt_a") is not None
    assert win.get_many_texts(["txt_a"]) == {"txt_a": "hello"}
    assert win.get_many_checked(["chk_b"]) == {"chk_b": True}
    win.batch_disable_controls(["txt_a"])
    assert win.get_many_enabled(["txt_a"]) == {"txt_a": False}
    win.batch_hide_controls(["txt_a"])
    assert win.get_many_visibility(["txt_a"]) == {"txt_a": False}
    win.batch_enable_controls(["txt_a"]).batch_show_controls(["txt_a"])
    win.reset_many(["txt_a", "chk_b"])
    assert win.get_text("txt_a") == ""
    assert win.get_bool("chk_b") is False

    win.set_state_f64("pi", 3.14)
    assert win.get_state_f64("pi") == 3.14
    assert win.get_state_f64_or("missing_f64", 2.5) == 2.5

    win.set_size_preset("hd").set_position_preset("center").set_aspect_ratio(16 / 9)
    assert win.get_width() == 1280 and win.get_height() == 720
    assert win.has_aspect_ratio() is True
    win.reset_aspect_ratio()
    assert win.has_aspect_ratio() is False
    win.make_frameless()
    assert win.is_titlebar_visible() is False
    win.set_level_type("floating")
    assert win.get_window_level() == "floating" and win.get_always_on_top() is True
    win.set_cursor("pointer")
    assert win.get_cursor() == "pointer"
    win.reset_cursor()
    assert win.get_cursor() == "default"
    assert win.get_available_width() > 0


def test_top_level_exports_and_helpers(tmp_path: Path) -> None:
    import py_simplegui as sg

    assert len(sg.UI_DEFAULT_SIZES) == 49
    assert len(sg.PACK_AI_DEV_SIZES) == 7
    assert len(sg.PACK_GRID_VIZ_SIZES) == 7
    assert "SimpleUI" in sg.UI_CLIENT_HTML
    assert "SimpleDialogClient" in sg.DIALOG_CLIENT_HTML
    assert sg.psq("it's") == "it''s"
    assert sg.MAX_HOST_MESSAGE == 8 * 1024 * 1024
    assert len(sg.VLANG_THEME_NAMES) >= 400
    assert len(sg.get_themes()) >= 400
    assert len(sg.list_short_themes()) > 0
    assert sg.get_short_theme_name("apple_dark")
    assert sg.get_fallback_theme_key("cyberpunk")
    assert sg.is_bright_color("#ffffff") is True
    assert sg.is_bright_accent_color("#00ff41") is True
    assert sg.srgb_to_display_p3("#0a84ff").startswith("color(display-p3 ")

    hw = sg.detect_theme_hardware({"cores": 2, "memoryGb": 2, "gpuRenderer": "SwiftShader"})
    assert hw["shouldUseFallbackTheme"] is True
    resolved = sg.resolve_theme_for_hardware("apple_dark", hw)
    assert "hardware" in resolved

    out_file = sg.write_file_atomic(tmp_path / "atomic.txt", "hello")
    assert out_file.read_text(encoding="utf-8") == "hello"
    assert sg.resolve_user_path(out_file) == str(out_file.resolve())
    assert sg.get_app_config_file("demo_app").name == "config.json"
    assert sg.get_app_state_file("demo_app").name == "state.json"
    assert sg.build_open_path_command("/tmp/a.txt", "darwin") == {"command": "open", "args": ["/tmp/a.txt"]}
    assert sg.build_reveal_in_folder_command("/tmp/a.txt", False, "darwin") == {"command": "open", "args": ["-R", "/tmp/a.txt"]}
    assert sg.build_open_in_terminal_command("/tmp", "darwin") == {"command": "open", "args": ["-a", "Terminal", "/tmp"]}
    assert sg.build_notify_command({"title": "Hi", "body": "Done"}, "linux")["command"] == "notify-send"

    src_trash = tmp_path / "junk.txt"
    src_trash.write_text("bye", encoding="utf-8")
    trash_res = sg.move_single_to_xdg_trash(src_trash, tmp_path / "xdg_trash")
    assert Path(trash_res["destPath"]).exists()
    assert Path(trash_res["infoPath"]).exists()

    assert sg.parse_mac_accent_color("4") == "#0a84ff"
    assert sg.parse_windows_dwm_accent("AccentColor    REG_DWORD    0xffd77800") == "#0078d7"
    assert sg.parse_linux_color_scheme("'prefer-dark'") == "dark"

    hub = sg.create_hosted_hub(max_open=2)
    win = sg.create_window("Hosted Export", 600, 400, auto_save_state=False)
    assert "Hosted Export" in sg.hosted_page(win)
    hub.close_all()
