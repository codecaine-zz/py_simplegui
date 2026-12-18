"""File Manager color themes, OKLab contrast solver, custom theme store, share codes, and FX hardware resolver.

Ported from `bun_rad_studio/src/features/filemanager/fmThemes.ts` and `fmThemeStore.ts`.
"""
from __future__ import annotations

import base64
import json
import math
import os
import re
import secrets
import threading
import zlib
from pathlib import Path
from typing import Any, Optional

from .fm_core import FmContext, assert_creatable, absolute_path, atomic_write_bytes, safe_save_text
from .fm_paths import FmError

_ASSETS_DIR = Path(__file__).resolve().parent.parent / "assets"
_THEMES_DATA: Optional[dict[str, Any]] = None
_LOCK = threading.Lock()

MAX_CUSTOM_THEMES = 50
MAX_THEME_NAME = 40
MAX_IMPORT_BYTES = 20_000
MAX_PACK_IMPORT_BYTES = 200_000
EXPORT_FORMAT = "bun-rad-studio-file-manager-theme"
EXPORT_PACK_FORMAT = "bun-rad-studio-file-manager-theme-pack"

REQUIRED_COLOURS = ("background", "text", "accent")
OPTIONAL_COLOURS = ("secondary", "card", "border", "danger", "warning", "success", "info")
COLOUR_KEYS = REQUIRED_COLOURS + OPTIONAL_COLOURS

_HEX_RE = re.compile(r"^#[0-9a-f]{6}$", re.IGNORECASE)
_SHORT_HEX_RE = re.compile(r"^#([0-9a-f])([0-9a-f])([0-9a-f])$", re.IGNORECASE)


def _load_themes_bundle() -> dict[str, Any]:
    global _THEMES_DATA
    if _THEMES_DATA is None:
        raw = json.loads((_ASSETS_DIR / "fm_themes.json").read_text("utf-8"))
        by_key_summary = {s["key"]: s for s in raw["summaries"]}
        _THEMES_DATA = {
            **raw,
            "byKeySummary": by_key_summary,
        }
    return _THEMES_DATA


# ---------------------------------------------------------------------------
# Color & OKLab math for custom theme previews / drafts
# ---------------------------------------------------------------------------

def _parse_hex(c: str, fallback: tuple[int, int, int] = (15, 23, 42)) -> tuple[int, int, int]:
    if not isinstance(c, str):
        return fallback
    s = c.strip()
    m3 = _SHORT_HEX_RE.match(s)
    if m3:
        s = "#" + "".join(ch * 2 for ch in m3.groups())
    if _HEX_RE.match(s):
        return (int(s[1:3], 16), int(s[3:5], 16), int(s[5:7], 16))
    return fallback


def _to_hex(rgb: tuple[int, int, int]) -> str:
    r, g, b = (max(0, min(255, int(round(v)))) for v in rgb)
    return f"#{r:02x}{g:02x}{b:02x}"


def _srgb_to_lin(u: float) -> float:
    return u / 12.92 if u <= 0.04045 else ((u + 0.055) / 1.055) ** 2.4


def _lin_to_srgb(u: float) -> float:
    u = max(0.0, min(1.0, u))
    return 12.92 * u if u <= 0.0031308 else 1.055 * (u ** (1.0 / 2.4)) - 0.055


def _rel_lum(hex_str: str) -> float:
    r, g, b = _parse_hex(hex_str)
    return 0.2126 * _srgb_to_lin(r / 255.0) + 0.7152 * _srgb_to_lin(g / 255.0) + 0.0722 * _srgb_to_lin(b / 255.0)


def _contrast_ratio(fg: str, bg: str) -> float:
    l1, l2 = _rel_lum(fg), _rel_lum(bg)
    hi, lo = max(l1, l2), min(l1, l2)
    return (hi + 0.05) / (lo + 0.05)


def _cbrt(x: float) -> float:
    return math.copysign(abs(x) ** (1.0 / 3.0), x)


def _rgb_to_oklab(rgb: tuple[int, int, int]) -> tuple[float, float, float]:
    r, g, b = (_srgb_to_lin(c / 255.0) for c in rgb)
    l = _cbrt(0.4122214708 * r + 0.5363325363 * g + 0.0514459929 * b)
    m = _cbrt(0.2119034982 * r + 0.6806995451 * g + 0.1073969566 * b)
    s = _cbrt(0.0883024619 * r + 0.2817188376 * g + 0.6299787005 * b)
    return (
        0.2104542553 * l + 0.793617785 * m - 0.0040720468 * s,
        1.9779984951 * l - 2.428592205 * m + 0.4505937099 * s,
        0.0259040371 * l + 0.7827717662 * m - 0.808675766 * s,
    )


def _oklab_to_rgb(lab: tuple[float, float, float]) -> tuple[int, int, int]:
    L, a, b = lab
    l_ = L + 0.3963377774 * a + 0.2158037573 * b
    m_ = L - 0.1055613458 * a - 0.0638541728 * b
    s_ = L - 0.0894841775 * a - 1.291485548 * b
    l = l_ ** 3
    m = m_ ** 3
    s = s_ ** 3
    r = +4.0767416621 * l - 3.3077115913 * m + 0.2309699292 * s
    g = -1.2684380046 * l + 2.6097574011 * m - 0.3413193965 * s
    bl = -0.0041960863 * l - 0.7034186147 * m + 1.707614701 * s
    return (
        int(round(_lin_to_srgb(r) * 255)),
        int(round(_lin_to_srgb(g) * 255)),
        int(round(_lin_to_srgb(bl) * 255)),
    )


def _mix_oklab(a: tuple[int, int, int], b: tuple[int, int, int], t: float) -> tuple[int, int, int]:
    if t <= 0:
        return a
    if t >= 1:
        return b
    la, lb = _rgb_to_oklab(a), _rgb_to_oklab(b)
    return _oklab_to_rgb((la[0] + (lb[0] - la[0]) * t, la[1] + (lb[1] - la[1]) * t, la[2] + (lb[2] - la[2]) * t))


def _over(base_hex: str, top_hex: str, t: float) -> str:
    return _to_hex(_mix_oklab(_parse_hex(base_hex), _parse_hex(top_hex), t))


def _nudge_rgb(hex_str: str, delta: int) -> str:
    r, g, b = _parse_hex(hex_str)
    return _to_hex((r + delta, g + delta, b + delta))


def _readable(color: str, surfaces: list[str], min_ratio: float) -> str:
    rgb = _parse_hex(color)
    start = _to_hex(rgb)
    if all(_contrast_ratio(start, s) >= min_ratio for s in surfaces):
        return start
    min_w = min(_contrast_ratio("#ffffff", s) for s in surfaces)
    min_b = min(_contrast_ratio("#000000", s) for s in surfaces)
    goal = (255, 255, 255) if min_w >= min_b else (0, 0, 0)
    lo, hi = 0.0, 1.0
    best = _to_hex(goal)
    for _ in range(18):
        mid = (lo + hi) / 2.0
        cand = _to_hex(_mix_oklab(rgb, goal, mid))
        if all(_contrast_ratio(cand, s) >= min_ratio for s in surfaces):
            best = cand
            hi = mid
        else:
            lo = mid
    return best


def _readable_pref(color: str, surfaces: list[str], pref: float, floor: float) -> str:
    best = _readable(color, surfaces, pref)
    if all(_contrast_ratio(best, s) >= floor for s in surfaces):
        return best
    return _readable(color, surfaces, floor)


def _srgb_to_p3(hex_str: str, boost: float = 0.14) -> str:
    r, g, b = _parse_hex(hex_str)
    rf, gf, bf = r / 255.0, g / 255.0, b / 255.0
    mean = (rf + gf + bf) / 3.0
    rf = max(0.0, min(1.0, mean + (rf - mean) * (1.0 + boost)))
    gf = max(0.0, min(1.0, mean + (gf - mean) * (1.0 + boost)))
    bf = max(0.0, min(1.0, mean + (bf - mean) * (1.0 + boost)))
    return f"color(display-p3 {rf:.4f} {gf:.4f} {bf:.4f})"


def _grade(ratio: float) -> str:
    if ratio >= 7.0:
        return "AAA"
    if ratio >= 4.5:
        return "AA"
    return "AA Large"


def _compute_theme_vars(draft: dict[str, Any]) -> dict[str, Any]:
    colors = draft.get("colors", {})
    dark = bool(draft.get("dark", True))
    bg_raw = _to_hex(_parse_hex(colors.get("background", "#0f172a")))
    fg_raw = _to_hex(_parse_hex(colors.get("text", "#f8fafc" if dark else "#0f172a")))
    panel_raw = _to_hex(_parse_hex(colors["card"])) if colors.get("card") else _over(bg_raw, fg_raw, 0.06 if dark else 0.04)
    raw_accent = _to_hex(_parse_hex(colors.get("accent", "#38bdf8")))
    sec_raw = _to_hex(_parse_hex(colors["secondary"])) if colors.get("secondary") else raw_accent

    bg = bg_raw
    panel = panel_raw
    matched = False
    if (
        max(_contrast_ratio("#ffffff", bg), _contrast_ratio("#000000", bg)) < 4.5
        or max(_contrast_ratio("#ffffff", panel), _contrast_ratio("#000000", panel)) < 4.5
    ):
        bg = panel
        matched = True

    bg2 = _over(bg, "#ffffff" if dark else "#000000", 0.032 if dark else 0.025)
    bg3 = _over(bg2, "#ffffff" if dark else "#000000", 0.04 if dark else 0.03)
    surface_elevated = _over(panel, "#ffffff", 0.055 if dark else 0.45)
    if not dark and surface_elevated == panel and panel != "#ffffff":
        surface_elevated = "#ffffff"
    surface_sunken = _over(bg if dark else bg2, "#000000", 0.25 if dark else 0.025)
    if surface_sunken == bg:
        surface_sunken = _nudge_rgb(bg, -6)

    base_surfaces = [bg, bg2, bg3, panel, surface_elevated, surface_sunken]
    text = _readable_pref(fg_raw, base_surfaces, 7.0, 4.5)
    hover = _over(panel, text, 0.1 if dark else 0.085)
    if hover == panel:
        hover = _nudge_rgb(panel, 8 if dark else -8)

    border = (
        _to_hex(_parse_hex(colors["border"]))
        if colors.get("border") and _contrast_ratio(colors["border"], panel) >= 1.12
        else _over(panel, text, 0.15 if dark else 0.16)
    )
    border_subtle = _over(panel, border, 0.55)
    border_strong = _over(border, text, 0.26 if dark else 0.28)

    accent = _readable(raw_accent, [bg, bg2, panel], 4.5)
    accent_text = "#ffffff" if _contrast_ratio("#ffffff", accent) >= _contrast_ratio("#000000", accent) else "#000000"
    accent_soft = _over(panel, accent, 0.2 if dark else 0.13)
    focus_ring = _readable(accent, [bg, panel], 3.0)
    selected = _over(bg, accent, 0.28 if dark else 0.24)
    selected_text = _readable_pref(text, [selected], 7.0, 4.5)
    muted = _readable_pref(_over(text, panel, 0.34 if dark else 0.36), base_surfaces + [hover], 5.0, 4.5)
    scrollbar_thumb = _over(panel, muted, 0.48)

    danger_solid = colors.get("danger") or ("#fb7185" if dark else "#dc2626")
    warn_solid = colors.get("warning") or ("#fbbf24" if dark else "#d97706")
    ok_solid = colors.get("success") or ("#34d399" if dark else "#15803d")
    info_solid = colors.get("info") or ("#60a5fa" if dark else "#0284c7")

    alpha = 0.17 if dark else 0.13
    danger_bg = _over(bg, danger_solid, alpha + 0.05)
    danger = _readable(danger_solid, [bg, panel, hover, danger_bg], 4.5)
    danger_text = _readable(danger_solid, [danger_bg], 4.5)
    warn_bg = _over(bg, warn_solid, alpha + 0.05)
    warn = _readable(warn_solid, [bg, panel, hover, warn_bg], 4.5)
    warn_text = _readable(warn_solid, [warn_bg], 4.5)
    ok_bg = _over(bg, ok_solid, alpha + 0.04)
    ok = _readable(ok_solid, [bg, panel, hover, ok_bg], 4.5)
    ok_text = _readable(ok_solid, [ok_bg], 4.5)
    info_bg = _over(bg, info_solid, alpha + 0.04)
    info = _readable(info_solid, [bg, panel, hover, info_bg], 4.5)
    info_text = _readable(info_solid, [info_bg], 4.5)

    toast_bg = text
    toast_text = _readable(bg, [toast_bg], 4.5)
    toast_action = _readable(accent, [toast_bg], 4.5)
    toast_good = _readable(ok_solid, [toast_bg], 3.0)
    toast_bad = _readable(danger_solid, [toast_bg], 3.0)

    folder_base = _over(accent, sec_raw, 0.22)
    folder_color = _over(folder_base, "#ffffff", 0.08 if dark else 0.12)
    folder_tab = _over(folder_base, "#000000", 0.22 if dark else 0.16)
    fr, fg_c, fb = _parse_hex(folder_color)
    folder_glow = f"rgba({fr}, {fg_c}, {fb}, {0.28 if dark else 0.2})"

    vars_map = {
        "bg": bg,
        "bg2": bg2,
        "bg3": bg3,
        "card": panel,
        "panel": panel,
        "surface-elevated": surface_elevated,
        "surface-sunken": surface_sunken,
        "text": text,
        "muted": muted,
        "border": border,
        "border-subtle": border_subtle,
        "border-strong": border_strong,
        "accent": accent,
        "accent-p3": _srgb_to_p3(accent, 0.14),
        "accent-text": accent_text,
        "accent-soft": accent_soft,
        "focus-ring": focus_ring,
        "scrollbar-thumb": scrollbar_thumb,
        "selected": selected,
        "selected-text": selected_text,
        "hover": hover,
        "danger": danger,
        "danger-bg": danger_bg,
        "danger-text": danger_text,
        "ok": ok,
        "ok-bg": ok_bg,
        "ok-text": ok_text,
        "warn": warn,
        "warning": warn,
        "warn-bg": warn_bg,
        "warn-text": warn_text,
        "info": info,
        "info-bg": info_bg,
        "info-text": info_text,
        "folder-color": folder_color,
        "folder-tab": folder_tab,
        "folder-glow": folder_glow,
        "toast-bg": toast_bg,
        "toast-text": toast_text,
        "toast-action": toast_action,
        "toast-good": toast_good,
        "toast-bad": toast_bad,
        "good": ok,
        "shadow": "0 10px 30px rgba(0, 0, 0, 0.62)" if dark else "0 10px 28px rgba(15, 23, 42, 0.16)",
    }

    fx = draft.get("fx") if isinstance(draft.get("fx"), dict) else None
    if fx and isinstance(fx.get("customVars"), dict):
        for k, v in fx["customVars"].items():
            if isinstance(k, str) and re.match(r"^[a-z][a-z0-9-]{0,40}$", k) and isinstance(v, str) and len(v) <= 80:
                clean_v = re.sub(r"[;{}<>\r\n]|url\(|expression\(", "", v, flags=re.IGNORECASE).strip()
                if clean_v:
                    vars_map[k] = clean_v

    pairs = [
        ("text-bg", "Body text", text, bg),
        ("text-panel", "Panel text", text, panel),
        ("muted-bg", "Muted text", muted, bg),
        ("accent-bg", "Accent", accent, bg),
        ("selected", "Selected text", selected_text, selected),
    ]
    contrast = [
        {
            "pair": p_id,
            "label": lbl,
            "fg": f_c,
            "bg": b_c,
            "ratio": round(_contrast_ratio(f_c, b_c), 2),
            "grade": _grade(_contrast_ratio(f_c, b_c)),
        }
        for p_id, lbl, f_c, b_c in pairs
    ]
    notes: list[str] = []
    if matched:
        notes.append("The window color was matched to the cards, because no text color reads well on both.")

    out: dict[str, Any] = {
        "scheme": "dark" if dark else "light",
        "notes": notes,
        "contrast": contrast,
        "vars": vars_map,
    }
    if fx:
        pr, pg, pb = _parse_hex(panel)
        safe_custom_css = ""
        if isinstance(fx.get("customCss"), str) and fx["customCss"].strip():
            safe_custom_css = re.sub(
                r"</\s*style|@import\b|expression\s*\(|javascript\s*:|behavior\s*:|-moz-binding\s*:",
                "/* blocked */",
                fx["customCss"][:8000],
                flags=re.IGNORECASE,
            )
        out["effects"] = {
            "css": f"--fx-glass-bg: rgba({pr}, {pg}, {pb}, 0.85); --fx-glass-alpha: 0.85;",
            "attrs": {
                "data-fx-mode": str(fx.get("mode", "solid")),
                "data-fx-radius": str(fx.get("radius", "soft")),
                "data-fx-glow": str(fx.get("glow", "none")),
                "data-fx-border": str(fx.get("border", "flat")),
            },
            **({"customCss": safe_custom_css} if safe_custom_css.strip() else {}),
        }
    return out


# ---------------------------------------------------------------------------
# Custom Themes Persistence & Share Codes
# ---------------------------------------------------------------------------

def _clean_text(s: str) -> str:
    return re.sub(r"\s+", " ", re.sub(r"[\u0000-\u001f\u007f-\u009f\u202a-\u202e\u2066-\u2069]", " ", s)).strip()


def _expand_hex(v: Any) -> Any:
    if not isinstance(v, str):
        return v
    m = _SHORT_HEX_RE.match(v.strip())
    return ("#" + "".join(c * 2 for c in m.groups())).lower() if m else v


def _migrate_theme_input(inp: Any) -> Any:
    if not isinstance(inp, dict):
        return inp
    raw_colors = dict(inp.get("colors")) if isinstance(inp.get("colors"), dict) else {}
    legacy_map = [
        ("background_color", "background"),
        ("font_color", "text"),
        ("accent_color", "accent"),
        ("secondary_accent", "secondary"),
        ("card_background", "card"),
        ("card_border", "border"),
    ]
    for src, dst in legacy_map:
        if dst not in raw_colors and isinstance(inp.get(src), str):
            raw_colors[dst] = inp[src]
    if isinstance(inp.get("semantic"), dict):
        for k in ("danger", "warning", "success", "info"):
            if k not in raw_colors and isinstance(inp["semantic"].get(k), str):
                raw_colors[k] = inp["semantic"][k]
    for k in list(raw_colors):
        raw_colors[k] = _expand_hex(raw_colors[k])
    return {
        **inp,
        "dark": inp["dark"] if isinstance(inp.get("dark"), bool) else (inp.get("is_dark") is True),
        "colors": raw_colors,
    }


def validate_draft(raw_input: Any) -> dict[str, Any]:
    if not isinstance(raw_input, dict):
        raise FmError("BAD_REQUEST", "That theme isn't in a form this app understands.")
    name = _clean_text(raw_input["name"]) if isinstance(raw_input.get("name"), str) else ""
    if not name:
        raise FmError("BAD_REQUEST", "Give the theme a name.")
    if len(name) > MAX_THEME_NAME:
        raise FmError("BAD_REQUEST", f"Keep the name to {MAX_THEME_NAME} letters or fewer.")
    raw_c = raw_input.get("colors") if isinstance(raw_input.get("colors"), dict) else {}
    colors: dict[str, str] = {}
    for key in COLOUR_KEYS:
        val = raw_c.get(key)
        if val is None or val == "":
            if key in REQUIRED_COLOURS:
                raise FmError("BAD_REQUEST", f"Choose a {key} color.")
            continue
        if not isinstance(val, str) or not _HEX_RE.match(val.strip()):
            raise FmError("BAD_REQUEST", f"The {key} color must look like #1a2b3c.")
        colors[key] = val.strip().lower()
    draft: dict[str, Any] = {
        "name": name,
        "dark": raw_input.get("dark") is True,
        "base": _clean_text(raw_input["base"])[:MAX_THEME_NAME] if isinstance(raw_input.get("base"), str) else "",
        "colors": colors,
    }
    if isinstance(raw_input.get("fx"), dict):
        draft["fx"] = raw_input["fx"]
    return draft


def _custom_file(ctx: FmContext) -> str:
    return os.path.join(ctx.data_dir, "file_manager_themes.json")


def load_custom_themes(ctx: FmContext) -> list[dict[str, Any]]:
    try:
        raw = json.loads(Path(_custom_file(ctx)).read_text("utf-8"))
        items = raw.get("themes") if isinstance(raw, dict) else raw
        if not isinstance(items, list):
            return []
        out = []
        for it in items:
            if isinstance(it, dict) and isinstance(it.get("id"), str) and it["id"].startswith("custom:"):
                try:
                    draft = validate_draft(it)
                    out.append({"id": it["id"], **draft})
                except FmError:
                    pass
        return out[:MAX_CUSTOM_THEMES]
    except Exception:
        return []


def _write_custom_themes(ctx: FmContext, items: list[dict[str, Any]]) -> None:
    os.makedirs(ctx.data_dir, exist_ok=True)
    atomic_write_bytes(_custom_file(ctx), json.dumps({"version": 1, "themes": items}, indent=2).encode("utf-8"), mode=0o600)


def _custom_summary(t: dict[str, Any]) -> dict[str, Any]:
    computed = _compute_theme_vars(t)
    v = computed["vars"]
    fx = t.get("fx") or {}
    return {
        "key": t["id"],
        "name": t["name"],
        "description": f"Based on {t['base']}" if t.get("base") else "Your custom theme",
        "dark": t["dark"],
        "group": "My themes",
        "swatch": [v["bg"], v["panel"], v["accent"], v["text"]],
        "preview": {
            "bg": v["bg"], "bg2": v["bg2"], "bg3": v["bg3"], "panel": v["panel"],
            "accent": v["accent"], "text": v["text"], "muted": v["muted"], "border": v["border"],
            "selected": v["selected"], "selectedText": v["selected-text"],
            "folderColor": v["folder-color"], "folderTab": v["folder-tab"], "folderGlow": v["folder-glow"],
            "radius": fx.get("radius", "soft"), "glow": fx.get("glow", "none"),
            "glowColor": fx.get("glowColor", v["accent"]), "borderStyle": fx.get("border", "flat"),
        },
        "hasEffects": bool(fx),
        "tier": fx.get("tier", "low"),
        "hardwareTier": fx.get("hardwareTier", "low"),
        "motion": fx.get("motion", "none"),
        "backdropStyle": fx.get("backdropStyle", "solid"),
    }


def _encode_share(prefix: str, payload: Any) -> str:
    raw = zlib.compress(json.dumps(payload, separators=(",", ":")).encode("utf-8"))
    b64 = base64.urlsafe_b64encode(raw).decode("ascii").rstrip("=")
    return f"{prefix}{b64}"


def _decompress_bounded(raw: bytes, wbits: int, limit: int = MAX_PACK_IMPORT_BYTES) -> bytes:
    dec = zlib.decompressobj(wbits)
    out = dec.decompress(raw, limit + 1)
    if len(out) > limit or dec.unconsumed_tail:
        raise FmError("TOO_BIG", "Share code expands past maximum size limit.")
    out += dec.flush()
    if len(out) > limit:
        raise FmError("TOO_BIG", "Share code expands past maximum size limit.")
    return out


def _decode_share(prefix: str, text: str) -> Any:
    token = text.strip()[len(prefix) :].strip()
    if len(token) > MAX_PACK_IMPORT_BYTES:
        raise FmError("TOO_BIG", "Share code is too large.")
    pad = "=" * ((4 - len(token) % 4) % 4)
    raw = base64.urlsafe_b64decode(token + pad)
    try:
        return json.loads(_decompress_bounded(raw, zlib.MAX_WBITS).decode("utf-8"))
    except zlib.error:
        return json.loads(_decompress_bounded(raw, -zlib.MAX_WBITS).decode("utf-8"))


def _export_theme_text(draft: dict[str, Any]) -> str:
    return json.dumps({"format": EXPORT_FORMAT, "version": 1, "theme": draft}, indent=2)


def _export_theme_css(
    name: str,
    scheme: str,
    vars_map: dict[str, str],
    fx_css: Optional[str] = None,
    custom_css: Optional[str] = None,
    share_code: Optional[str] = None,
) -> str:
    lines = [
        f"/* Codecaine File Manager Theme: {name} ({scheme}) */",
        f"/* Share code: {share_code} */" if share_code else "",
        ":root {",
        f"  color-scheme: {scheme};",
        *[f"  --{k}: {v};" for k, v in vars_map.items()],
        "}",
    ]
    out = "\n".join([l for l in lines if l])
    if fx_css:
        out += f"\n/* FX Variables: {fx_css} */"
    if custom_css:
        out += f"\n{custom_css}"
    return out + "\n"


def _resolve_theme(ctx: FmContext, key: Any) -> Optional[dict[str, Any]]:
    if not isinstance(key, str) or not key:
        return None
    bundle = _load_themes_bundle()
    if key in bundle["resolved"]:
        colours = bundle["resolved"][key]
        src = bundle.get("sources", {}).get(key)
        if not src:
            v = colours["vars"]
            src = {
                "dark": bool(colours.get("dark")),
                "colors": {
                    "background": v["bg"],
                    "text": v["text"],
                    "accent": v["accent"],
                    "secondary": v.get("folder-color", v["accent"]),
                    "card": v["panel"],
                    "border": v["border"],
                    "danger": v["danger"],
                    "warning": v["warn"],
                    "success": v["ok"],
                    "info": v["info"],
                },
            }
        return {"colours": colours, "source": src, "draft": None}
    if key.startswith("custom:"):
        with _LOCK:
            for item in load_custom_themes(ctx):
                if item["id"] == key:
                    comp = _compute_theme_vars(item)
                    summary = _custom_summary(item)
                    colours = {**summary, **comp}
                    src = {"dark": item["dark"], "colors": dict(item["colors"]), **({"fx": item["fx"]} if "fx" in item else {})}
                    return {"colours": colours, "source": src, "draft": item}
    return None


def _resolve_shareable_draft(ctx: FmContext, key: Any) -> Optional[dict[str, Any]]:
    r = _resolve_theme(ctx, key)
    if not r:
        return None
    if r["draft"]:
        return {k: v for k, v in r["draft"].items() if k != "id"}
    c = r["colours"]
    return {
        "name": c["name"],
        "dark": bool(c.get("dark")),
        "base": c["name"],
        "colors": r["source"]["colors"],
        **({"fx": r["source"]["fx"]} if r["source"].get("fx") else {}),
    }


def _parse_single_import(text: Any) -> dict[str, Any]:
    if not isinstance(text, str) or not text.strip():
        raise FmError("BAD_REQUEST", "Paste a theme code or JSON first.")
    if len(text.encode("utf-8")) > MAX_IMPORT_BYTES:
        raise FmError("BAD_REQUEST", "That shared theme text is too large.")
    s = text.strip()
    if s.startswith("CCFM-THEME-v1:"):
        try:
            obj = _decode_share("CCFM-THEME-v1:", s)
        except Exception as exc:
            raise FmError("BAD_REQUEST", "That CCFM-THEME share code isn't valid.") from exc
    else:
        try:
            obj = json.loads(s)
        except Exception as exc:
            raise FmError("BAD_REQUEST", "That shared theme isn't valid JSON.") from exc
    raw_theme = obj.get("theme") if isinstance(obj, dict) and isinstance(obj.get("theme"), dict) else obj
    return validate_draft(_migrate_theme_input(raw_theme))


def _parse_pack_import(text: Any) -> list[dict[str, Any]]:
    if not isinstance(text, str) or not text.strip():
        raise FmError("BAD_REQUEST", "Paste a theme pack code or JSON first.")
    if len(text.encode("utf-8")) > MAX_PACK_IMPORT_BYTES:
        raise FmError("BAD_REQUEST", "That theme pack is too large.")
    s = text.strip()
    if s.startswith("CCFM-PACK-v1:"):
        obj = _decode_share("CCFM-PACK-v1:", s)
    elif s.startswith("CCFM-THEME-v1:"):
        return [_parse_single_import(s)]
    else:
        obj = json.loads(s)
    items = obj.get("themes") if isinstance(obj, dict) and isinstance(obj.get("themes"), list) else (obj if isinstance(obj, list) else [obj])
    drafts = []
    for it in items:
        raw_t = it.get("theme") if isinstance(it, dict) and isinstance(it.get("theme"), dict) else it
        drafts.append(validate_draft(_migrate_theme_input(raw_t)))
    return drafts


def _op_themes_list(ctx: FmContext, _b: dict[str, Any]) -> dict[str, Any]:
    bundle = _load_themes_bundle()
    with _LOCK:
        customs = [_custom_summary(t) for t in load_custom_themes(ctx)]
    return {"themes": [*customs, *bundle["summaries"]]}


def _op_themes_get(ctx: FmContext, b: dict[str, Any]) -> dict[str, Any]:
    r = _resolve_theme(ctx, b.get("key"))
    if not r:
        raise FmError("NOT_FOUND", "That theme isn't available.")
    d = r["draft"]
    return {
        "theme": r["colours"],
        "source": r["source"],
        "custom": {"id": d["id"], "name": d["name"], "base": d["base"]} if d else None,
    }


def _op_themes_resolve_hardware(ctx: FmContext, b: dict[str, Any]) -> dict[str, Any]:
    bundle = _load_themes_bundle()
    key = b.get("key")
    if not isinstance(key, str) or not key:
        raise FmError("NOT_FOUND", "That theme isn't available.")
    hw = b.get("hardware") if isinstance(b.get("hardware"), dict) else {}
    revert = b.get("revertToFallbackTheme", True) is not False
    is_low = hw.get("prefersReducedMotion") is True or hw.get("tier") == "low"
    fallback_key = bundle.get("fxFallbackThemes", {}).get(key)
    used_key = fallback_key if (revert and is_low and fallback_key and fallback_key in bundle["resolved"]) else key
    r = _resolve_theme(ctx, used_key) or _resolve_theme(ctx, key)
    if not r:
        raise FmError("NOT_FOUND", "That theme isn't available.")
    return {
        "theme": r["colours"],
        "requestedKey": key,
        "resolvedKey": used_key,
        "reverted": used_key != key,
        "hardware": hw,
    }


def _op_themes_preview(_ctx: FmContext, b: dict[str, Any]) -> dict[str, Any]:
    raw = b["theme"] if "theme" in b else b
    draft = validate_draft(_migrate_theme_input(raw))
    c = _compute_theme_vars(draft)
    return {"theme": {"key": "preview", "name": draft["name"], "dark": draft["dark"], **c}}


def _op_themes_custom_save(ctx: FmContext, b: dict[str, Any]) -> dict[str, Any]:
    raw = b["theme"] if "theme" in b else b
    draft = validate_draft(_migrate_theme_input(raw))
    req_id = b.get("id")
    with _LOCK:
        items = load_custom_themes(ctx)
        if isinstance(req_id, str) and req_id.startswith("custom:"):
            updated = False
            for idx, cur in enumerate(items):
                if cur["id"] == req_id:
                    items[idx] = {"id": req_id, **draft}
                    saved = items[idx]
                    updated = True
                    break
            if not updated:
                if len(items) >= MAX_CUSTOM_THEMES:
                    raise FmError("TOO_MANY", f"You can keep up to {MAX_CUSTOM_THEMES} custom themes.")
                saved = {"id": req_id, **draft}
                items.insert(0, saved)
        else:
            if len(items) >= MAX_CUSTOM_THEMES:
                raise FmError("TOO_MANY", f"You can keep up to {MAX_CUSTOM_THEMES} custom themes.")
            saved = {"id": f"custom:{secrets.token_hex(6)}", **draft}
            items.insert(0, saved)
        _write_custom_themes(ctx, items)
    return {"id": saved["id"], "name": saved["name"], "theme": _custom_summary(saved)}


def _op_themes_custom_delete(ctx: FmContext, b: dict[str, Any]) -> dict[str, Any]:
    tid = b.get("id")
    with _LOCK:
        items = [t for t in load_custom_themes(ctx) if t["id"] != tid]
        _write_custom_themes(ctx, items)
    return {}


def _op_themes_custom_export(ctx: FmContext, b: dict[str, Any]) -> dict[str, Any]:
    if isinstance(b.get("theme"), dict):
        draft = validate_draft(_migrate_theme_input(b["theme"]))
    else:
        draft = _resolve_shareable_draft(ctx, b.get("id") or b.get("key"))
        if not draft:
            raise FmError("NOT_FOUND", "That theme isn't available.")
    return {
        "text": _export_theme_text(draft),
        "shareCode": _encode_share("CCFM-THEME-v1:", {"format": EXPORT_FORMAT, "version": 1, "theme": draft}),
        "name": draft["name"],
        "theme": draft,
    }


def _op_themes_custom_export_css(ctx: FmContext, b: dict[str, Any]) -> dict[str, Any]:
    if isinstance(b.get("theme"), dict):
        draft = validate_draft(_migrate_theme_input(b["theme"]))
        c = _compute_theme_vars(draft)
        fx = c.get("effects") or {}
        return {
            "css": _export_theme_css(
                draft["name"], c["scheme"], c["vars"], fx.get("css"), fx.get("customCss"),
                _encode_share("CCFM-THEME-v1:", {"format": EXPORT_FORMAT, "version": 1, "theme": draft}),
            )
        }
    target_key = b.get("key") or b.get("id")
    if target_key in ("", "standard", None):
        target_key = "tahoe_studio_3d"
    r = _resolve_theme(ctx, target_key)
    if not r:
        raise FmError("NOT_FOUND", "That theme isn't available.")
    draft = _resolve_shareable_draft(ctx, target_key)
    c = r["colours"]
    fx = c.get("effects") or {}
    return {
        "css": _export_theme_css(
            c["name"], c["scheme"], c["vars"], fx.get("css"), fx.get("customCss"),
            _encode_share("CCFM-THEME-v1:", {"format": EXPORT_FORMAT, "version": 1, "theme": draft}) if draft else None,
        )
    }


def _op_themes_custom_export_pack(ctx: FmContext, b: dict[str, Any]) -> dict[str, Any]:
    drafts: list[dict[str, Any]] = []
    if isinstance(b.get("keys"), list) and b["keys"]:
        for k in b["keys"][:50]:
            d = _resolve_shareable_draft(ctx, k)
            if d:
                drafts.append(d)
    else:
        for item in load_custom_themes(ctx):
            drafts.append({k: v for k, v in item.items() if k != "id"})
    payload = {"format": EXPORT_PACK_FORMAT, "version": 1, "themes": drafts}
    return {
        "text": json.dumps(payload, indent=2),
        "shareCode": _encode_share("CCFM-PACK-v1:", payload),
        "count": len(drafts),
    }


def _op_themes_custom_save_file(ctx: FmContext, b: dict[str, Any]) -> dict[str, Any]:
    content = b.get("content")
    if not isinstance(content, str) or not content.strip():
        raise FmError("BAD_REQUEST", "Nothing to save.")
    target = safe_save_text(ctx, b.get("path"), content, mode=0o644)
    return {"path": target, "bytes": len(content.encode("utf-8"))}


def _op_themes_custom_read_file(ctx: FmContext, b: dict[str, Any]) -> dict[str, Any]:
    target = absolute_path(ctx, b.get("path"))
    st = os.stat(target)
    if st.st_size > MAX_PACK_IMPORT_BYTES:
        raise FmError("TOO_BIG", "That theme file is too large.")
    return {"path": target, "text": Path(target).read_text("utf-8")}


def _op_themes_custom_inspect_pack(ctx: FmContext, b: dict[str, Any]) -> dict[str, Any]:
    drafts = _parse_pack_import(b.get("text"))
    existing = {t["name"].lower() for t in load_custom_themes(ctx)}
    return {
        "count": len(drafts),
        "items": [
            {
                "name": d["name"],
                "dark": d["dark"],
                "base": d["base"],
                "duplicate": d["name"].lower() in existing,
                "colors": d["colors"],
            }
            for d in drafts
        ],
    }


def _save_imported_drafts(ctx: FmContext, drafts: list[dict[str, Any]], strategy: str = "skip") -> dict[str, Any]:
    imported = []
    skipped = []
    overwritten = []
    with _LOCK:
        items = load_custom_themes(ctx)
        for d in drafts:
            existing_idx = next((i for i, cur in enumerate(items) if cur["name"].lower() == d["name"].lower()), None)
            if existing_idx is not None:
                if strategy == "skip":
                    skipped.append(d["name"])
                    continue
                if strategy == "overwrite":
                    items[existing_idx] = {"id": items[existing_idx]["id"], **d}
                    overwritten.append(_custom_summary(items[existing_idx]))
                    continue
            if len(items) >= MAX_CUSTOM_THEMES:
                skipped.append(d["name"])
                continue
            saved = {"id": f"custom:{secrets.token_hex(6)}", **d}
            items.insert(0, saved)
            imported.append(_custom_summary(saved))
        _write_custom_themes(ctx, items)
    return {
        "imported": imported,
        "overwritten": overwritten,
        "skipped": skipped,
        "count": len(imported) + len(overwritten),
    }


def _op_themes_custom_import_pack(ctx: FmContext, b: dict[str, Any]) -> dict[str, Any]:
    drafts = _parse_pack_import(b.get("text"))
    strategy = b.get("conflictStrategy") if b.get("conflictStrategy") in ("skip", "overwrite", "rename") else "skip"
    return _save_imported_drafts(ctx, drafts, strategy)


def _op_themes_custom_import(ctx: FmContext, b: dict[str, Any]) -> dict[str, Any]:
    draft = _parse_single_import(b.get("text"))
    res = _save_imported_drafts(ctx, [draft], "rename")
    first = res["imported"][0] if res["imported"] else None
    return {"theme": first, "id": first["key"] if first else None, **res}


THEME_OPERATIONS = {
    "themes/list": _op_themes_list,
    "themes/get": _op_themes_get,
    "themes/resolve-hardware": _op_themes_resolve_hardware,
    "themes/preview": _op_themes_preview,
    "themes/custom/save": _op_themes_custom_save,
    "themes/custom/delete": _op_themes_custom_delete,
    "themes/custom/export": _op_themes_custom_export,
    "themes/custom/export-css": _op_themes_custom_export_css,
    "themes/custom/export-pack": _op_themes_custom_export_pack,
    "themes/custom/save-file": _op_themes_custom_save_file,
    "themes/custom/read-file": _op_themes_custom_read_file,
    "themes/custom/inspect-pack": _op_themes_custom_inspect_pack,
    "themes/custom/import-pack": _op_themes_custom_import_pack,
    "themes/custom/import": _op_themes_custom_import,
}
