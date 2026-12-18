"""Tests for fluent control builder, snake_case/camelCase parity, layout contexts, and Modern Web HTML."""

from __future__ import annotations

import re

from py_simplegui import createWindow, create_window


def test_fluent_chaining_and_camel_snake_parity() -> None:
    win = createWindow("Parity Test", 800, 600, {"theme": "nord"})
    btn = (
        win.addButton("Deploy", lambda w: None)
        .id("btn_deploy")
        .width(180)
        .height(42)
        .bg("#0284c7")
        .color("#ffffff")
        .bold()
        .tooltip("Deploy app")
    )
    assert btn.control_id == "btn_deploy"
    assert btn.spec["width"] == 180
    assert btn.spec["height"] == 42
    assert btn.spec["background_color"] == "#0284c7"
    assert btn.spec["is_bold"] is True
    assert win.hasControl("btn_deploy") is True


def test_layout_context_managers_and_modern_web_html() -> None:
    win = create_window("Modern Web Test", 900, 640, theme="apple_dark", auto_save_state=False)
    with win.grid(cols=2, gap=16):
        with win.card("Credentials", "Enter login details"):
            win.add_form_field("User:", "txt_user", "Ada <script>alert(1)</script>")
            win.add_form_switch("Notify:", "swt_notify", "Enabled", True)
        with win.card("Metrics"):
            win.add_table("tbl_metrics", ["ID", "Metric"], [["1", "Latency <10ms"]])

    with win.tabs():
        with win.tab("General"):
            win.add_label("Inside tab 1")
        with win.tab("Advanced"):
            win.add_label("Inside tab 2")

    html_doc = win.generate_html(hosted_mode=True)

    # Modern Web Guidance checks
    assert '<meta name="color-scheme" content="dark light">' in html_doc
    assert "color-scheme: dark;" in html_doc
    assert "overscroll-behavior: contain;" in html_doc
    assert 'role="region"' in html_doc
    assert 'role="tablist"' in html_doc
    assert 'role="tab"' in html_doc
    assert 'role="tabpanel"' in html_doc
    assert 'aria-selected="true"' in html_doc
    # XSS escaping check
    assert "<script>alert(1)</script>" not in html_doc
    assert "&lt;script&gt;alert(1)&lt;/script&gt;" in html_doc


def test_no_duplicate_class_attributes_across_controls() -> None:
    win = create_window("No Duplicate Class", 900, 640, auto_save_state=False)
    win.add_heading("Heading", "Sub")
    win.add_button("Save", lambda w: None, opts={"variant": "info"})
    win.add_text_input("Placeholder", "Val")
    win.add_dropdown(["A", "B"], "A")
    win.add_list_box(["X", "Y"], "X")
    win.add_text_area("Notes", "Hello")
    win.add_switch("Toggle", True)
    win.add_table("tbl_1", ["A", "B"], [["1", "2"]])
    win.add_tabs(["One", "Two"], 0, ["<p>1</p>", "<p>2</p>"])
    win.add_donut_chart("dnt_1", "CPU", 75)
    win.add_gauge("gge_1", "Mem", 60)
    win.add_callout_panel("Info", "Body", "info")
    win.add_code_view("print(1)", "python")
    win.add_status_bar("Ready")

    html_doc = win.generate_html(hosted_mode=True)
    assert re.search(r"<[^>]*\bclass=[^>]*\bclass=", html_doc) is None
    assert 'class="sg-ctrl sg-btn sg-btn--info sg-btn--solid"' in html_doc
    assert 'class="sg-ctrl sg-statusbar"' in html_doc
    assert 'class="sg-ctrl sg-donut-card"' in html_doc
