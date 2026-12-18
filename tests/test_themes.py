"""Tests for theme loading, FX tokens, semantic contrast palettes, and persistence."""

from __future__ import annotations

import os
from pathlib import Path

from py_simplegui import (
    DEFAULT_FAVORITE_SIMPLEGUI_THEMES,
    SIMPLEGUI_THEMES,
    build_semantic_palette,
    fx_css_vars,
    fx_root_attrs,
    get_saved_theme,
    get_semantic_colors,
    get_theme,
    get_theme_fx,
    get_theme_keys,
    is_fx_theme,
    list_themes,
    register_theme,
    save_theme,
)
from py_simplegui.themes import contrast_ratio


def test_409_themes_loaded() -> None:
    keys = get_theme_keys()
    assert len(keys) == 409
    assert len(list_themes()) == 409
    assert len(DEFAULT_FAVORITE_SIMPLEGUI_THEMES) == 12
    assert "apple_dark" in SIMPLEGUI_THEMES
    assert "cyberpunk_hologram" in SIMPLEGUI_THEMES


def test_fx_theme_tokens_and_attrs() -> None:
    assert is_fx_theme("cyberpunk_hologram") is True
    assert is_fx_theme("apple_dark") is False
    fx = get_theme_fx("cyberpunk_hologram")
    assert fx is not None
    assert "--fx-glow" in fx_css_vars("cyberpunk_hologram")
    attrs = fx_root_attrs("cyberpunk_hologram", "reduced")
    assert attrs["data-fx"] == "reduced"


def test_semantic_contrast_and_custom_theme_registration() -> None:
    sem = get_semantic_colors("apple_dark")
    for kind in ("danger", "warning", "success", "info"):
        assert kind in sem
        assert contrast_ratio(sem[kind]["on"], sem[kind]["solid"]) >= 4.0

    custom = register_theme(
        "test_cobalt_custom",
        {
            "name": "Test Cobalt Custom",
            "background_color": "#0b132b",
            "font_color": "#f0f4f8",
            "accent_color": "#5bc0be",
            "is_dark": True,
        },
    )
    assert custom["is_dark"] is True
    assert get_theme("test_cobalt_custom")["accent_color"] == "#5bc0be"
    pal = build_semantic_palette("#0b132b", "#1c2541", is_dark=True)
    assert "danger" in pal and "success" in pal


def test_theme_persistence_isolated(tmp_path: Path, monkeypatch) -> None:
    monkeypatch.setenv("SIMPLEGUI_CONFIG_DIR", str(tmp_path))
    assert get_saved_theme("apple_dark") == "apple_dark"
    save_theme("nord")
    assert get_saved_theme("apple_dark") == "nord"
    assert (tmp_path / "theme.txt").read_text(encoding="utf-8").strip() == "nord"
