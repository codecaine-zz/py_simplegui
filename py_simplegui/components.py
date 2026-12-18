"""49 enterprise & extension pack UI components synced from bun_rad_studio."""

from __future__ import annotations

import json
from functools import lru_cache
from pathlib import Path
from typing import Any

ASSETS_DIR = Path(__file__).resolve().parent / "assets"

_STRIP_KEYS = frozenset({
    "width",
    "height",
    "id",
    "onChange",
    "onClick",
    "onEnter",
    "on_change",
    "on_click",
    "on_enter",
    "persist",
})


@lru_cache(maxsize=1)
def get_ui_client_html() -> str:
    """Return the bundled `<style id="sgu-style">` + `<script id="sgu-script">` payload."""
    p = ASSETS_DIR / "ui_components.html"
    return p.read_text(encoding="utf-8") if p.exists() else ""


@lru_cache(maxsize=1)
def get_ui_default_sizes() -> dict[str, list[int]]:
    """Return the default `[width, height]` map for all 49 UI components."""
    p = ASSETS_DIR / "ui_default_sizes.json"
    if not p.exists():
        return {}
    return json.loads(p.read_text(encoding="utf-8"))


def render_ui_component(comp_type: str, cfg: dict[str, Any] | None = None) -> str:
    """Build `<div data-sgu="..." data-cfg="..."></div>` markup for a SimpleUI component."""
    clean: dict[str, Any] = {}
    for k, v in (cfg or {}).items():
        if k in _STRIP_KEYS:
            continue
        if isinstance(v, (bytes, bytearray)):
            clean[k] = list(v)
        else:
            clean[k] = v
    raw_json = json.dumps(clean, ensure_ascii=False, default=str)
    escaped = (
        raw_json.replace("&", "&amp;")
        .replace('"', "&quot;")
        .replace("<", "&lt;")
        .replace(">", "&gt;")
    )
    safe_type = (
        str(comp_type)
        .replace("&", "&amp;")
        .replace('"', "&quot;")
        .replace("<", "&lt;")
        .replace(">", "&gt;")
    )
    return f'<div data-sgu="{safe_type}" data-cfg="{escaped}"></div>'


UI_CLIENT_HTML: str = get_ui_client_html()
UI_DEFAULT_SIZES: dict[str, list[int]] = get_ui_default_sizes()

_AI_DEV_KEYS = (
    "chatThread",
    "promptComposer",
    "logViewer",
    "queryBuilder",
    "nodeGraph",
    "cronBuilder",
    "hexViewer",
)
_GRID_VIZ_KEYS = (
    "spreadsheetGrid",
    "multiSeriesChart",
    "ganttTimeline",
    "qrCode",
    "unitInput",
    "imageCropper",
    "micRecorder",
)

PACK_AI_DEV_SIZES: dict[str, list[int]] = {
    k: list(UI_DEFAULT_SIZES[k]) for k in _AI_DEV_KEYS if k in UI_DEFAULT_SIZES
}
PACK_GRID_VIZ_SIZES: dict[str, list[int]] = {
    k: list(UI_DEFAULT_SIZES[k]) for k in _GRID_VIZ_KEYS if k in UI_DEFAULT_SIZES
}
