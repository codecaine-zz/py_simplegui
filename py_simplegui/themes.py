"""Theme engine, contrast-checked semantic color derivation, FX tokens, and theme persistence."""

from __future__ import annotations

import json
import os
import re
import tempfile
from functools import lru_cache
from pathlib import Path
from typing import Any

ASSETS_DIR = Path(__file__).resolve().parent / "assets"

_DEFAULT_SEMANTIC_DARK = {
    "danger": "#f87171",
    "warning": "#fbbf24",
    "success": "#34d399",
    "info": "#38bdf8",
}

_DEFAULT_SEMANTIC_LIGHT = {
    "danger": "#dc2626",
    "warning": "#d97706",
    "success": "#059669",
    "info": "#0284c7",
}

_NAMED_RGB = {
    "white": (255, 255, 255),
    "black": (0, 0, 0),
    "transparent": (0, 0, 0),
}


@lru_cache(maxsize=1)
def _load_assets_payload() -> dict[str, Any]:
    themes_path = ASSETS_DIR / "themes.json"
    if not themes_path.exists():
        return {
            "favorites": ["apple_dark", "apple_light"],
            "fx_theme_keys": [],
            "fx_theme_aliases": {},
            "fx_fallback_themes": {},
            "themes": {
                "apple_dark": {
                    "name": "Apple Dark",
                    "short_name": "Dark",
                    "background_color": "#161618",
                    "font_color": "#f5f5f7",
                    "accent_color": "#0a84ff",
                    "secondary_accent": "#bf5af2",
                    "card_background": "#242426",
                    "card_border": "#38383a",
                    "description": "Apple macOS Dark Mode",
                    "is_dark": True,
                }
            },
        }
    return json.loads(themes_path.read_text(encoding="utf-8"))


@lru_cache(maxsize=1)
def get_fx_css() -> str:
    fx_path = ASSETS_DIR / "fx.css"
    return fx_path.read_text(encoding="utf-8") if fx_path.exists() else ""


@lru_cache(maxsize=1)
def get_fx_pointer_js() -> str:
    pointer_path = ASSETS_DIR / "fx_pointer.js"
    return pointer_path.read_text(encoding="utf-8") if pointer_path.exists() else ""


def _init_theme_dicts() -> tuple[dict[str, dict[str, Any]], list[str]]:
    payload = _load_assets_payload()
    themes = dict(payload.get("themes", {}))
    favorites = list(payload.get("favorites", []))
    return themes, favorites


SIMPLEGUI_THEMES, DEFAULT_FAVORITE_SIMPLEGUI_THEMES = _init_theme_dicts()
FX_FALLBACK_THEMES: dict[str, str] = dict(_load_assets_payload().get("fx_fallback_themes", {}))
VLANG_THEME_NAMES: list[str] = sorted(SIMPLEGUI_THEMES.keys())


def hex_to_rgb(color: str) -> tuple[int, int, int]:
    """Parse #rgb, #rrggbb, #rrggbbaa, rgb(), or named colors into (r, g, b)."""
    c = str(color or "").strip().lower()
    if c in _NAMED_RGB:
        return _NAMED_RGB[c]
    if c.startswith("#"):
        h = c[1:]
        if len(h) == 3:
            try:
                return tuple(int(ch * 2, 16) for ch in h)  # type: ignore[return-value]
            except ValueError:
                pass
        if len(h) >= 6:
            try:
                return (int(h[0:2], 16), int(h[2:4], 16), int(h[4:6], 16))
            except ValueError:
                pass
    m = re.match(r"rgba?\(\s*(\d+)\s*,\s*(\d+)\s*,\s*(\d+)", c)
    if m:
        return (int(m.group(1)), int(m.group(2)), int(m.group(3)))
    return (30, 41, 59)


def rgb_to_hex(r: int, g: int, b: int) -> str:
    r = max(0, min(255, int(round(r))))
    g = max(0, min(255, int(round(g))))
    b = max(0, min(255, int(round(b))))
    return f"#{r:02x}{g:02x}{b:02x}"


def _channel_luminance(c: int) -> float:
    v = c / 255.0
    return v / 12.92 if v <= 0.03928 else ((v + 0.055) / 1.055) ** 2.4


def relative_luminance(color: str) -> float:
    r, g, b = hex_to_rgb(color)
    return 0.2126 * _channel_luminance(r) + 0.7152 * _channel_luminance(g) + 0.0722 * _channel_luminance(b)


def contrast_ratio(c1: str, c2: str) -> float:
    l1 = relative_luminance(c1)
    l2 = relative_luminance(c2)
    hi, lo = max(l1, l2), min(l1, l2)
    return (hi + 0.05) / (lo + 0.05)


def is_color_bright(color: str) -> bool:
    r, g, b = hex_to_rgb(color)
    return (r * 0.299 + g * 0.587 + b * 0.114) > 160


def _mix_hex(c1: str, c2: str, t: float) -> str:
    r1, g1, b1 = hex_to_rgb(c1)
    r2, g2, b2 = hex_to_rgb(c2)
    return rgb_to_hex(r1 + (r2 - r1) * t, g1 + (g2 - g1) * t, b1 + (b2 - b1) * t)


def _ensure_contrast(fg: str, bg: str, min_ratio: float = 4.5, is_dark_bg: bool = True) -> str:
    if contrast_ratio(fg, bg) >= min_ratio:
        return fg
    target = "#ffffff" if is_dark_bg else "#000000"
    cur = fg
    for step in range(1, 21):
        cand = _mix_hex(cur, target, step / 20.0)
        if contrast_ratio(cand, bg) >= min_ratio:
            return cand
    return target


def build_semantic_palette(
    background: str = "#0f172a",
    card: str = "#1e293b",
    is_dark: bool = True,
    overrides: dict[str, str] | None = None,
) -> dict[str, dict[str, str]]:
    """Derive contrast-checked semantic status tokens (danger, warning, success, info)."""
    defaults = _DEFAULT_SEMANTIC_DARK if is_dark else _DEFAULT_SEMANTIC_LIGHT
    merged = {**defaults, **(overrides or {})}
    palette: dict[str, dict[str, str]] = {}
    for kind in ("danger", "warning", "success", "info"):
        base = merged.get(kind) or defaults[kind]
        r, g, b = hex_to_rgb(base)
        solid = rgb_to_hex(r, g, b)
        on_white = contrast_ratio("#ffffff", solid)
        on_black = contrast_ratio("#000000", solid)
        on_color = "#ffffff" if on_white >= on_black else "#000000"
        text_on_bg = _ensure_contrast(solid, background, 4.5, is_dark)
        text_on_card = _ensure_contrast(solid, card, 4.5, is_dark)
        text_color = text_on_bg if contrast_ratio(text_on_bg, card) >= 4.2 else text_on_card
        alpha_soft = 0.16 if is_dark else 0.11
        alpha_border = 0.42 if is_dark else 0.34
        palette[kind] = {
            "solid": solid,
            "on": on_color,
            "text": text_color,
            "soft": f"rgba({r}, {g}, {b}, {alpha_soft})",
            "border": f"rgba({r}, {g}, {b}, {alpha_border})",
        }
    return palette


def semantic_css_vars(palette: dict[str, dict[str, str]]) -> str:
    parts: list[str] = []
    for kind in ("danger", "warning", "success", "info"):
        tok = palette.get(kind, {})
        if not tok:
            continue
        parts.extend(
            [
                f"--{kind}: {tok['solid']};",
                f"--{kind}-on: {tok['on']};",
                f"--{kind}-text: {tok['text']};",
                f"--{kind}-soft: {tok['soft']};",
                f"--{kind}-border: {tok['border']};",
            ]
        )
    return " ".join(parts)


def normalize_fx_mode(mode: Any) -> str:
    s = str(mode or "full").strip().lower()
    if s in ("off", "none", "false", "0", "disabled"):
        return "off"
    if s in ("reduced", "reduce", "minimal", "low"):
        return "reduced"
    return "full"


def _resolve_theme_key(theme_key: str | None) -> str:
    if not theme_key:
        return "apple_dark"
    key = str(theme_key).strip()
    if key in SIMPLEGUI_THEMES:
        return key
    low = key.lower().replace(" ", "_").replace("-", "_")
    if low in SIMPLEGUI_THEMES:
        return low
    aliases = _load_assets_payload().get("fx_theme_aliases", {})
    if low in aliases and aliases[low] in SIMPLEGUI_THEMES:
        return aliases[low]
    for k, v in SIMPLEGUI_THEMES.items():
        if str(v.get("name", "")).lower() == key.lower():
            return k
        if str(v.get("short_name", "")).lower() == key.lower():
            return k
    return "apple_dark"


def get_theme(theme_key: str | None = None) -> dict[str, Any]:
    """Return a full theme specification dict for `theme_key` (falling back to apple_dark)."""
    resolved = _resolve_theme_key(theme_key)
    theme = dict(SIMPLEGUI_THEMES.get(resolved) or SIMPLEGUI_THEMES["apple_dark"])
    theme.setdefault("key", resolved)
    if "semantic_palette" not in theme:
        is_dark = bool(theme.get("is_dark", True))
        bg = theme.get("background_color", "#0f172a" if is_dark else "#f8fafc")
        card = theme.get("card_background", "#1e293b" if is_dark else "#ffffff")
        theme["semantic_palette"] = build_semantic_palette(
            bg, card, is_dark, theme.get("semantic")
        )
    return theme


def register_theme(key: str, theme_spec: dict[str, Any]) -> dict[str, Any]:
    """Register a custom theme at runtime with automatic semantic token derivation."""
    clean_key = str(key).strip().lower().replace(" ", "_")
    is_dark = bool(theme_spec.get("is_dark", not is_color_bright(theme_spec.get("background_color", "#0f172a"))))
    bg = str(theme_spec.get("background_color", "#0f172a" if is_dark else "#f8fafc"))
    card = str(theme_spec.get("card_background", "#1e293b" if is_dark else "#ffffff"))
    enriched = {
        "name": theme_spec.get("name", clean_key.replace("_", " ").title()),
        "short_name": theme_spec.get("short_name", clean_key.replace("_", " ").title()),
        "background_color": bg,
        "font_color": theme_spec.get("font_color", "#f8fafc" if is_dark else "#0f172a"),
        "accent_color": theme_spec.get("accent_color", "#38bdf8" if is_dark else "#0284c7"),
        "secondary_accent": theme_spec.get("secondary_accent", "#818cf8"),
        "card_background": card,
        "card_border": theme_spec.get("card_border", "rgba(255,255,255,0.12)" if is_dark else "rgba(0,0,0,0.12)"),
        "description": theme_spec.get("description", "Custom SimpleGUI theme"),
        "is_dark": is_dark,
        **theme_spec,
    }
    enriched["semantic_palette"] = build_semantic_palette(
        bg, card, is_dark, theme_spec.get("semantic")
    )
    SIMPLEGUI_THEMES[clean_key] = enriched
    return enriched


def get_theme_keys() -> list[str]:
    return list(SIMPLEGUI_THEMES.keys())


def list_themes() -> list[str]:
    return [str(v.get("name", k)) for k, v in SIMPLEGUI_THEMES.items()]


def get_theme_fx(theme_key: str) -> dict[str, Any] | None:
    t = get_theme(theme_key)
    return t.get("fx")


def is_fx_theme(theme_key: str) -> bool:
    return get_theme_fx(theme_key) is not None


def fx_css_vars(theme_key_or_obj: str | dict[str, Any]) -> str:
    t = get_theme(theme_key_or_obj) if isinstance(theme_key_or_obj, str) else theme_key_or_obj
    if not t:
        return ""
    if t.get("fx_css_vars"):
        return str(t["fx_css_vars"])
    fx = t.get("fx")
    if not isinstance(fx, dict):
        return ""
    glow1 = fx.get("glowColor") or t.get("accent_color", "#38bdf8")
    glow2 = fx.get("glowColor2") or t.get("secondary_accent", "#a855f7")
    blur = int(fx.get("blur", 12))
    glass = float(fx.get("glass", 0.5))
    return (
        f"--fx-glow: {glow1}; --fx-glow-2: {glow2}; "
        f"--fx-blur: {blur}px; --fx-glass: {glass};"
    )


def fx_root_attrs(theme_key_or_obj: str | dict[str, Any], mode: str = "full") -> dict[str, str]:
    t = get_theme(theme_key_or_obj) if isinstance(theme_key_or_obj, str) else theme_key_or_obj
    if not t or not t.get("fx"):
        return {}
    norm = normalize_fx_mode(mode)
    base = dict(t.get("fx_root_attrs") or {})
    if not base:
        fx = t["fx"]
        base = {
            "data-fx": norm,
            "data-fx-glow": str(fx.get("glow", "soft")),
            "data-fx-motion": str(fx.get("motion", "smooth")),
            "data-fx-backdrop": str(fx.get("backdropStyle", "glass")),
        }
    base["data-fx"] = norm
    return base


def get_semantic_colors(theme_key: str | None = None) -> dict[str, dict[str, str]]:
    t = get_theme(theme_key)
    return dict(t["semantic_palette"])


def get_syntax_palette(theme_key: str | None = None) -> dict[str, str]:
    t = get_theme(theme_key)
    if t.get("syntax_palette"):
        return dict(t["syntax_palette"])
    is_dark = bool(t.get("is_dark", True))
    return {
        "keyword": "#c792ea" if is_dark else "#7c3aed",
        "string": "#c3e88d" if is_dark else "#047857",
        "number": "#f78c6c" if is_dark else "#c2410c",
        "comment": "#676e95" if is_dark else "#64748b",
        "function": "#82aaff" if is_dark else "#0369a1",
    }


def _get_config_dir() -> Path:
    override = os.environ.get("SIMPLEGUI_CONFIG_DIR")
    if override:
        return Path(override).expanduser()
    return Path.home() / ".config" / "simplegui"


def get_saved_theme(default: str = "apple_dark") -> str:
    """Read the user's persisted theme key from `~/.config/simplegui/theme.txt`."""
    theme_file = _get_config_dir() / "theme.txt"
    try:
        if theme_file.exists():
            raw = theme_file.read_text(encoding="utf-8").strip()
            if raw:
                return _resolve_theme_key(raw)
    except OSError:
        pass
    return _resolve_theme_key(default)


def save_theme(theme_key: str) -> str:
    """Persist the active theme key atomically to `~/.config/simplegui/theme.txt`."""
    resolved = _resolve_theme_key(theme_key)
    cfg_dir = _get_config_dir()
    cfg_dir.mkdir(parents=True, exist_ok=True)
    target = cfg_dir / "theme.txt"
    fd, tmp_path = tempfile.mkstemp(prefix=".theme_", dir=str(cfg_dir))
    try:
        with os.fdopen(fd, "w", encoding="utf-8") as fh:
            fh.write(resolved + "\n")
        os.replace(tmp_path, target)
    except Exception:
        try:
            os.unlink(tmp_path)
        except OSError:
            pass
        raise
    return resolved


def auto_short_theme_name(theme_key: str) -> str:
    t = get_theme(theme_key)
    return str(t.get("short_name") or t.get("name") or theme_key)


get_short_theme_name = auto_short_theme_name


def list_short_themes() -> list[str]:
    """Return sorted unique short display names for all registered themes."""
    seen: set[str] = set()
    res: list[str] = []
    for k, v in SIMPLEGUI_THEMES.items():
        s = str(v.get("short_name") or v.get("name") or k)
        if s not in seen:
            seen.add(s)
            res.append(s)
    return sorted(res)


def get_theme_names() -> list[str]:
    """Return sorted list of all canonical registered theme identifiers."""
    return sorted(SIMPLEGUI_THEMES.keys())


def get_themes() -> list[str]:
    """Alias of `get_theme_names`."""
    return get_theme_names()


def get_fallback_theme_key(name_or_key: str | None) -> str:
    """Return the lightweight non-FX fallback theme key for an FX theme key or name."""
    if not name_or_key:
        return "midnight"
    resolved = _resolve_theme_key(name_or_key)
    if resolved in FX_FALLBACK_THEMES:
        return FX_FALLBACK_THEMES[resolved]
    raw_norm = str(name_or_key).strip().lower().replace(" ", "_").replace("-", "_")
    if raw_norm in FX_FALLBACK_THEMES:
        return FX_FALLBACK_THEMES[raw_norm]
    return resolved


def detect_theme_hardware(hw_input: dict[str, Any] | None = None) -> dict[str, Any]:
    """Classify host CPU/RAM/GPU capabilities to scale theme FX blur and shader complexity."""
    inp = dict(hw_input or {})
    cores = int(inp.get("cores", os.cpu_count() or 8))
    memory_gb = float(inp.get("memoryGb", inp.get("memory_gb", 16)))
    dpr = float(inp.get("devicePixelRatio", inp.get("device_pixel_ratio", 2.0)))
    reduced_motion = bool(inp.get("prefersReducedMotion", inp.get("prefers_reduced_motion", False)))
    gpu = str(inp.get("gpuRenderer", inp.get("gpu_renderer", ""))).lower()
    is_sw = any(tok in gpu for tok in ("swiftshader", "llvmpipe", "microsoft basic render", "software"))
    if is_sw or cores <= 2 or memory_gb <= 4:
        tier = "low"
        fx_mode = "off" if is_sw else "reduced"
        fallback = True
    elif reduced_motion or cores <= 4 or memory_gb <= 8:
        tier = "balanced"
        fx_mode = "reduced"
        fallback = False
    elif cores >= 10 and memory_gb >= 16:
        tier = "ultra"
        fx_mode = "full"
        fallback = False
    else:
        tier = "high"
        fx_mode = "full"
        fallback = False
    return {
        "tier": tier,
        "cores": cores,
        "memoryGb": memory_gb,
        "devicePixelRatio": dpr,
        "prefersReducedMotion": reduced_motion,
        "recommendedFxMode": fx_mode,
        "shouldUseFallbackTheme": fallback,
    }


def resolve_theme_for_hardware(
    theme_name: str,
    hw: dict[str, Any] | None = None,
    opts: dict[str, Any] | None = None,
) -> dict[str, Any]:
    """Resolve a theme and automatically adapt or downgrade FX settings for hardware capabilities."""
    requested = get_theme(theme_name)
    req_key = str(requested.get("key", _resolve_theme_key(theme_name)))
    fb_key = get_fallback_theme_key(req_key)
    hardware = detect_theme_hardware(hw)
    revert = True if not opts else bool(opts.get("revertToFallbackTheme", True))
    if requested.get("fx") and hardware["shouldUseFallbackTheme"] and revert and fb_key != req_key:
        fb_theme = get_theme(fb_key)
        return {
            "theme": fb_theme,
            "requestedKey": req_key,
            "appliedKey": fb_key,
            "fallbackKey": fb_key,
            "downgraded": True,
            "revertedToFallback": True,
            "fxMode": hardware["recommendedFxMode"],
            "hardware": hardware,
        }
    return {
        "theme": requested,
        "requestedKey": req_key,
        "appliedKey": req_key,
        "fallbackKey": fb_key,
        "downgraded": hardware["recommendedFxMode"] != "full",
        "revertedToFallback": False,
        "fxMode": hardware["recommendedFxMode"],
        "hardware": hardware,
    }


def is_bright_color(color: str | None = "") -> bool:
    """Return True when `color` exceeds the light-surface luminance threshold (> 180)."""
    if not color or not isinstance(color, str):
        return False
    c = color.strip()
    if not c.startswith("#"):
        return is_color_bright(c)
    r, g, b = hex_to_rgb(c)
    return (r * 0.299 + g * 0.587 + b * 0.114) > 180


_BRIGHT_ACCENTS = frozenset({
    "#0fb36a", "#30d158", "#00ff00", "#00ff41", "#4ade80", "#8bac0f",
    "#ffb000", "#ff9900", "#ffff00", "#00d2c4", "#ff8800", "#ffd866", "#fabd2f",
})


def is_bright_accent_color(color: str | None = "") -> bool:
    """Return True when an accent hex color requires dark foreground text for legibility."""
    if not color:
        return False
    if str(color).strip().lower() in _BRIGHT_ACCENTS:
        return True
    return is_bright_color(color)


def srgb_to_display_p3(hex_color: str, boost: float = 0.14) -> str:
    """Convert an sRGB hex color to a wide-gamut `color(display-p3 ...)` CSS value."""
    r8, g8, b8 = hex_to_rgb(hex_color)
    r, g, b = r8 / 255.0, g8 / 255.0, b8 / 255.0
    avg = (r + g + b) / 3.0
    k = max(0.0, min(0.35, float(boost)))
    rp = max(0.0, min(1.0, r + (r - avg) * k))
    gp = max(0.0, min(1.0, g + (g - avg) * k))
    bp = max(0.0, min(1.0, b + (b - avg) * k))
    fmt = lambda n: str(round(n * 1000) / 1000).rstrip("0").rstrip(".") if "." in str(round(n * 1000) / 1000) else str(round(n * 1000) / 1000)
    return f"color(display-p3 {fmt(rp)} {fmt(gp)} {fmt(bp)})"


# camelCase parity aliases
getTheme = get_theme
registerTheme = register_theme
getThemeKeys = get_theme_keys
listThemes = list_themes
listShortThemes = list_short_themes
getShortThemeName = get_short_theme_name
autoShortThemeName = auto_short_theme_name
getThemeNames = get_theme_names
getThemes = get_themes
getFallbackThemeKey = get_fallback_theme_key
detectThemeHardware = detect_theme_hardware
resolveThemeForHardware = resolve_theme_for_hardware
isBrightColor = is_bright_color
isBrightAccentColor = is_bright_accent_color
srgbToDisplayP3 = srgb_to_display_p3
getThemeFx = get_theme_fx
isFxTheme = is_fx_theme
fxCssVars = fx_css_vars
fxRootAttrs = fx_root_attrs
getSemanticColors = get_semantic_colors
getSyntaxPalette = get_syntax_palette
getSavedTheme = get_saved_theme
saveTheme = save_theme
buildSemanticPalette = build_semantic_palette
semanticCssVars = semantic_css_vars
