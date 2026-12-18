"""Tests for form values, reactive state store, two-way binding, persistence filtering, and SCREENSHOT_MODE."""

from __future__ import annotations

import json
from pathlib import Path

from py_simplegui import create_window, get_env_info, home_dir, redact_system_info, should_persist_control


def test_form_values_typed_accessors_and_batch_ops(tmp_path: Path) -> None:
    win = create_window("Form Ops", 800, 600, auto_save_state=False)
    win.add_text_input("Name", "Ada").id("txt_name")
    win.add_stepper(0, 100, 10).id("num_score")
    win.add_switch("Active", False).id("swt_active")

    assert win.get_text("txt_name") == "Ada"
    assert win.get_int("num_score") == 10
    assert win.increment("num_score", 5) == 15
    assert win.toggle_checked("swt_active") is True
    assert win.get_bool("swt_active") is True

    win.set_all({"txt_name": "Alan", "num_score": 42})
    subset = win.get_all(["txt_name", "num_score"])
    assert subset == {"txt_name": "Alan", "num_score": 42}

    out_file = tmp_path / "vals.json"
    win.save_values_to_file(out_file)
    win.clear_form()
    assert win.get_text("txt_name") == ""
    win.load_values_from_file(out_file)
    assert win.get_text("txt_name") == "Alan"


def test_reactive_state_and_two_way_binding() -> None:
    win = create_window("State Test", 700, 500, auto_save_state=False)
    win.add_text_input("User", "Initial").id("txt_user").bind_state("username")

    events: list[str] = []
    win.on_state_change("username", lambda _w, val: events.append(str(val)))

    win.set_state("username", "Grace Hopper")
    assert win.get_text("txt_user") == "Grace Hopper"
    assert events == ["Grace Hopper"]

    # Simulate user typing via IPC
    win._dispatch_ipc("handleControlEventIPC", ["txt_user", "change", "Linus Torvalds"])
    assert win.get_state("username") == "Linus Torvalds"
    assert events[-1] == "Linus Torvalds"


def test_persistence_filtering_and_app_form_state(tmp_path: Path, monkeypatch) -> None:
    monkeypatch.setenv("SIMPLEGUI_STATE_DIR", str(tmp_path))
    win = create_window("My Persistence Studio", 820, 610, theme="nord", auto_save_state=True)
    win.add_form_field("Workspace:", "txt_workspace", "/tmp/demo")
    win.add_form_password("Password:", "txt_password", "super-secret")
    win.add_console("txt_console", 120, lines=["secret runtime log"])
    win.add_button("Run", lambda w: None).id("btn_run")

    assert should_persist_control(win.find_control("txt_workspace")) is True
    assert should_persist_control(win.find_control("txt_password")) is False
    assert should_persist_control(win.find_control("txt_console")) is False
    assert should_persist_control(win.find_control("btn_run")) is False

    saved_path = win.save_app_form_state()
    saved_json = json.loads(saved_path.read_text(encoding="utf-8"))
    assert saved_json["values"]["txt_workspace"] == "/tmp/demo"
    assert "txt_password" not in saved_json["values"]
    assert "txt_console" not in saved_json["values"]

    win2 = create_window("My Persistence Studio", 600, 400, theme="apple_dark", auto_save_state=True)
    win2.add_form_field("Workspace:", "txt_workspace", "")
    assert win2.restore_app_form_state() is True
    assert win2.get_text("txt_workspace") == "/tmp/demo"
    assert win2.theme == "nord"
    assert win2.width == 820


def test_screenshot_mode_redaction(monkeypatch) -> None:
    monkeypatch.setenv("SCREENSHOT_MODE", "1")
    assert home_dir() == "/Users/developer"
    info = get_env_info()
    assert info["username"] == "developer"
    assert info["hostname"] == "studio-workstation"
    assert info["ip"] == "192.168.1.100"

    raw = f"Path={Path.home()}/project IP=10.24.8.19 MAC=AA:BB:CC:DD:EE:FF"
    scrubbed = redact_system_info(raw)
    assert str(Path.home()) not in scrubbed
    assert "10.24.8.19" not in scrubbed
    assert "AA:BB:CC:DD:EE:FF" not in scrubbed
