"""File Manager settings validation, sanitization, and atomic JSON persistence.

Ported from `bun_rad_studio/src/features/filemanager/fmSettings.ts`.
"""
from __future__ import annotations

import copy
import datetime as _dt
import json
import math
import os
import re
import secrets
import threading
from pathlib import Path
from typing import Any, Callable, Optional

from .fm_core import FmContext, path_api

_ASSETS_DIR = Path(__file__).resolve().parent.parent / "assets"
_DEFAULTS_CACHE: Optional[dict[str, Any]] = None
_SETTINGS_LOCKS_GUARD = threading.Lock()
_SETTINGS_LOCKS: dict[str, threading.Lock] = {}

MAX_FAVORITES = 100
MAX_FAVORITE_NAME = 60
MAX_FAVORITE_THEMES = 50
MAX_RECENTS = 30
MAX_STUDIO_PRESETS = 50
MAX_PRESET_NAME = 40
MAX_FOLDER_THEMES = 100
MAX_ATMOSPHERE_PRESETS = 50
MAX_LAYER_MODS = 32
MAX_TAGS = 500
MAX_NOTES = 500
MAX_NOTE_LENGTH = 500
MAX_SESSION_TABS = 24
SPLIT_MIN = 20
SPLIT_MAX = 80
TERMINAL_HEIGHT_MIN = 120
TERMINAL_HEIGHT_MAX = 1200
TERMINAL_HEIGHT_DEFAULT = 300

_TOOL_ID_RE = re.compile(r"^[a-z][a-z0-9-]{0,24}$")
_TOOL_LIST_RE = re.compile(r"^[a-z][a-z0-9_-]{0,31}$")
_HEX_RE = re.compile(r"^#[0-9a-fA-F]{6}$")


def _load_defaults_bundle() -> dict[str, Any]:
    global _DEFAULTS_CACHE
    if _DEFAULTS_CACHE is None:
        _DEFAULTS_CACHE = json.loads((_ASSETS_DIR / "fm_settings_defaults.json").read_text("utf-8"))
    return _DEFAULTS_CACHE


def get_default_settings() -> dict[str, Any]:
    return copy.deepcopy(_load_defaults_bundle()["DEFAULT_SETTINGS"])


DEFAULT_SETTINGS: dict[str, Any] = _load_defaults_bundle()["DEFAULT_SETTINGS"]


def _one_of(val: Any, allowed: list[str] | tuple[str, ...], fallback: str) -> str:
    return val if isinstance(val, str) and val in allowed else fallback


def _clamp_num(val: Any, lo: float, hi: float, fallback: float, *, precision: int = 0) -> float | int:
    if isinstance(val, bool) or not isinstance(val, (int, float)) or not math.isfinite(val):
        return fallback
    clamped = min(hi, max(lo, float(val)))
    if precision == 0:
        return int(round(clamped))
    factor = 10 ** precision
    return round(clamped * factor) / factor


def _is_abs_path(val: Any, mod: Any) -> bool:
    return (
        isinstance(val, str)
        and 0 < len(val) < 4096
        and "\0" not in val
        and bool(mod.isabs(val))
    )


def _normalize_atmosphere_spec(spec: Any, valid_ids: set[str]) -> str:
    if not isinstance(spec, str):
        return "none"
    parts = [p.strip() for p in spec.split("+") if p.strip()]
    kept = [p for p in parts if p != "none" and p in valid_ids]
    seen: list[str] = []
    for p in kept:
        if p not in seen:
            seen.append(p)
        if len(seen) >= 4:
            break
    return "+".join(seen) if seen else "none"


def _sanitize_layer_mods(raw: Any, valid_ids: set[str]) -> dict[str, dict[str, Any]]:
    if not isinstance(raw, dict):
        return {}
    out: dict[str, dict[str, Any]] = {}
    for layer_id, val in raw.items():
        if len(out) >= MAX_LAYER_MODS:
            break
        if not layer_id or layer_id == "none" or layer_id not in valid_ids or not isinstance(val, dict):
            continue
        mod: dict[str, Any] = {}
        if not isinstance(val.get("opacity"), bool) and isinstance(val.get("opacity"), (int, float)) and math.isfinite(val["opacity"]):
            mod["opacity"] = int(round(min(150, max(10, val["opacity"]))))
        if not isinstance(val.get("speed"), bool) and isinstance(val.get("speed"), (int, float)) and math.isfinite(val["speed"]):
            mod["speed"] = round(min(3.0, max(0.25, float(val["speed"]))) * 100) / 100
        color = val.get("color")
        if isinstance(color, str) and _HEX_RE.match(color.strip()):
            mod["color"] = color.strip().lower()
        if mod:
            out[layer_id] = mod
    return out


def _sanitize_atmosphere_presets(raw: Any, bundle: dict[str, Any]) -> list[dict[str, Any]]:
    valid_ids = set(bundle["ATMOSPHERE_IDS"])
    out: list[dict[str, Any]] = []
    for item in (raw if isinstance(raw, list) else []):
        if len(out) >= MAX_ATMOSPHERE_PRESETS or not isinstance(item, dict):
            continue
        raw_name = item.get("name")
        name = re.sub(r"[\x00-\x1f\x7f]", " ", raw_name).strip()[:MAX_PRESET_NAME] if isinstance(raw_name, str) else ""
        effect = _normalize_atmosphere_spec(item.get("effect"), valid_ids)
        if not name or effect == "none" or any(p["name"].lower() == name.lower() for p in out):
            continue
        intensity = _clamp_num(item.get("intensity"), 10, 100, DEFAULT_SETTINGS["atmosphereIntensity"])
        tier = _one_of(item.get("tier"), bundle["ATMOSPHERE_TIERS"], DEFAULT_SETTINGS["atmosphereTier"])
        reactive = _one_of(item.get("reactive"), bundle["ATMOSPHERE_REACTIVE_MODES"], DEFAULT_SETTINGS["atmosphereReactive"])
        layer_mods = _sanitize_layer_mods(item.get("layerMods"), valid_ids)
        entry: dict[str, Any] = {
            "name": name,
            "effect": effect,
            "intensity": intensity,
            "tier": tier,
            "reactive": reactive,
        }
        if layer_mods:
            entry["layerMods"] = layer_mods
        out.append(entry)
    return out


def _sanitize_preset_list(raw: Any) -> list[dict[str, Any]]:
    out: list[dict[str, Any]] = []
    for item in (raw if isinstance(raw, list) else []):
        if len(out) >= MAX_STUDIO_PRESETS or not isinstance(item, dict):
            continue
        raw_name = item.get("name")
        name = re.sub(r"[\x00-\x1f\x7f]", " ", raw_name).strip()[:MAX_PRESET_NAME] if isinstance(raw_name, str) else ""
        if not name or any(p["name"].lower() == name.lower() for p in out):
            continue
        raw_opts = item.get("options") if isinstance(item.get("options"), dict) else {}
        opts: dict[str, Any] = {}
        for k, v in list(raw_opts.items())[:60]:
            if not re.match(r"^[a-zA-Z][a-zA-Z0-9]{0,23}$", str(k)):
                continue
            if isinstance(v, bool) or (isinstance(v, (int, float)) and math.isfinite(v)):
                opts[k] = v
            elif isinstance(v, str) and len(v) <= 60 and "\0" not in v:
                opts[k] = v
        out.append({"name": name, "options": opts})
    return out


def _sanitize_shortcuts(raw: Any, valid_actions: set[str]) -> dict[str, list[str]]:
    if not isinstance(raw, dict):
        return {}
    out: dict[str, list[str]] = {}
    for action_id, keys in raw.items():
        if action_id not in valid_actions or not isinstance(keys, list):
            continue
        clean_keys: list[str] = []
        for k in keys[:6]:
            if isinstance(k, str) and 1 <= len(k.strip()) <= 48 and "\0" not in k:
                norm = k.strip()
                if norm not in clean_keys:
                    clean_keys.append(norm)
        out[action_id] = clean_keys
    return out


def _sanitize_session_tabs(raw: Any, mod: Any) -> list[dict[str, Any]]:
    out: list[dict[str, Any]] = []
    for t in (raw if isinstance(raw, list) else []):
        if len(out) >= MAX_SESSION_TABS or not isinstance(t, dict):
            continue
        kind = t.get("kind")
        if kind not in ("folder", "trash"):
            continue
        tab: dict[str, Any] = {"kind": kind}
        if kind == "folder":
            if not _is_abs_path(t.get("path"), mod):
                continue
            tab["path"] = mod.normpath(t["path"])
        if isinstance(t.get("quickFilter"), str) and len(t["quickFilter"]) <= 200:
            tab["quickFilter"] = t["quickFilter"]
        if isinstance(t.get("kindFilter"), str) and len(t["kindFilter"]) <= 40:
            tab["kindFilter"] = t["kindFilter"]
        if not isinstance(t.get("scrollTop"), bool) and isinstance(t.get("scrollTop"), (int, float)) and math.isfinite(t["scrollTop"]):
            tab["scrollTop"] = max(0, int(round(t["scrollTop"])))
        out.append(tab)
    return out


def sanitize_settings(raw: Any, ctx: FmContext) -> dict[str, Any]:
    bundle = _load_defaults_bundle()
    defs = get_default_settings()
    r = raw if isinstance(raw, dict) else {}
    mod = path_api(ctx)
    valid_atmo_ids = set(bundle["ATMOSPHERE_IDS"])

    favorites: list[str] = []
    for f in (r.get("favorites") if isinstance(r.get("favorites"), list) else []):
        if _is_abs_path(f, mod):
            resolved = mod.normpath(f)
            if resolved not in favorites and len(favorites) < MAX_FAVORITES:
                favorites.append(resolved)

    favorite_names: dict[str, str] = {}
    if isinstance(r.get("favoriteNames"), dict):
        for k, v in r["favoriteNames"].items():
            if _is_abs_path(k, mod) and isinstance(v, str):
                kp = mod.normpath(k)
                nm = re.sub(r"[\x00-\x1f\x7f]", " ", v).strip()[:MAX_FAVORITE_NAME]
                if kp in favorites and nm:
                    favorite_names[kp] = nm

    recents: list[dict[str, str]] = []
    for x in (r.get("recents") if isinstance(r.get("recents"), list) else []):
        if not isinstance(x, dict):
            continue
        xp = x.get("path")
        if _is_abs_path(xp, mod) and len(recents) < MAX_RECENTS:
            rp = mod.normpath(xp)
            if not any(item["path"] == rp for item in recents):
                at = x.get("at")
                at_str = at if isinstance(at, str) and len(at) <= 64 else _dt.datetime.fromtimestamp(0, _dt.timezone.utc).isoformat()
                recents.append({"path": rp, "at": at_str})

    favorite_themes: list[str] = []
    raw_fav_themes = r.get("favoriteThemes") if isinstance(r.get("favoriteThemes"), list) else defs["favoriteThemes"]
    for k in raw_fav_themes:
        if isinstance(k, str) and re.match(r"^[a-z0-9_]{1,60}$", k) and k not in favorite_themes and len(favorite_themes) < MAX_FAVORITE_THEMES:
            favorite_themes.append(k)

    def _tool_list(raw_list: Any, limit: int) -> list[str]:
        out: list[str] = []
        for tid in (raw_list if isinstance(raw_list, list) else []):
            if isinstance(tid, str) and _TOOL_LIST_RE.match(tid) and tid not in out and len(out) < limit:
                out.append(tid)
        return out

    columns = []
    for c in (r.get("columns") if isinstance(r.get("columns"), list) else []):
        if c in bundle["EXTRA_COLUMNS"] and c not in columns:
            columns.append(c)

    tags: dict[str, str] = {}
    if isinstance(r.get("tags"), dict):
        for k, v in r["tags"].items():
            if len(tags) >= MAX_TAGS:
                break
            if _is_abs_path(k, mod) and v in bundle["TAG_COLORS"]:
                tags[mod.normpath(k)] = v

    notes: dict[str, str] = {}
    if isinstance(r.get("notes"), dict):
        for k, v in r["notes"].items():
            if len(notes) >= MAX_NOTES:
                break
            if _is_abs_path(k, mod) and isinstance(v, str):
                cleaned = re.sub(r"[\x00-\x08\x0b\x0c\x0e-\x1f\x7f]", "", v).strip()[:MAX_NOTE_LENGTH]
                if cleaned:
                    notes[mod.normpath(k)] = cleaned

    folder_themes: dict[str, str] = {}
    if isinstance(r.get("folderThemes"), dict):
        for k, v in r["folderThemes"].items():
            if len(folder_themes) >= MAX_FOLDER_THEMES:
                break
            if _is_abs_path(k, mod) and isinstance(v, str) and re.match(r"^(custom:[a-f0-9]+|[a-z0-9_]{1,60})$", v):
                folder_themes[mod.normpath(k)] = v

    palette_str = r.get("palette") if isinstance(r.get("palette"), str) and re.match(r"^(custom:[a-f0-9]+|[a-z0-9_]{0,60})$", r.get("palette", "")) else ""

    def _pal(key: str) -> str:
        val = r.get(key)
        return val if isinstance(val, str) and re.match(r"^(custom:[a-f0-9]+|[a-z0-9_]{0,60})$", val) else ""

    raw_serve = r.get("serveOptions") if isinstance(r.get("serveOptions"), dict) else {}
    serve_opts = {
        "kind": _one_of(raw_serve.get("kind"), ("auto", "static", "php"), defs["serveOptions"]["kind"]),
        "liveReload": raw_serve["liveReload"] if isinstance(raw_serve.get("liveReload"), bool) else defs["serveOptions"]["liveReload"],
        "openBrowser": raw_serve["openBrowser"] if isinstance(raw_serve.get("openBrowser"), bool) else defs["serveOptions"]["openBrowser"],
    }

    raw_studio_presets = r.get("studioPresets") if isinstance(r.get("studioPresets"), dict) else {}
    studio_presets = {
        "image": _sanitize_preset_list(raw_studio_presets.get("image")),
        "media": _sanitize_preset_list(raw_studio_presets.get("media")),
    }

    session_tabs = _sanitize_session_tabs(r.get("sessionTabs"), mod)
    raw_idx = _clamp_num(r.get("activeTabIndex"), 0, max(0, len(session_tabs) - 1), 0)

    def _bool(k: str) -> bool:
        return r[k] if isinstance(r.get(k), bool) else bool(defs[k])

    return {
        "favorites": favorites,
        "favoriteNames": favorite_names,
        "recents": recents,
        "recentsEnabled": _bool("recentsEnabled"),
        "view": _one_of(r.get("view"), ("details", "list", "icons"), defs["view"]),
        "sortBy": _one_of(r.get("sortBy"), ("name", "modified", "size", "type"), defs["sortBy"]),
        "sortDir": _one_of(r.get("sortDir"), ("asc", "desc"), defs["sortDir"]),
        "foldersFirst": _bool("foldersFirst"),
        "showHidden": _bool("showHidden"),
        "showInfoPanel": _bool("showInfoPanel"),
        "theme": _one_of(r.get("theme"), ("auto", "light", "dark"), defs["theme"]),
        "palette": palette_str,
        "themeFxOff": _bool("themeFxOff"),
        "folderFxOnly": _bool("folderFxOnly"),
        "preferredLightPalette": _pal("preferredLightPalette"),
        "preferredDarkPalette": _pal("preferredDarkPalette"),
        "solarScheduleEnabled": _bool("solarScheduleEnabled"),
        "solarDawnPalette": _pal("solarDawnPalette"),
        "solarDayPalette": _pal("solarDayPalette"),
        "solarDuskPalette": _pal("solarDuskPalette"),
        "solarNightPalette": _pal("solarNightPalette"),
        "folderThemes": folder_themes,
        "favoriteThemes": favorite_themes,
        "atmosphere": _normalize_atmosphere_spec(r.get("atmosphere"), valid_atmo_ids),
        "atmosphereIntensity": _clamp_num(r.get("atmosphereIntensity"), 10, 100, defs["atmosphereIntensity"]),
        "atmosphereTier": _one_of(r.get("atmosphereTier"), bundle["ATMOSPHERE_TIERS"], defs["atmosphereTier"]),
        "platformProfile": _one_of(r.get("platformProfile"), bundle["PLATFORM_PROFILES"], defs["platformProfile"]),
        "atmosphereReactive": _one_of(r.get("atmosphereReactive"), bundle["ATMOSPHERE_REACTIVE_MODES"], defs["atmosphereReactive"]),
        "atmospherePresets": _sanitize_atmosphere_presets(r.get("atmospherePresets"), bundle),
        "atmosphereLayerMods": _sanitize_layer_mods(r.get("atmosphereLayerMods"), valid_atmo_ids),
        "ambientPlaylistEnabled": _bool("ambientPlaylistEnabled"),
        "ambientPlaylistIntervalMin": _clamp_num(r.get("ambientPlaylistIntervalMin"), 1, 240, defs["ambientPlaylistIntervalMin"]),
        "ambientPlaylistTarget": _one_of(r.get("ambientPlaylistTarget"), bundle["AMBIENT_PLAYLIST_TARGETS"], defs["ambientPlaylistTarget"]),
        "ambientPlaylistPool": _one_of(r.get("ambientPlaylistPool"), bundle["AMBIENT_PLAYLIST_POOLS"], defs["ambientPlaylistPool"]),
        "themeFontProfile": _one_of(r.get("themeFontProfile"), bundle["THEME_FONT_PROFILES"], defs["themeFontProfile"]),
        "themeCornerProfile": _one_of(r.get("themeCornerProfile"), bundle["THEME_CORNER_PROFILES"], defs["themeCornerProfile"]),
        "themeIconGlow": _one_of(r.get("themeIconGlow"), bundle["THEME_ICON_GLOWS"], defs["themeIconGlow"]),
        "themeIconAnimation": _one_of(r.get("themeIconAnimation"), bundle["THEME_ICON_ANIMATIONS"], defs["themeIconAnimation"]),
        "uiElementFx": _one_of(r.get("uiElementFx"), bundle["UI_ELEMENT_FX_MODES"], defs["uiElementFx"]),
        "iconPackStyle": _one_of(r.get("iconPackStyle"), bundle["ICON_PACK_STYLES"], defs["iconPackStyle"]),
        "screenFilter": _one_of(r.get("screenFilter"), bundle["SCREEN_FILTER_MODES"], defs["screenFilter"]),
        "iconFinishMode": _one_of(r.get("iconFinishMode"), bundle["ICON_FINISH_MODES"], defs["iconFinishMode"]),
        "workspaceStageMode": _one_of(r.get("workspaceStageMode"), bundle["WORKSPACE_STAGE_MODE_IDS"], defs["workspaceStageMode"]),
        "uiSoundProfile": _one_of(r.get("uiSoundProfile"), bundle["UI_SOUND_PROFILE_IDS"], defs["uiSoundProfile"]),
        "cursorTrailMode": _one_of(r.get("cursorTrailMode"), bundle["CURSOR_TRAIL_MODE_IDS"], defs["cursorTrailMode"]),
        "folderSpringMode": _one_of(r.get("folderSpringMode"), bundle["FOLDER_SPRING_MODE_IDS"], defs["folderSpringMode"]),
        "desktopWallpaperScene": _one_of(r.get("desktopWallpaperScene"), bundle["DESKTOP_WALLPAPER_SCENE_IDS"], defs["desktopWallpaperScene"]),
        "dualPaneFocusMode": _one_of(r.get("dualPaneFocusMode"), bundle["DUAL_PANE_FOCUS_MODE_IDS"], defs["dualPaneFocusMode"]),
        "chameleonFolderMode": _one_of(r.get("chameleonFolderMode"), bundle["CHAMELEON_FOLDER_MODE_IDS"], defs["chameleonFolderMode"]),
        "zeroWattGovernorMode": _one_of(r.get("zeroWattGovernorMode"), bundle["ZERO_WATT_GOVERNOR_MODE_IDS"], defs["zeroWattGovernorMode"]),
        "colorTempMode": _one_of(r.get("colorTempMode"), bundle["COLOR_TEMP_MODE_IDS"], defs["colorTempMode"]),
        "colorVisionMode": _one_of(r.get("colorVisionMode"), bundle["COLOR_VISION_MODE_IDS"], defs["colorVisionMode"]),
        "themeShowMode": _one_of(r.get("themeShowMode"), bundle["THEME_SHOW_MODES"], defs["themeShowMode"]),
        "themeShowChannel": _one_of(r.get("themeShowChannel"), bundle["THEME_SHOW_CHANNELS"], defs["themeShowChannel"]),
        "themeShowIntervalSec": _clamp_num(r.get("themeShowIntervalSec"), 5, 600, defs["themeShowIntervalSec"]),
        "themeShowIdleMinutes": _clamp_num(r.get("themeShowIdleMinutes"), 0, 120, defs["themeShowIdleMinutes"]),
        "themeShowTransition": _one_of(r.get("themeShowTransition"), bundle["THEME_SHOW_TRANSITIONS"], defs["themeShowTransition"]),
        "themeShowExitOnMove": _bool("themeShowExitOnMove"),
        "themeShowClock": _bool("themeShowClock"),
        "themeShowBoostTier": _one_of(r.get("themeShowBoostTier"), bundle["THEME_SHOW_BOOST_TIERS"], defs["themeShowBoostTier"]),
        "textSize": _clamp_num(r.get("textSize"), 75, 160, defs["textSize"]),
        "lastPath": mod.normpath(r["lastPath"]) if _is_abs_path(r.get("lastPath"), mod) else "",
        "seenWelcome": _bool("seenWelcome"),
        "terminalFollow": _bool("terminalFollow"),
        "terminalOpen": _bool("terminalOpen"),
        "terminalExpanded": _bool("terminalExpanded"),
        "terminalHeight": _clamp_num(r.get("terminalHeight"), TERMINAL_HEIGHT_MIN, TERMINAL_HEIGHT_MAX, TERMINAL_HEIGHT_DEFAULT),
        "terminalPath": mod.normpath(r["terminalPath"]) if _is_abs_path(r.get("terminalPath"), mod) else "",
        "workspace": _one_of(r.get("workspace"), bundle["WORKSPACES"], defs["workspace"]),
        "startWith": _one_of(r.get("startWith"), ("files", "home", "last"), defs["startWith"]),
        "splitSide": _one_of(r.get("splitSide"), ("right", "bottom"), defs["splitSide"]),
        "splitSize": _clamp_num(r.get("splitSize"), SPLIT_MIN, SPLIT_MAX, defs["splitSize"]),
        "sidebarCollapsed": _bool("sidebarCollapsed"),
        "focusMode": _bool("focusMode"),
        "activeTool": r["activeTool"] if isinstance(r.get("activeTool"), str) and _TOOL_ID_RE.match(r["activeTool"]) else "",
        "splitTool": r["splitTool"] if isinstance(r.get("splitTool"), str) and _TOOL_ID_RE.match(r["splitTool"]) else "",
        "favoriteTools": _tool_list(r.get("favoriteTools"), 24),
        "recentTools": _tool_list(r.get("recentTools"), 8),
        "dualPath": mod.normpath(r["dualPath"]) if _is_abs_path(r.get("dualPath"), mod) else "",
        "typeWarnings": _bool("typeWarnings"),
        "backspaceDeletes": _bool("backspaceDeletes"),
        "shortcutsCantClose": _bool("shortcutsCantClose"),
        "editor": _one_of(r.get("editor"), ("default", "vscode", "subl", "webstorm", "idea"), defs["editor"]),
        "serveOptions": serve_opts,
        "deleteTo": _one_of(r.get("deleteTo"), ("bin", "graveyard"), defs["deleteTo"]),
        "dbShortcut": _one_of(r.get("dbShortcut"), ("window", "browser"), defs["dbShortcut"]),
        "textOpensIn": _one_of(r.get("textOpensIn"), ("builtin", "editor", "system"), defs["textOpensIn"]),
        "mediaOpensIn": _one_of(r.get("mediaOpensIn"), ("manager", "system"), defs["mediaOpensIn"]),
        "shortcuts": _sanitize_shortcuts(r.get("shortcuts"), set(bundle["SHORTCUT_ACTION_IDS"])),
        "studioPresets": studio_presets,
        "columns": columns,
        "groupBy": _one_of(r.get("groupBy"), bundle["GROUP_BY_MODES"], defs["groupBy"]),
        "rowDensity": _one_of(r.get("rowDensity"), bundle["ROW_DENSITIES"], defs["rowDensity"]),
        "tags": tags,
        "notes": notes,
        "treeExpanded": _bool("treeExpanded"),
        "phononVoice": r["phononVoice"].strip() if isinstance(r.get("phononVoice"), str) and re.match(r"^[A-Za-z0-9 _-]{1,48}$", r["phononVoice"].strip()) else defs["phononVoice"],
        "phononFormat": _one_of(r.get("phononFormat"), bundle["PHONON_AUDIO_FORMATS"], defs["phononFormat"]),
        "phononSpeed": _clamp_num(r.get("phononSpeed"), 0.5, 2.5, defs["phononSpeed"], precision=2),
        "phononCleanText": _bool("phononCleanText"),
        "phononPauseMs": _clamp_num(r.get("phononPauseMs"), 0, 2000, defs["phononPauseMs"]),
        "phononPitch": round(_clamp_num(r.get("phononPitch"), -6, 6, defs["phononPitch"], precision=1) * 2) / 2,
        "phononSyncOffsetMs": _clamp_num(r.get("phononSyncOffsetMs"), -300, 300, defs["phononSyncOffsetMs"]),
        "phononMasterPreset": _one_of(r.get("phononMasterPreset"), bundle["PHONON_MASTER_PRESET_SETTINGS"], defs["phononMasterPreset"]),
        "sessionTabs": session_tabs,
        "activeTabIndex": raw_idx,
    }


def _settings_file(ctx: FmContext) -> str:
    return os.path.join(ctx.data_dir, "file_manager.json")


def _lock_for(path: str) -> threading.Lock:
    with _SETTINGS_LOCKS_GUARD:
        lock = _SETTINGS_LOCKS.get(path)
        if lock is None:
            lock = threading.Lock()
            _SETTINGS_LOCKS[path] = lock
        return lock


def _read_raw(ctx: FmContext) -> dict[str, Any]:
    try:
        raw = json.loads(Path(_settings_file(ctx)).read_text("utf-8"))
        if isinstance(raw, dict) and raw.get("backspaceDeletes") is False and raw.get("backspaceGoesUp") is not True:
            raw.pop("backspaceDeletes", None)
        return sanitize_settings(raw, ctx)
    except Exception:
        return sanitize_settings({}, ctx)


def load_settings(ctx: FmContext) -> dict[str, Any]:
    with _lock_for(_settings_file(ctx)):
        return _read_raw(ctx)


def update_settings(
    ctx: FmContext,
    change: dict[str, Any] | Callable[[dict[str, Any]], Optional[dict[str, Any]]],
) -> dict[str, Any]:
    target = _settings_file(ctx)
    with _lock_for(target):
        current = _read_raw(ctx)
        patch = change(current) if callable(change) else change
        if patch is None:
            return current
        if not isinstance(patch, dict):
            patch = {}
        merged = {**current}
        for k in DEFAULT_SETTINGS:
            if k in patch:
                merged[k] = patch[k]
        nxt = sanitize_settings(merged, ctx)
        os.makedirs(ctx.data_dir, exist_ok=True)
        tmp = f"{target}.{os.getpid()}.{secrets.token_hex(4)}.tmp"
        stored = {**nxt, "backspaceGoesUp": True} if nxt["backspaceDeletes"] is False else nxt
        try:
            fd = os.open(tmp, os.O_WRONLY | os.O_CREAT | os.O_EXCL, 0o600)
            try:
                os.write(fd, json.dumps(stored, indent=2).encode("utf-8"))
            finally:
                os.close(fd)
            os.chmod(tmp, 0o600)
            os.replace(tmp, target)
        except Exception:
            try:
                os.unlink(tmp)
            except OSError:
                pass
            raise
        return nxt


def add_recent(ctx: FmContext, path: str) -> dict[str, Any]:
    mod = path_api(ctx)
    resolved = mod.normpath(path)
    def _mut(cur: dict[str, Any]) -> Optional[dict[str, Any]]:
        if not cur.get("recentsEnabled", True):
            return None
        now = _dt.datetime.now(_dt.timezone.utc).isoformat().replace("+00:00", "Z")
        items = [{"path": resolved, "at": now}, *[r for r in cur["recents"] if r["path"] != resolved]]
        return {"recents": items[:MAX_RECENTS]}
    return update_settings(ctx, _mut)


def remove_recent(ctx: FmContext, path: str) -> dict[str, Any]:
    resolved = path_api(ctx).normpath(path)
    return update_settings(ctx, lambda cur: {"recents": [r for r in cur["recents"] if r["path"] != resolved]})


def clear_recents(ctx: FmContext) -> dict[str, Any]:
    return update_settings(ctx, {"recents": []})


def prune_recents(ctx: FmContext) -> dict[str, Any]:
    removed = 0
    def _mut(cur: dict[str, Any]) -> Optional[dict[str, Any]]:
        nonlocal removed
        kept = []
        for item in cur["recents"]:
            try:
                if os.path.isfile(item["path"]):
                    kept.append(item)
            except OSError:
                pass
        removed = len(cur["recents"]) - len(kept)
        return {"recents": kept} if removed > 0 else None
    settings = update_settings(ctx, _mut)
    return {"settings": settings, "removed": removed}
