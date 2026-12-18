"""Tests for threading.Event dialogs, DX helpers, pure utilities, and RAD Designer codegen."""

from __future__ import annotations

import ast
import threading
import time

from py_simplegui import (
    AUTOFORM_PRESETS,
    compile_query_predicate,
    compile_query_sql,
    convert_unit_value,
    create_window,
    describe_cron,
    encode_qr_svg,
    get_next_cron_runs,
)
from py_simplegui.designer import STARTER_TEMPLATES, create_rad_designer, generate_python_code


def test_dialog_sync_worker_resolution_and_callback() -> None:
    win = create_window("Dialog Test", 700, 500, auto_save_state=False)
    win.is_window_running = True
    win._ui_thread_id = threading.get_ident() + 999999  # Simulate main loop on different thread

    captured_evals: list[str] = []
    win.eval_js = lambda code: captured_evals.append(code)  # type: ignore[method-assign]

    result_box: list[object] = []

    def _worker() -> None:
        ans = win.ask("Proceed with build?", "Confirm")
        result_box.append(ans)

    t = threading.Thread(target=_worker, daemon=True)
    t.start()
    for _ in range(40):
        if captured_evals:
            break
        time.sleep(0.01)
    assert captured_evals, "Expected dialog open JS to be evaluated"

    # Extract req_id from SimpleDialogClient.open("dlg_...", ...)
    req_id = captured_evals[0].split('open("', 1)[1].split('"', 1)[0]
    win._dispatch_ipc("handleDialogResultIPC", [req_id, {"isConfirmed": True, "isDenied": False, "isDismissed": False, "value": True}])
    t.join(timeout=2.0)
    assert result_box == [True]


def test_dx_helpers_and_pure_utilities() -> None:
    win = create_window("DX Test", 800, 600, auto_save_state=False)
    submitted: list[dict[str, object]] = []
    refs = win.auto_form(AUTOFORM_PRESETS["server_config"], on_submit=lambda _w, data: submitted.append(data))
    assert "host" in refs and "port" in refs
    win._dispatch_ipc("handleControlEventIPC", [refs["_submit"].control_id, "click", "Submit"])
    assert submitted and submitted[0]["port"] == 8080

    undo = win.enable_undo_redo()
    win._dispatch_ipc("handleControlEventIPC", ["host", "change", "10.0.0.2"])
    assert win.get_text("host") == "10.0.0.2"
    assert undo.undo() is True
    assert win.get_text("host") == "127.0.0.1"
    assert undo.redo() is True
    assert win.get_text("host") == "10.0.0.2"

    pred = compile_query_predicate({"combinator": "and", "rules": [{"field": "status", "op": "eq", "value": "ok"}, {"field": "latency", "op": "lt", "value": 50}]})
    assert pred({"status": "ok", "latency": 20}) is True
    assert pred({"status": "ok", "latency": 80}) is False

    sql_res = compile_query_sql({"combinator": "and", "rules": [{"field": "env", "op": "eq", "value": "prod"}]})
    assert sql_res == {"sql": "env = ?", "params": ["prod"]}

    assert describe_cron("0 9 * * 1-5") == "Weekdays at 09:00"
    runs = get_next_cron_runs("0 * * * *", count=3)
    assert len(runs) == 3

    assert round(convert_unit_value(1, "km", "m"), 3) == 1000.0
    svg = encode_qr_svg("https://example.com")
    assert svg.startswith("<svg") and "</svg>" in svg


def test_rad_designer_codegen_parses_as_valid_python() -> None:
    for name, tpl in STARTER_TEMPLATES.items():
        code = generate_python_code(tpl)
        tree = ast.parse(code)
        assert tree.body, f"Template {name} generated empty AST"

    win = create_rad_designer(theme="apple_dark")
    html = win.generate_html(hosted_mode=True)
    assert "py_simplegui RAD Visual Studio" in html
    assert "preview_canvas" in html
