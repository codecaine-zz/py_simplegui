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
