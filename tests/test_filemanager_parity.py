"""Parity tests verifying all 492 API_OPERATIONS, paths, settings, themes, and window planning."""
from __future__ import annotations

import json
from pathlib import Path

from py_simplegui.filemanager import API_OPERATIONS, API_OPERATIONS_MAP, create_context
from py_simplegui.filemanager.fm_paths import (
    FmError,
    classify,
    parse_typed_path,
    protected_reason,
    unique_name,
    validate_name,
)
from py_simplegui.filemanager.fm_settings import DEFAULT_SETTINGS, load_settings, update_settings
from py_simplegui.filemanager.fm_window import plan_window, read_window_prefs, reduce_report, write_window_prefs


def test_all_492_operations_registered():
    manifest = json.loads(
        (Path(__file__).resolve().parent.parent / "py_simplegui" / "assets" / "fm_operations_manifest.json").read_text("utf-8")
    )
    expected = set(manifest["operations"])
    assert len(expected) == 492
    assert expected == set(API_OPERATIONS)
    assert all(callable(API_OPERATIONS_MAP[k]) for k in expected)


def test_places_and_props_shapes(tmp_path):
    home = tmp_path / "home"
    home.mkdir(parents=True)
    ctx = create_context(home=str(home), data_dir=str(tmp_path / "data"))
    pl = API_OPERATIONS_MAP["places"](ctx, {})
    assert "trash" in pl and "count" in pl["trash"]
    assert "settings" in pl and "cliUtilsDir" in pl
    pr = API_OPERATIONS_MAP["props"](ctx, {"paths": [str(home)]})
    assert "properties" in pr and pr["properties"]["isDir"] is True


def test_paths_protection_and_classify():
    assert validate_name("report.txt", "darwin") is None
    assert validate_name("bad/name", "darwin") is not None
    assert validate_name("CON.txt", "win32") is not None
    assert unique_name("a.txt", lambda n: n in {"a.txt", "a (2).txt"}) == "a (3).txt"
    assert unique_name("a.txt", lambda n: n == "a.txt", style="copy") == "a copy.txt"

    home = "/tmp/demo_user"
    assert protected_reason("/bin", home=home, platform="darwin") is not None
    assert protected_reason(home, home=home, platform="darwin") is not None
    assert protected_reason(f"{home}/Downloads", home=home, platform="darwin") is not None
    assert protected_reason(f"{home}/Downloads/test.txt", home=home, platform="darwin") is None

    assert parse_typed_path("~/Docs", f"{home}/Projects", home, "darwin") == f"{home}/Docs"
    assert parse_typed_path('"file:///tmp/demo%20dir/f.txt"', home, home, "darwin") == "/tmp/demo dir/f.txt"

    assert classify("app.py", False).kind == "code"
    assert classify("app.py", False).preview == "text"
    assert classify("photo.png", False).preview == "image"
    assert classify("installer.pkg", False).program is True


def test_settings_and_window_prefs(tmp_path):
    ctx = create_context(home=str(tmp_path / "home"), data_dir=str(tmp_path / "data"))
    s0 = load_settings(ctx)
    assert s0["view"] == DEFAULT_SETTINGS["view"]
    s1 = update_settings(ctx, {"view": "icons", "palette": "abyss", "textSize": 115})
    assert s1["view"] == "icons"
    assert s1["palette"] == "abyss"
    assert s1["textSize"] == 115

    # Window planner
    prefs0 = read_window_prefs(ctx.data_dir)
    assert prefs0["mode"] == "fill"
    screens = [{"x": 0, "y": 0, "width": 1920, "height": 1080, "work": {"x": 0, "y": 25, "width": 1920, "height": 1055}}]
    p = plan_window(prefs0, screens)
    assert p["reason"] == "default"
    assert p["mode"] == "maximize"

    rep = reduce_report(prefs0, {
        "x": 100, "y": 120, "width": 1100, "height": 700,
        "maximized": False, "fullscreen": False, "screenWidth": 1920, "screenHeight": 1080, "dpr": 2,
    })
    assert rep["save"] is True
    write_window_prefs(ctx.data_dir, rep["prefs"])
    p2 = plan_window(read_window_prefs(ctx.data_dir), screens)
    assert p2["reason"] == "saved"
    assert p2["width"] == 1100


def test_themes_list_get_custom_roundtrip(tmp_path):
    ctx = create_context(home=str(tmp_path / "home"), data_dir=str(tmp_path / "data"))
    listing = API_OPERATIONS_MAP["themes/list"](ctx, {})
    assert len(listing["themes"]) >= 338
    first_key = listing["themes"][0]["key"]
    got = API_OPERATIONS_MAP["themes/get"](ctx, {"key": first_key})
    assert "theme" in got and "vars" in got["theme"]
    assert "source" in got and "colors" in got["source"]

    saved = API_OPERATIONS_MAP["themes/custom/save"](ctx, {
        "theme": {
            "name": "Cobalt Lab",
            "dark": True,
            "base": "Abyss",
            "colors": {"background": "#0a1020", "text": "#e2e8f0", "accent": "#38bdf8"},
        }
    })
    tid = saved["id"]
    assert tid.startswith("custom:")
    exported = API_OPERATIONS_MAP["themes/custom/export"](ctx, {"id": tid})
    assert exported["shareCode"].startswith("CCFM-THEME-v1:")
    imported = API_OPERATIONS_MAP["themes/custom/import"](ctx, {"text": exported["shareCode"]})
    assert imported["count"] == 1
