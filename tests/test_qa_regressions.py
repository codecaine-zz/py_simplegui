"""Regression tests for bugs identified during visual and functional QA."""

from __future__ import annotations

import html as html_lib
import json
import re
import urllib.request

from examples.all_components_copy_paste import create_all_components_window
from py_simplegui import create_window
from py_simplegui.host import BrowserHostServer


def _extract_sgu_cfg(html_doc: str, comp_type: str) -> dict:
    pattern = rf'data-sgu="{re.escape(comp_type)}"[^>]*data-cfg="([^"]+)"'
    m = re.search(pattern, html_doc)
    assert m is not None, f"Could not find data-sgu={comp_type!r} in HTML"
    return json.loads(html_lib.unescape(m.group(1)))


def test_nested_tabs_activatetab_scoping() -> None:
    win = create_window("Nested Tabs Test", auto_save_state=False)
    with win.tabs(selected_index=0):
        with win.tab("Outer 1"):
            with win.tabs(selected_index=0):
                with win.tab("Inner A"):
                    win.add_label("A")
                with win.tab("Inner B"):
                    win.add_label("B")
        with win.tab("Outer 2"):
            win.add_label("Second outer tab")

    doc = win.generate_html()
    assert 'el.closest(".sg-tabs") === root' in doc
    assert 'root.querySelectorAll(\'[role="tab"]\')' in doc


def test_progress_wrap_css_does_not_stretch_vertically_in_cards() -> None:
    win = create_window("Progress CSS Test", auto_save_state=False)
    win.add_progress_bar(50).id("prg")
    doc = win.generate_html()
    assert ".sg-progress-wrap { display: flex; align-items: center; gap: 8px; flex: 0 0 auto;" in doc
    assert ".rad-row > .sg-progress-wrap { flex: 1 1 180px; width: auto; }" in doc


def test_toast_accepts_string_icon_second_arg() -> None:
    win = create_window("Toast Test", auto_save_state=False)
    win.is_window_running = True
    captured: list[str] = []
    win.eval_js = lambda code: captured.append(code)  # type: ignore[method-assign]

    win.toast("Saved successfully!", "success")
    win.toast("Timed toast", 1500, "warning")
    win.dialogs.toast("Direct dialog toast", "error")

    assert len(captured) == 3
    p0 = json.loads(captured[0].split("toast(", 1)[1].rsplit(")", 1)[0])
    assert p0["title"] == "Saved successfully!"
    assert p0["icon"] == "success"
    assert p0["timer"] == 2600

    p1 = json.loads(captured[1].split("toast(", 1)[1].rsplit(")", 1)[0])
    assert p1["title"] == "Timed toast"
    assert p1["icon"] == "warning"
    assert p1["timer"] == 1500

    p2 = json.loads(captured[2].split("toast(", 1)[1].rsplit(")", 1)[0])
    assert p2["title"] == "Direct dialog toast"
    assert p2["icon"] == "error"
    assert p2["timer"] == 2600


def test_register_control_wires_event_kwargs_and_strips_callables() -> None:
    win = create_window("Kwarg Events Test", auto_save_state=False)
    seen: list[tuple[str, object]] = []

    ref_txt = win.add_text_input(
        "Name",
        on_change=lambda w, val: seen.append(("change", val)),
        on_enter=lambda w, val: seen.append(("enter", val)),
    )
    ref_pw = win.add_password_input(
        "Secret",
        onChange=lambda w, val: seen.append(("pw_change", val)),
    )
    ref_area = win.add_text_area(
        "Notes",
        on_click=lambda w, val: seen.append(("area_click", val)),
    )

    # No raw callables should remain in spec
    for ref in (ref_txt, ref_pw, ref_area):
        for k in ("on_click", "onClick", "on_change", "onChange", "on_enter", "onEnter"):
            assert k not in ref.spec

    win.trigger_change(ref_txt.control_id, "Alice")
    win.trigger_enter(ref_txt.control_id, "Alice")
    win.trigger_change(ref_pw.control_id, "s3cr3t")
    win.trigger_click(ref_area.control_id, "clicked")

    assert seen == [
        ("change", "Alice"),
        ("enter", "Alice"),
        ("pw_change", "s3cr3t"),
        ("area_click", "clicked"),
    ]


def test_simpleui_widget_option_normalizations() -> None:
    win = create_window("SimpleUI Norm Test", auto_save_state=False)
    win.popover("More Info", content="Quick details popover")
    win.hover_card("Hover Details", content="Appears on hover")
    win.tour([{"target": "#btn", "title": "Deploy", "content": "Click to deploy"}], trigger="Start Tour")
    win.gantt_timeline([{"name": "Design", "start": "2026-12-18", "end": "2026-12-20"}])
    win.mentions(["@alex", {"label": "@jordan", "id": "j"}])

    doc = win.generate_html()

    # Check both popovers normalized content -> text
    popovers = [
        json.loads(html_lib.unescape(m))
        for m in re.findall(r'data-sgu="popover"[^>]*data-cfg="([^"]+)"', doc)
    ]
    assert len(popovers) == 2
    assert popovers[0]["text"] == "Quick details popover"
    assert "content" not in popovers[0]
    assert popovers[1]["text"] == "Appears on hover"
    assert popovers[1]["trigger"] == "hover"

    tour_cfg = _extract_sgu_cfg(doc, "tour")
    assert tour_cfg["steps"][0]["text"] == "Click to deploy"
    assert "content" not in tour_cfg["steps"][0]
    assert tour_cfg["trigger"] == "Start Tour"

    gantt_cfg = _extract_sgu_cfg(doc, "ganttTimeline")
    assert gantt_cfg["tasks"][0]["label"] == "Design"
    assert "name" not in gantt_cfg["tasks"][0]

    mentions_cfg = _extract_sgu_cfg(doc, "mentions")
    assert mentions_cfg["options"][0] == "alex"
    assert mentions_cfg["options"][1]["label"] == "jordan"


def test_markdown_bold_with_ampersand_in_list_and_paragraph() -> None:
    win = create_window("Markdown Test", auto_save_state=False)
    win.add_markdown_view(
        "md_test",
        "### **Title & More**\n- Ready to **copy & paste** with `code`\n\nAlso **fast & clean**.",
    )
    doc = win.generate_html()
    assert "<h3><strong>Title &amp; More</strong></h3>" in doc
    assert "<li>Ready to <strong>copy &amp; paste</strong> with <code>code</code></li>" in doc
    assert "<p>Also <strong>fast &amp; clean</strong>.</p>" in doc
    assert "**copy &amp; paste**" not in doc


def test_image_button_empty_src_and_polish() -> None:
    win = create_window("Polish Test", auto_save_state=False)
    win.add_image_button("", caption="Launch")
    win.add_inline_editable_label("Click to rename")
    win.add_nav_rail(["Home", "Settings"])
    doc = win.generate_html()

    assert '<img src=""' not in doc
    assert '<span>Launch</span>' in doc
    assert ".sg-inline-edit {" in doc
    assert "border: 1px solid var(--card-border);" in doc
    assert "<span>•</span> <span>Home</span>" in doc


def test_host_query_theme_override_does_not_pollute_sse_backlog() -> None:
    win = create_window("Host Theme Leak Test", theme="apple_dark", auto_save_state=False)
    win.add_label("lbl", "Hello")
    server = win.serve(host="127.0.0.1", port=0, open_browser=False, block=False)
    try:
        assert server.session._backlog == []

        with urllib.request.urlopen(f"{server.url}?theme=apple_light", timeout=5) as resp:
            body = resp.read().decode("utf-8")
            assert resp.status == 200
            assert "#f5f5f7" in body  # apple_light background rendered in response

        # Temporary query-string theme must NOT leak into SSE backlog or mutate window.theme
        assert server.session._backlog == []
        assert win.theme == "apple_dark"
    finally:
        server.stop()


def test_all_components_showcase_generates_clean_html() -> None:
    win = create_all_components_window()
    doc = win.generate_html()
    assert len(doc) > 10000
    assert "via.placeholder.com" not in doc
    assert '<img src=""' not in doc
    assert "<strong>copy &amp; paste</strong>" in doc
    assert "**copy &amp; paste**" not in doc
