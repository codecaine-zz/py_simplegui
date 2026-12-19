"""Self-contained HTML5/CSS3/JS renderer and pywebview/SSE IPC runtime for py_simplegui."""

from __future__ import annotations

import html as _html
import json
import re
from typing import Any

from .components import get_ui_client_html
from .dialogs import DIALOG_CLIENT_HTML
from .themes import (
    DEFAULT_FAVORITE_SIMPLEGUI_THEMES,
    SIMPLEGUI_THEMES,
    fx_css_vars,
    fx_root_attrs,
    get_fx_css,
    get_fx_pointer_js,
    get_theme,
    is_color_bright,
    normalize_fx_mode,
    semantic_css_vars,
)


def _esc(val: Any) -> str:
    if val is None:
        return ""
    return _html.escape(str(val), quote=True)


def _safe_json(val: Any) -> str:
    return (
        json.dumps(val, ensure_ascii=False)
        .replace("<", "\\u003c")
        .replace(">", "\\u003e")
        .replace("\u2028", "\\u2028")
        .replace("\u2029", "\\u2029")
    )


def _js_str(val: Any) -> str:
    """Serialize a Python value as a double-quoted JS string literal safe inside HTML double-quoted attributes."""
    return _esc(_safe_json("" if val is None else str(val)))


def _safe_href(url: Any) -> str:
    raw = str(url or "").strip()
    if not raw:
        return "#"
    low = raw.lower()
    if low.startswith(("http://", "https://", "mailto:", "#", "/")):
        return _esc(raw)
    return "#"


def _format_style(c: dict[str, Any], extra: str = "") -> str:
    parts: list[str] = []
    if c.get("_absolute"):
        x = int(c.get("x", 0))
        y = int(c.get("y", 0))
        parts.append(f"position:absolute;left:{x}px;top:{y}px;")
    if c.get("width") and not c.get("expand_fill"):
        w = c["width"]
        parts.append(f"width:{int(w) if isinstance(w, int) and not isinstance(w, bool) else _esc(w)}px;" if isinstance(w, (int, float)) else f"width:{_esc(w)};")
    if c.get("expand_fill"):
        parts.append("flex:1 1 auto;width:100%;")
    if c.get("height"):
        h = c["height"]
        parts.append(f"height:{int(h) if isinstance(h, int) and not isinstance(h, bool) else _esc(h)}px;" if isinstance(h, (int, float)) else f"height:{_esc(h)};")
    if c.get("background_color") and c.get("background_color") != "transparent":
        parts.append(f"background-color:{_esc(c['background_color'])};")
    if c.get("font_color"):
        parts.append(f"color:{_esc(c['font_color'])};")
    if c.get("font_size"):
        parts.append(f"font-size:{int(c['font_size'])}px;")
    if c.get("font_weight"):
        parts.append(f"font-weight:{_esc(c['font_weight'])};")
    elif c.get("is_bold") or c.get("bold"):
        parts.append("font-weight:700;")
    if c.get("font_style"):
        parts.append(f"font-style:{_esc(c['font_style'])};")
    if c.get("text_align"):
        parts.append(f"text-align:{_esc(c['text_align'])};")
    if c.get("border_width") is not None:
        bw = int(c["border_width"]) if isinstance(c["border_width"], (int, float)) else _esc(c["border_width"])
        bc = _esc(c.get("border_color", "var(--card-border)"))
        bs = _esc(c.get("border_style", "solid"))
        parts.append(f"border:{bw}px {bs} {bc};")
    if c.get("border_radius") is not None:
        parts.append(f"border-radius:{int(c['border_radius'])}px;")
    if c.get("opacity") is not None:
        op = float(c["opacity"])
        parts.append(f"opacity:{op / 100.0 if op > 1 else op};")
    shadow = c.get("box_shadow")
    if shadow == "subtle":
        parts.append("box-shadow:0 2px 6px rgba(0,0,0,0.16);")
    elif shadow == "medium":
        parts.append("box-shadow:0 6px 18px rgba(0,0,0,0.28);")
    elif shadow == "deep":
        parts.append("box-shadow:0 12px 30px rgba(0,0,0,0.45);")
    elif shadow == "glow":
        parts.append("box-shadow:0 0 16px var(--accent);")
    custom = c.get("custom_styles") or {}
    if isinstance(custom, dict):
        for k, v in custom.items():
            if v is not None and v != "":
                css_k = k if "-" in k else re.sub(r"([A-Z])", r"-\1", k).lower()
                parts.append(f"{_esc(css_k)}:{_esc(v)};")
    if extra:
        parts.append(extra)
    return "".join(parts)


def _common_attrs(c: dict[str, Any], extra_cls: str = "") -> str:
    cid = _esc(c.get("id", ""))
    cls = f"sg-ctrl {extra_cls}".strip()
    attrs = [f'id="{cid}"', f'class="{_esc(cls)}"']
    if c.get("tooltip"):
        attrs.append(f'title="{_esc(c["tooltip"])}"')
    if c.get("enabled") is False:
        attrs.append("disabled")
    if c.get("visible") is False:
        attrs.append("hidden")
    if c.get("read_only"):
        attrs.append("readonly")
    ctx = c.get("context_menu_items")
    if ctx:
        attrs.append(f'data-context-menu="{_esc(json.dumps(ctx))}"')
        attrs.append(f'data-ctrl-id="{cid}"')
    elif c.get("has_context_menu"):
        attrs.append('data-context-menu="[]"')
        attrs.append(f'data-ctrl-id="{cid}"')
    return " ".join(attrs)


def _fmt_md_inline(raw: str) -> str:
    txt = _esc(raw)
    txt = re.sub(r"`([^`]+)`", r"<code>\1</code>", txt)
    txt = re.sub(r"\*\*([^*]+)\*\*", r"<strong>\1</strong>", txt)
    return txt


def _render_simple_markdown(md: str) -> str:
    lines = str(md or "").splitlines()
    out: list[str] = []
    in_list = False
    in_code = False
    for line in lines:
        s = line.strip()
        if s.startswith("```"):
            if in_list:
                out.append("</ul>")
                in_list = False
            if in_code:
                out.append("</code></pre>")
                in_code = False
            else:
                out.append('<pre class="sg-md-pre"><code>')
                in_code = True
            continue
        if in_code:
            out.append(_esc(line))
            continue
        if s.startswith("### "):
            if in_list:
                out.append("</ul>")
                in_list = False
            out.append(f"<h3>{_fmt_md_inline(s[4:])}</h3>")
        elif s.startswith("## "):
            if in_list:
                out.append("</ul>")
                in_list = False
            out.append(f"<h2>{_fmt_md_inline(s[3:])}</h2>")
        elif s.startswith("# "):
            if in_list:
                out.append("</ul>")
                in_list = False
            out.append(f"<h1>{_fmt_md_inline(s[2:])}</h1>")
        elif s.startswith("- ") or s.startswith("* "):
            if not in_list:
                out.append("<ul>")
                in_list = True
            out.append(f"<li>{_fmt_md_inline(s[2:])}</li>")
        elif s == "":
            if in_list:
                out.append("</ul>")
                in_list = False
        else:
            if in_list:
                out.append("</ul>")
                in_list = False
            out.append(f"<p>{_fmt_md_inline(line)}</p>")
    if in_list:
        out.append("</ul>")
    if in_code:
        out.append("</code></pre>")
    return "\n".join(out)


def _render_svg_chart(c: dict[str, Any]) -> str:
    variant = str(c.get("chart_type", c.get("variant", "line"))).lower()
    series = c.get("series")
    if not series:
        vals = c.get("values") or [24, 48, 36, 72, 64, 88]
        series = [{"name": c.get("title", "Metric"), "data": vals, "color": "var(--accent)"}]
    labels = c.get("labels") or []
    w = int(c.get("width") or 420)
    h = int(c.get("height") or 160)
    pad_x, pad_y = 28, 18
    pw, ph = max(80, w - pad_x * 2), max(50, h - pad_y * 2)
    all_vals = [float(v) for s in series for v in (s.get("data") or [0])]
    vmin = min(all_vals) if all_vals else 0.0
    vmax = max(all_vals) if all_vals else 100.0
    if vmax == vmin:
        vmax = vmin + 1.0

    svg_parts = [f'<svg class="sg-chart-svg" viewBox="0 0 {w} {h}" width="100%" height="{h}" role="img" aria-label="{_esc(c.get("title", "Chart"))}">']
    for i in range(4):
        gy = pad_y + (ph * i / 3.0)
        svg_parts.append(f'<line x1="{pad_x}" y1="{gy:.1f}" x2="{w - pad_x}" y2="{gy:.1f}" stroke="var(--card-border)" stroke-dasharray="3 3" stroke-width="1"/>')

    palette = ["var(--accent)", "var(--accent-2)", "#10b981", "#f59e0b", "#f43f5e"]
    for s_idx, s in enumerate(series):
        data = [float(x) for x in (s.get("data") or [])]
        col = s.get("color") or palette[s_idx % len(palette)]
        if not data:
            continue
        if variant == "bar":
            n = len(data)
            bw = max(6.0, (pw / max(1, n * len(series))) * 0.72)
            for idx, v in enumerate(data):
                norm = (v - vmin) / (vmax - vmin)
                bh = max(2.0, norm * ph)
                bx = pad_x + (idx / max(1, n)) * pw + s_idx * (bw + 2)
                by = pad_y + ph - bh
                svg_parts.append(f'<rect x="{bx:.1f}" y="{by:.1f}" width="{bw:.1f}" height="{bh:.1f}" rx="3" fill="{_esc(col)}"><title>{_esc(s.get("name", ""))}: {v}</title></rect>')
        else:
            pts: list[str] = []
            n = len(data)
            for idx, v in enumerate(data):
                px = pad_x + (idx / max(1, n - 1)) * pw
                py = pad_y + ph - ((v - vmin) / (vmax - vmin)) * ph
                pts.append(f"{px:.1f},{py:.1f}")
            pts_str = " ".join(pts)
            if variant == "area" and len(pts) >= 2:
                area_pts = f"{pad_x},{pad_y + ph} {pts_str} {pad_x + pw},{pad_y + ph}"
                svg_parts.append(f'<polygon points="{area_pts}" fill="{_esc(col)}" opacity="0.16"/>')
            svg_parts.append(f'<polyline fill="none" stroke="{_esc(col)}" stroke-width="2.4" stroke-linecap="round" stroke-linejoin="round" points="{pts_str}"/>')
            for idx, pt in enumerate(pts):
                cx, cy = pt.split(",")
                svg_parts.append(f'<circle cx="{cx}" cy="{cy}" r="3.2" fill="{_esc(col)}"><title>{data[idx]}</title></circle>')
    if labels:
        step = max(1, len(labels) // 6)
        for idx in range(0, len(labels), step):
            lx = pad_x + (idx / max(1, len(labels) - 1)) * pw
            svg_parts.append(f'<text x="{lx:.1f}" y="{h - 3}" font-size="10" fill="currentColor" opacity="0.65" text-anchor="middle">{_esc(labels[idx])}</text>')
    svg_parts.append("</svg>")
    return "".join(svg_parts)


def _render_control(c: dict[str, Any], theme: dict[str, Any]) -> str:
    t = str(c.get("control_type") or c.get("type") or "label").lower()
    cid = str(c.get("id") or "")
    ecid = _esc(cid)
    jcid = _js_str(cid)
    text = c.get("text") if c.get("text") not in (None, "") else c.get("value", "")
    style = _format_style(c)

    def a(extra_cls: str = "") -> str:
        return _common_attrs(c, extra_cls)

    if t == "label":
        return f'<span {a()} style="{style}">{_esc(text)}</span>'

    if t == "heading":
        sub = c.get("subtitle", "")
        sub_html = f'<div class="sg-subtitle">{_esc(sub)}</div>' if sub else ""
        return f'<div {a("sg-heading-wrap")} style="{style}"><h1 class="sg-heading">{_esc(text)}</h1>{sub_html}</div>'

    if t == "subheading":
        return f'<h2 {a("sg-subheading")} style="{style}">{_esc(text)}</h2>'

    if t == "caption":
        return f'<p {a("sg-caption")} style="{style}">{_esc(text)}</p>'

    if t == "section_header":
        sub = c.get("subtitle", "")
        sub_html = f'<div class="sg-subtitle">{_esc(sub)}</div>' if sub else ""
        return f'<div {a("sg-section-header")} style="{style}"><div class="sg-section-title">{_esc(text)}</div>{sub_html}</div>'

    if t in ("divider", "separator"):
        return f'<hr {a("sg-divider")} style="{style}">'

    if t == "vertical_spacer":
        h = int(c.get("height") or 12)
        return f'<div {a()} style="height:{h}px;width:100%;"></div>'

    if t == "horizontal_spacer":
        w = int(c.get("width") or 12)
        return f'<div {a()} style="width:{w}px;height:1px;display:inline-block;"></div>'

    if t in ("button", "loading_button", "copy_button"):
        variant = str(c.get("variant") or "").lower()
        appearance = str(c.get("appearance") or "solid").lower()
        vcls = f"sg-btn--{variant} sg-btn--{appearance}" if variant else ""
        loading = bool(c.get("loading", False))
        spinner = '<span class="sg-inline-spin" aria-hidden="true"></span>' if loading else ""
        extra_click = f"window.sgEmit({jcid},'click',this.innerText);"
        if t == "copy_button":
            extra_click = f"navigator.clipboard&&navigator.clipboard.writeText({_js_str(c.get('copy_text', text))});window.sgEmit({jcid},'click',this.innerText);"
        return (
            f'<button type="button" {a(f"sg-btn {vcls}")} '
            f'style="{style}" onclick="{extra_click}" '
            f'data-copy-text="{_esc(c.get("copy_text", ""))}">'
            f'{spinner}<span class="sg-btn-label">{_esc(text or "Button")}</span></button>'
        )

    if t == "help_button":
        return (
            f'<button type="button" {a("sg-help-btn")} style="{style}" '
            f'aria-label="{_esc(c.get("tooltip") or "Help")}" '
            f'onclick="window.sgEmit({jcid},\'click\',\'help\')">?</button>'
        )

    if t == "badge_button":
        cnt = int(c.get("badge_count", 0))
        return (
            f'<button type="button" {a("sg-btn sg-badge-btn")} style="{style}" '
            f'onclick="window.sgEmit({jcid},\'click\',this.innerText)">'
            f'<span class="sg-btn-label">{_esc(text)}</span><span class="sg-count-pill">{cnt}</span></button>'
        )

    if t == "split_button":
        items = c.get("items") or ["Option 1", "Option 2"]
        opts_html = "".join(
            f'<button type="button" class="sg-split-item" onclick="window.sgEmit({jcid},\'click\',{_js_str(it)});this.parentElement.hidden=true;">{_esc(it)}</button>'
            for it in items
        )
        return (
            f'<div {a("sg-split-wrap")} style="{style}">'
            f'<button type="button" class="sg-btn" onclick="window.sgEmit({jcid},\'click\',{_js_str(text)})">{_esc(text)}</button>'
            f'<button type="button" class="sg-btn sg-split-arrow" aria-label="More options" onclick="var m=this.nextElementSibling;m.hidden=!m.hidden;">▾</button>'
            f'<div class="sg-split-menu" hidden>{opts_html}</div></div>'
        )

    if t == "image_button":
        raw_src = str(c.get("src", "") or "").strip()
        src = _safe_href(raw_src) if raw_src.lower().startswith(("http://", "https://", "javascript:", "vbscript:")) else _esc(raw_src)
        raw_cap = c.get("caption", text)
        cap = _esc(raw_cap)
        img_html = f'<img src="{src}" alt="" class="sg-img-btn-icon">' if src else ""
        return (
            f'<button type="button" {a("sg-btn sg-img-btn")} style="{style}" '
            f'onclick="window.sgEmit({jcid},\'click\',{_js_str(raw_cap)})">'
            f'{img_html}<span>{cap}</span></button>'
        )

    if t in ("button_group", "quick_action_bar", "floating_toolbar", "action_row"):
        items = c.get("items") or []
        btns = "".join(
            f'<button type="button" class="sg-btn sg-btn-group-item" onclick="window.sgEmit({jcid},\'click\',{_js_str(it.get("label") if isinstance(it, dict) else it)})">{_esc((it.get("icon","") + " " + it.get("label","")).strip() if isinstance(it, dict) else it)}</button>'
            for it in items
        )
        cls_extra = "sg-floating-toolbar" if t == "floating_toolbar" else "sg-btn-group"
        return f'<div {a(cls_extra)} style="{style}">{btns}</div>'

    if t in ("text_input", "input", "password_input", "password", "search_input", "search_field", "animated_input", "masked_input", "file_picker_field"):
        itype = "password" if t in ("password_input", "password") else ("search" if t in ("search_input", "search_field") else "text")
        val = _esc(c.get("value", ""))
        ph = _esc(c.get("placeholder", ""))
        extra_cls = "sg-animated-input" if t == "animated_input" else ""
        if t == "file_picker_field":
            return (
                f'<div class="sg-file-field" style="{style}">'
                f'<input type="text" {a("sg-input")} value="{val}" placeholder="{ph}">'
                f'<button type="button" class="sg-btn" onclick="window.sgEmit({jcid},\'click\',document.getElementById({jcid}).value)">Browse…</button></div>'
            )
        return f'<input type="{itype}" {a(f"sg-input {extra_cls}")} style="{style}" value="{val}" placeholder="{ph}">'

    if t == "inline_editable_label":
        val = _esc(c.get("value", text))
        return f'<input type="text" {a("sg-inline-edit")} style="{style}" value="{val}">'

    if t in ("textarea", "text_area"):
        val = _esc(c.get("value", text))
        ph = _esc(c.get("placeholder", ""))
        return f'<textarea {a("sg-textarea")} style="{style}" placeholder="{ph}">{val}</textarea>'

    if t in ("checkbox",):
        checked = " checked" if c.get("checked") or c.get("value") else ""
        lbl = _esc(c.get("label", text))
        return (
            f'<label class="sg-check-wrap" style="{style}">'
            f'<input type="checkbox" {a("sg-checkbox")}{checked}>'
            f'<span>{lbl}</span></label>'
        )

    if t in ("switch",):
        checked = " checked" if c.get("checked") or c.get("value") else ""
        lbl = _esc(c.get("label", text))
        return (
            f'<label class="sg-switch-wrap" style="{style}">'
            f'<input type="checkbox" {a("sg-switch-input")}{checked}>'
            f'<span class="sg-switch-track"><span class="sg-switch-thumb"></span></span>'
            f'<span class="sg-switch-label">{lbl}</span></label>'
        )

    if t == "radio":
        checked = " checked" if c.get("checked") else ""
        grp = _esc(c.get("group", "sg_radio"))
        lbl = _esc(c.get("label", text))
        return (
            f'<label class="sg-check-wrap" style="{style}">'
            f'<input type="radio" {a()} name="{grp}" value="{lbl}"{checked}>'
            f'<span>{lbl}</span></label>'
        )

    if t == "radio_group":
        items = c.get("items") or []
        sel = str(c.get("value", items[0] if items else ""))
        rows = "".join(
            f'<label class="sg-check-wrap"><input type="radio" name="{ecid}" value="{_esc(it)}" {"checked" if str(it)==sel else ""} onchange="window.sgEmit({jcid},\'change\',this.value)"><span>{_esc(it)}</span></label>'
            for it in items
        )
        return f'<div {a("sg-radio-group")} style="{style}">{rows}</div>'

    if t in ("dropdown", "select", "combo_box", "pull_down", "theme_selector", "theme_menu"):
        items = c.get("options") or c.get("items") or []
        sel = str(c.get("value", ""))
        if t == "theme_selector":
            favs = set(c.get("favorite_themes") or DEFAULT_FAVORITE_SIMPLEGUI_THEMES)
            fav_opts, other_opts = [], []
            for k, th in SIMPLEGUI_THEMES.items():
                label = str(th.get("name", k))
                selected = " selected" if k == sel or label == sel else ""
                opt_html = f'<option value="{_esc(k)}"{selected}>{_esc(label)}</option>'
                (fav_opts if k in favs else other_opts).append(opt_html)
            inner = (
                f'<optgroup label="Featured Favorites">{"".join(fav_opts)}</optgroup>'
                f'<optgroup label="All Themes ({len(SIMPLEGUI_THEMES)})">{"".join(other_opts)}</optgroup>'
            )
            return f'<select {a("sg-select")} style="{style}">{inner}</select>'
        opts_html = "".join(
            f'<option value="{_esc(it)}"{" selected" if str(it) == sel else ""}>{_esc(it)}</option>'
            for it in items
        )
        return f'<select {a("sg-select")} style="{style}">{opts_html}</select>'

    if t == "listbox":
        items = c.get("options") or c.get("items") or []
        sel = c.get("value")
        sel_set = set(str(x) for x in sel) if isinstance(sel, list) else {str(sel)} if sel is not None else set()
        mult = " multiple" if c.get("multi_select") else ""
        sz = int(c.get("size", 5))
        opts_html = "".join(
            f'<option value="{_esc(it)}"{" selected" if str(it) in sel_set else ""} ondblclick="window.sgEmit({jcid},\'doubleclick\',this.value)">{_esc(it)}</option>'
            for it in items
        )
        return f'<select {a("sg-listbox")}{mult} size="{sz}" style="{style}" ondblclick="window.sgEmit({jcid},\'doubleclick\',this.value)">{opts_html}</select>'

    if t in ("segmented_control", "pill_toggle", "mode_control", "icon_segments"):
        items = c.get("items") or []
        sel_idx = int(c.get("selected_index", 0))
        btns = []
        for idx, it in enumerate(items):
            lbl = f"{it.get('icon','')} {it.get('label','')}".strip() if isinstance(it, dict) else str(it)
            active = "true" if idx == sel_idx else "false"
            btns.append(
                f'<button type="button" class="sg-seg-btn" data-active="{active}" data-idx="{idx}" '
                f'onclick="var p=this.parentElement;p.querySelectorAll(\'.sg-seg-btn\').forEach(function(b){{b.dataset.active=\'false\'}});this.dataset.active=\'true\';window.sgEmit({jcid},\'change\',{_js_str(lbl)})">{_esc(lbl)}</button>'
            )
        return f'<div {a("sg-segmented")} style="{style}">{"".join(btns)}</div>'

    if t in ("slider", "vertical_slider"):
        mn = _esc(c.get("min_value", 0))
        mx = _esc(c.get("max_value", 100))
        st = _esc(c.get("step", 1))
        val = _esc(c.get("value", 50))
        vert = " writing-mode:vertical-lr;direction:rtl;" if t == "vertical_slider" else ""
        return (
            f'<div class="sg-slider-wrap" style="{style}">'
            f'<input type="range" {a("sg-slider")} min="{mn}" max="{mx}" step="{st}" value="{val}" style="{vert}" '
            f'oninput="this.nextElementSibling.textContent=this.value">'
            f'<span class="sg-slider-val">{val}</span></div>'
        )

    if t == "range_slider":
        mn = _esc(c.get("min_value", 0))
        mx = _esc(c.get("max_value", 100))
        low = _esc(c.get("low", c.get("min_value", 0)))
        high = _esc(c.get("high", c.get("max_value", 100)))
        return (
            f'<div {a("sg-range-dual")} style="{style}">'
            f'<input type="number" class="sg-input sg-range-num" min="{mn}" max="{mx}" value="{low}" onchange="var p=this.parentElement;var ins=p.querySelectorAll(\'input\');window.sgEmit({jcid},\'change\',[Number(ins[0].value),Number(ins[1].value)])">'
            f'<span>–</span>'
            f'<input type="number" class="sg-input sg-range-num" min="{mn}" max="{mx}" value="{high}" onchange="var p=this.parentElement;var ins=p.querySelectorAll(\'input\');window.sgEmit({jcid},\'change\',[Number(ins[0].value),Number(ins[1].value)])"></div>'
        )

    if t in ("stepper", "number", "number_stepper", "unit_input"):
        mn = _esc(c.get("min_value", 0))
        mx = _esc(c.get("max_value", 999999))
        st = _esc(c.get("step", 1))
        val = _esc(c.get("value", 0))
        unit = f'<span class="sg-unit-tag">{_esc(c.get("unit", ""))}</span>' if t == "unit_input" and c.get("unit") else ""
        return (
            f'<div class="sg-stepper-wrap" style="{style}">'
            f'<button type="button" class="sg-step-btn" onclick="var i=this.nextElementSibling;i.stepDown();i.dispatchEvent(new Event(\'change\',{{bubbles:true}}))">−</button>'
            f'<input type="number" {a("sg-stepper-input")} min="{mn}" max="{mx}" step="{st}" value="{val}">'
            f'<button type="button" class="sg-step-btn" onclick="var i=this.previousElementSibling;i.stepUp();i.dispatchEvent(new Event(\'change\',{{bubbles:true}}))">+</button>{unit}</div>'
        )

    if t in ("progress_bar", "progress_indicator", "level_indicator"):
        val = float(c.get("value", 0))
        mx = float(c.get("max_value", 100) or 100)
        pct = max(0.0, min(100.0, (val / mx) * 100.0))
        return (
            f'<div class="sg-progress-wrap" style="{style}">'
            f'<progress {a("sg-progress")} max="{mx}" value="{val}"></progress>'
            f'<span class="sg-progress-pct">{pct:.0f}%</span></div>'
        )

    if t in ("circular_progress", "donut_chart", "gauge", "radial_gauge"):
        val = float(c.get("value", 65))
        mx = float(c.get("max_value", 100) or 100)
        pct = max(0.0, min(100.0, (val / mx) * 100.0))
        r = 34
        circ = 2 * 3.14159 * r
        offset = circ * (1.0 - pct / 100.0)
        label = _esc(c.get("title") or c.get("label") or "")
        sub = _esc(c.get("subtitle") or "")
        return (
            f'<div {a("sg-donut-card")} style="{style}">'
            f'<svg width="88" height="88" viewBox="0 0 88 88" aria-label="{label} {pct:.0f}%">'
            f'<circle cx="44" cy="44" r="{r}" fill="none" stroke="var(--card-border)" stroke-width="8"/>'
            f'<circle cx="44" cy="44" r="{r}" fill="none" stroke="var(--accent)" stroke-width="8" stroke-linecap="round" '
            f'stroke-dasharray="{circ:.1f}" stroke-dashoffset="{offset:.1f}" transform="rotate(-90 44 44)"/>'
            f'<text x="44" y="48" text-anchor="middle" font-size="14" font-weight="700" fill="currentColor">{pct:.0f}%</text>'
            f'</svg><div class="sg-donut-meta"><div class="sg-donut-title">{label}</div><div class="sg-donut-sub">{sub}</div></div></div>'
        )

    if t == "sparkline":
        vals = [float(x) for x in (c.get("values") or [10, 25, 40, 35, 60, 55, 80])]
        w = int(c.get("width") or 160)
        h = int(c.get("height") or 34)
        vmin, vmax = (min(vals), max(vals)) if vals else (0, 1)
        if vmax == vmin:
            vmax = vmin + 1
        pts = " ".join(f"{(i / max(1, len(vals) - 1)) * w:.1f},{h - 4 - ((v - vmin) / (vmax - vmin)) * (h - 8):.1f}" for i, v in enumerate(vals))
        return f'<svg {a("sg-sparkline")} width="{w}" height="{h}" viewBox="0 0 {w} {h}" style="{style}"><polyline fill="none" stroke="var(--accent)" stroke-width="2" points="{pts}"/></svg>'

    if t in ("chart", "multi_series_chart"):
        return f'<div {a("sg-chart-box")} style="{style}">{_render_svg_chart(c)}</div>'

    if t in ("color_well", "color_picker"):
        val = _esc(c.get("value", "#38bdf8"))
        return f'<input type="color" {a("sg-color")} value="{val}" style="{style}">'

    if t in ("color_palette", "color_grid", "color_swatch_panel"):
        colors = c.get("colors") or ["#0284c7", "#10b981", "#f59e0b", "#ef4444", "#8b5cf6"]
        sel = str(c.get("value", colors[0] if colors else ""))
        swatches = "".join(
            f'<button type="button" class="sg-swatch" style="background:{_esc(col)}" data-active="{str(col==sel).lower()}" '
            f'aria-label="Color {_esc(col)}" onclick="window.sgEmit({jcid},\'change\',{_js_str(col)})"></button>'
            for col in colors
        )
        return f'<div {a("sg-swatch-row")} style="{style}">{swatches}</div>'

    if t == "date_picker":
        return f'<input type="date" {a("sg-input")} value="{_esc(c.get("value",""))}" style="{style}">'
    if t == "time_picker":
        return f'<input type="time" {a("sg-input")} value="{_esc(c.get("value",""))}" style="{style}">'
    if t == "datetime_picker":
        return f'<input type="datetime-local" {a("sg-input")} value="{_esc(c.get("value",""))}" style="{style}">'

    if t in ("badge", "count_badge", "hotkey_badge", "status_indicator", "health_pill"):
        btype = str(c.get("badge_type", "info")).lower()
        return f'<span {a(f"sg-badge sg-badge--{btype}")} style="{style}">{_esc(text)}</span>'

    if t in ("banner", "status_banner", "info_callout", "callout_panel"):
        btype = str(c.get("badge_type", c.get("alert_type", "info"))).lower()
        title = c.get("title", "")
        body = c.get("body", text)
        th = f'<div class="sg-callout-title">{_esc(title)}</div>' if title else ""
        return f'<div {a(f"sg-callout sg-callout--{btype}")} style="{style}">{th}<div>{_esc(body)}</div></div>'

    if t in ("hero_banner", "hero_display"):
        sub = c.get("subtitle", "")
        badge = c.get("badge", "")
        bh = f'<span class="sg-badge sg-badge--info">{_esc(badge)}</span>' if badge else ""
        return (
            f'<div {a("sg-hero")} style="{style}">'
            f'{bh}<h2 class="sg-hero-title">{_esc(c.get("title", text))}</h2>'
            f'<p class="sg-hero-sub">{_esc(sub)}</p></div>'
        )

    if t == "link":
        href = _safe_href(c.get("url", "#"))
        return f'<a {a("sg-link")} href="{href}" style="{style}">{_esc(text)}</a>'

    if t == "pin_code":
        digits = int(c.get("digits", 4))
        boxes = "".join(
            f'<input type="text" maxlength="1" class="sg-input sg-pin-box" inputmode="numeric" '
            f'oninput="var p=this.parentElement;if(this.value&&this.nextElementSibling)this.nextElementSibling.focus();var v=Array.from(p.querySelectorAll(\'input\')).map(function(x){{return x.value}}).join(\'\');window.sgEmit({jcid},\'change\',v);">'
            for _ in range(digits)
        )
        return f'<div {a("sg-pin-wrap")} style="{style}">{boxes}</div>'

    if t == "breadcrumbs":
        items = c.get("items") or []
        crumbs = ' <span class="sg-crumb-sep">/</span> '.join(
            f'<button type="button" class="sg-crumb-btn" onclick="window.sgEmit({jcid},\'click\',{_js_str(it)})">{_esc(it)}</button>'
            for it in items
        )
        return f'<nav {a("sg-breadcrumbs")} aria-label="Breadcrumb" style="{style}">{crumbs}</nav>'

    if t == "pagination":
        total = max(1, int(c.get("total_pages", 5)))
        cur = max(1, int(c.get("current_page", 1)))
        btns = "".join(
            f'<button type="button" class="sg-page-btn" data-active="{str(p==cur).lower()}" data-page="{p}" '
            f'onclick="var parent=this.parentElement;parent.querySelectorAll(\'.sg-page-btn\').forEach(function(b){{b.dataset.active=\'false\'}});this.dataset.active=\'true\';window.sgEmit({jcid},\'change\',{p})">{p}</button>'
            for p in range(1, min(total, 12) + 1)
        )
        return f'<div {a("sg-pagination")} style="{style}">{btns}</div>'

    if t in ("table", "grid_table", "data_table", "spreadsheet_grid"):
        headers = c.get("headers") or []
        rows = c.get("rows") or []
        show_chk = bool(c.get("checkbox_selection", False))
        ths = ('<th scope="col" class="sg-tbl-chk-col"><input type="checkbox" aria-label="Select all"></th>' if show_chk else "") + "".join(
            f'<th scope="col" data-col-idx="{idx}" onclick="window.SimpleGUI&&window.SimpleGUI.sortTable({jcid},{idx})">{_esc(h)}</th>'
            for idx, h in enumerate(headers)
        )
        trs = []
        for r_idx, row in enumerate(rows):
            raw_pid = row[0] if row else r_idx
            pid = _esc(raw_pid)
            jpid = _js_str(raw_pid)
            chk_td = f'<td class="sg-tbl-chk-col"><input type="checkbox" data-row-pid="{pid}"></td>' if show_chk else ""
            tds = "".join(f"<td>{_esc(cell)}</td>" for cell in row)
            trs.append(
                f'<tr data-pid="{pid}" onclick="window.SimpleGUI&&window.SimpleGUI.selectTableRow({jcid},this,{jpid})" '
                f'ondblclick="window.sgEmit({jcid},\'doubleclick\',{jpid})">{chk_td}{tds}</tr>'
            )
        caption = _esc(c.get("title", "Data table"))
        chk_attr = ' data-checkbox-selection="true"' if show_chk else ""
        return (
            f'<div {a("sg-table-wrapper")}{chk_attr} tabindex="0" role="region" aria-label="{caption}" style="{style}">'
            f'<table class="sg-table"><thead><tr>{ths}</tr></thead><tbody>{"".join(trs)}</tbody></table></div>'
        )

    if t == "property_grid":
        props = c.get("properties") or {}
        trs = "".join(
            f'<tr><th scope="row" class="sg-prop-key">{_esc(k)}</th><td class="sg-prop-val">{_esc(v)}</td></tr>'
            for k, v in props.items()
        )
        return f'<div {a("sg-table-wrapper")} tabindex="0" role="region" aria-label="Properties" style="{style}"><table class="sg-table sg-prop-table"><tbody>{trs}</tbody></table></div>'

    if t in ("console", "terminal_view", "log_viewer"):
        lines = c.get("lines") or ([text] if text else [])
        content = "\n".join(
            _esc(f"[{l.get('level','INFO')}] {l.get('message','')}" if isinstance(l, dict) else l)
            for l in lines
        )
        return f'<pre {a("sg-console")} style="{style}">{content}</pre>'

    if t in ("code_view", "code_editor", "code_studio", "code_snippet"):
        lang = _esc(c.get("language", "python"))
        code_txt = _esc(c.get("code", text))
        title = _esc(c.get("title", lang))
        if t == "code_editor":
            return f'<textarea {a("sg-code-editor")} spellcheck="false" style="{style}">{code_txt}</textarea>'
        return (
            f'<div {a("sg-code-box")} style="{style}">'
            f'<div class="sg-code-hdr"><span>{title}</span>'
            f'<button type="button" class="sg-code-copy" onclick="navigator.clipboard&&navigator.clipboard.writeText(this.parentElement.nextElementSibling.textContent)">Copy</button></div>'
            f'<pre class="sg-code-pre"><code class="language-{lang}">{code_txt}</code></pre></div>'
        )

    if t == "markdown_view":
        return f'<div {a("sg-markdown")} style="{style}">{_render_simple_markdown(str(text))}</div>'

    if t == "html_view":
        return f'<div {a("sg-html-view")} style="{style}">{text}</div>'

    if t == "activity_feed":
        items = c.get("items") or []
        lis = "".join(
            f'<div class="sg-feed-item"><span class="sg-feed-time">{_esc(it.get("time",""))}</span><span class="sg-feed-msg">{_esc(it.get("message",""))}</span></div>'
            for it in items
        )
        return f'<div {a("sg-feed")} style="{style}">{lis}</div>'

    if t in ("stat_grid", "stat_card", "score_card", "statistic"):
        if t == "stat_grid":
            stats = c.get("stats") or []
            cards = "".join(
                f'<div class="sg-stat-item"><div class="sg-stat-label">{_esc(s.get("label",""))}</div><div class="sg-stat-val">{_esc(s.get("value",""))}</div></div>'
                for s in stats
            )
            return f'<div {a("sg-stat-grid")} style="{style}">{cards}</div>'
        grade = c.get("grade", "")
        gh = f'<span class="sg-badge sg-badge--success">{_esc(grade)}</span>' if grade else ""
        return (
            f'<div {a("sg-stat-item")} style="{style}">'
            f'<div class="sg-stat-head"><span class="sg-stat-label">{_esc(c.get("title", c.get("label", "")))}</span>{gh}</div>'
            f'<div class="sg-stat-val">{_esc(c.get("score", c.get("value", text)))}</div>'
            f'<div class="sg-stat-sub">{_esc(c.get("subtitle", ""))}</div></div>'
        )

    if t == "list_group":
        items = c.get("items") or []
        lis = "".join(
            f'<button type="button" class="sg-list-group-item" onclick="window.sgEmit({jcid},\'click\',{_js_str(it.get("title") if isinstance(it, dict) else it)})">'
            f'<span>{_esc(it.get("title") if isinstance(it, dict) else it)}</span>'
            f'<span class="sg-count-pill">{_esc(it.get("badge","") if isinstance(it, dict) else "")}</span></button>'
            for it in items
        )
        return f'<div {a("sg-list-group")} style="{style}">{lis}</div>'

    if t == "nav_rail":
        items = c.get("items") or []
        btns = "".join(
            f'<button type="button" class="sg-nav-rail-item" onclick="window.sgEmit({jcid},\'click\',{_js_str(it.get("label") if isinstance(it, dict) else it)})">'
            f'<span>{_esc(it.get("icon","•") if isinstance(it, dict) else "•")}</span> '
            f'<span>{_esc(it.get("label","") if isinstance(it, dict) else it)}</span></button>'
            for it in items
        )
        return f'<nav {a("sg-nav-rail")} style="{style}">{btns}</nav>'

    if t in ("disclosure", "collapsible_section"):
        open_attr = " open" if c.get("expanded") else ""
        return (
            f'<details {a("sg-disclosure")}{open_attr} style="{style}">'
            f'<summary>{_esc(c.get("title", "Details"))}</summary>'
            f'<div class="sg-disclosure-body">{_esc(c.get("content", text))}</div></details>'
        )

    if t == "tabs":
        tab_names = c.get("tab_names") or ["Tab 1", "Tab 2"]
        sel_idx = int(c.get("selected_index", 0))
        panels = c.get("panels") or []
        tbtns = []
        tpanels = []
        for idx, tname in enumerate(tab_names):
            is_sel = idx == sel_idx
            tid = f"{ecid}_tab_{idx}"
            tbtns.append(
                f'<button type="button" role="tab" id="{tid}" aria-selected="{"true" if is_sel else "false"}" '
                f'onclick="window.SimpleGUI&&window.SimpleGUI.activateTab({jcid},{idx})">{_esc(tname)}</button>'
            )
            p_html = panels[idx] if idx < len(panels) else ""
            hid = "" if is_sel else " hidden"
            tidx = ' tabindex="0"' if is_sel else ""
            tpanels.append(
                f'<div role="tabpanel" aria-labelledby="{tid}"{tidx}{hid}><div class="sg-tabpanel-body">{p_html}</div></div>'
            )
        return (
            f'<div {a("sg-tabs")} style="{style}">'
            f'<div class="sg-tablist" role="tablist" aria-label="{_esc(c.get("title", "Tabs"))}">{"".join(tbtns)}</div>'
            f'{"".join(tpanels)}</div>'
        )

    if t in ("chat_thread", "chat_view"):
        msgs = c.get("messages") or []
        bubbles = "".join(
            f'<div class="sg-chat-msg sg-chat-msg--{_esc(m.get("role","assistant"))}">'
            f'<div class="sg-chat-role">{_esc(m.get("role","assistant"))}</div>'
            f'<div class="sg-chat-text">{_esc(m.get("content",""))}</div></div>'
            for m in msgs
        )
        return f'<div {a("sg-chat-thread")} style="{style}">{bubbles}</div>'

    if t == "prompt_composer":
        ph = _esc(c.get("placeholder", "Ask anything..."))
        return (
            f'<div {a("sg-composer")} style="{style}">'
            f'<textarea class="sg-textarea sg-composer-input" placeholder="{ph}" rows="2"></textarea>'
            f'<button type="button" class="sg-btn sg-btn--primary" onclick="var ta=this.previousElementSibling;window.sgEmit({jcid},\'click\',ta.value);ta.value=\'\';">Send</button></div>'
        )

    if t == "kanban_board":
        cols = c.get("columns") or []
        col_html = []
        for col in cols:
            cname = _esc(col.get("title", "Column"))
            cards = "".join(
                f'<div class="sg-kanban-card" draggable="true" onclick="window.sgEmit({jcid},\'click\',{_js_str(cd)})">{_esc(cd.get("title") if isinstance(cd, dict) else cd)}</div>'
                for cd in (col.get("cards") or [])
            )
            col_html.append(f'<div class="sg-kanban-col"><div class="sg-kanban-col-hdr">{cname}</div>{cards}</div>')
        return f'<div {a("sg-kanban")} style="{style}">{"".join(col_html)}</div>'

    if t == "qr_code":
        svg = c.get("svg") or ""
        return f'<div {a("sg-qr-box")} style="{style}">{svg}</div>'

    if t == "menu_bar":
        menus = c.get("menus") or []
        mhtml = []
        for m in menus:
            mlabel = _esc(m.get("label", "Menu"))
            mitems = []
            for it in m.get("items", []):
                if it == "---":
                    mitems.append('<hr class="sg-menu-sep">')
                else:
                    full_cmd = f"{m.get('label', '')} > {it}"
                    mitems.append(
                        f'<button type="button" class="sg-menu-item" onclick="window.sgEmit({jcid},\'click\',{_js_str(full_cmd)});this.parentElement.hidden=true;">{_esc(it)}</button>'
                    )
            mhtml.append(
                f'<div class="sg-menu-group">'
                f'<button type="button" class="sg-menu-trigger" onclick="var d=this.nextElementSibling;var h=d.hidden;document.querySelectorAll(\'.sg-menu-dropdown\').forEach(function(x){{x.hidden=true}});d.hidden=!h;">{mlabel}</button>'
                f'<div class="sg-menu-dropdown" hidden>{"".join(mitems)}</div></div>'
            )
        return f'<div {a("sg-menubar")} style="{style}">{"".join(mhtml)}</div>'

    if t == "toolbar":
        items = c.get("items") or []
        btns = "".join(
            f'<button type="button" class="sg-tb-btn" onclick="window.sgEmit({jcid},\'click\',{_js_str(it)})">{_esc(it)}</button>'
            for it in items
        )
        return f'<div {a("sg-toolbar")} style="{style}">{btns}</div>'

    if t == "status_bar":
        return f'<div {a("sg-statusbar")} style="{style}">{_esc(text)}</div>'

    if t == "image":
        src = _esc(c.get("src", ""))
        alt = _esc(c.get("alt", "Image"))
        return f'<img {a("sg-image")} src="{src}" alt="{alt}" style="{style}">'

    if t == "tree_view":
        nodes = c.get("nodes") or []
        def _render_nodes(ns: list[Any]) -> str:
            if not ns:
                return ""
            items_html = []
            for n in ns:
                if isinstance(n, dict):
                    lbl = _esc(n.get("label", n.get("name", "")))
                    ch = _render_nodes(n.get("children") or [])
                    items_html.append(f'<li><button type="button" class="sg-tree-node" onclick="window.sgEmit({jcid},\'click\',{_js_str(n.get("label",""))})">{lbl}</button>{ch}</li>')
                else:
                    items_html.append(f'<li><button type="button" class="sg-tree-node" onclick="window.sgEmit({jcid},\'click\',{_js_str(n)})">{_esc(n)}</button></li>')
            return f'<ul class="sg-tree-list">{"".join(items_html)}</ul>'
        return f'<div {a("sg-tree-wrap")} style="{style}">{_render_nodes(nodes)}</div>'

    if t == "json_tree":
        pretty = _esc(json.dumps(c.get("data", {}), indent=2, ensure_ascii=False))
        return f'<pre {a("sg-code-pre")} style="{style}">{pretty}</pre>'

    if t == "diff_view":
        orig = _esc(c.get("original", ""))
        mod = _esc(c.get("modified", ""))
        return (
            f'<div {a("sg-diff-grid")} style="{style}">'
            f'<pre class="sg-code-pre sg-diff-orig">{orig}</pre>'
            f'<pre class="sg-code-pre sg-diff-mod">{mod}</pre></div>'
        )

    if t == "compound_form_row":
        lbl = _esc(c.get("label", ""))
        inner_spec = c.get("inner") or {}
        inner_html = _render_control(inner_spec, theme)
        lw = int(c.get("label_width", 140))
        return f'<div class="sg-form-row"><label class="sg-form-label" style="width:{lw}px;flex:0 0 {lw}px;" for="{_esc(inner_spec.get("id",""))}">{lbl}</label>{inner_html}</div>'

    if t == "form_field":
        lbl = _esc(c.get("label", ""))
        ph = _esc(c.get("placeholder", ""))
        val = _esc(c.get("value", ""))
        return f'<div class="sg-form-row"><label class="sg-form-label" for="{ecid}">{lbl}</label><input type="text" {a("sg-input")} value="{val}" placeholder="{ph}" style="{style}"></div>'

    if t == "form_password":
        lbl = _esc(c.get("label", ""))
        val = _esc(c.get("value", ""))
        return f'<div class="sg-form-row"><label class="sg-form-label" for="{ecid}">{lbl}</label><input type="password" {a("sg-input")} value="{val}" style="{style}"></div>'

    if t == "form_textarea":
        lbl = _esc(c.get("label", ""))
        val = _esc(c.get("value", ""))
        return f'<div class="sg-form-row sg-form-row--top"><label class="sg-form-label" for="{ecid}">{lbl}</label><textarea {a("sg-textarea")} style="{style}">{val}</textarea></div>'

    if t == "form_dropdown":
        lbl = _esc(c.get("label", ""))
        items = c.get("options") or []
        sel = str(c.get("value", ""))
        opts_html = "".join(f'<option value="{_esc(it)}"{" selected" if str(it)==sel else ""}>{_esc(it)}</option>' for it in items)
        return f'<div class="sg-form-row"><label class="sg-form-label" for="{ecid}">{lbl}</label><select {a("sg-select")} style="{style}">{opts_html}</select></div>'

    if t == "form_slider":
        lbl = _esc(c.get("label", ""))
        val = _esc(c.get("value", 50))
        return (
            f'<div class="sg-form-row"><label class="sg-form-label" for="{ecid}">{lbl}</label>'
            f'<input type="range" {a("sg-slider")} min="{_esc(c.get("min_value",0))}" max="{_esc(c.get("max_value",100))}" value="{val}" style="{style}" oninput="this.nextElementSibling.textContent=this.value">'
            f'<span class="sg-slider-val">{val}</span></div>'
        )

    if t == "form_number":
        lbl = _esc(c.get("label", ""))
        val = _esc(c.get("value", 0))
        return f'<div class="sg-form-row"><label class="sg-form-label" for="{ecid}">{lbl}</label><input type="number" {a("sg-input")} value="{val}" style="{style}"></div>'

    if t == "form_date_picker":
        lbl = _esc(c.get("label", ""))
        val = _esc(c.get("value", ""))
        return f'<div class="sg-form-row"><label class="sg-form-label" for="{ecid}">{lbl}</label><input type="date" {a("sg-input")} value="{val}" style="{style}"></div>'

    if t == "form_progress":
        lbl = _esc(c.get("label", ""))
        val = float(c.get("value", 0))
        mx = float(c.get("max_value", 100) or 100)
        return f'<div class="sg-form-row"><label class="sg-form-label" for="{ecid}">{lbl}</label><progress {a("sg-progress")} max="{mx}" value="{val}" style="{style}"></progress></div>'

    if t == "form_switch":
        lbl = _esc(c.get("label", ""))
        sw_lbl = _esc(c.get("switch_label", ""))
        checked = " checked" if c.get("checked") or c.get("value") else ""
        return (
            f'<div class="sg-form-row"><span class="sg-form-label">{lbl}</span>'
            f'<label class="sg-switch-wrap"><input type="checkbox" {a("sg-switch-input")}{checked}>'
            f'<span class="sg-switch-track"><span class="sg-switch-thumb"></span></span>'
            f'<span class="sg-switch-label">{sw_lbl}</span></label></div>'
        )

    if t == "form_link":
        lbl = _esc(c.get("label", ""))
        href = _safe_href(c.get("url", "#"))
        return f'<div class="sg-form-row"><span class="sg-form-label">{lbl}</span><a {a("sg-link")} href="{href}" style="{style}">{_esc(text)}</a></div>'

    return f'<div {a("sg-generic")} style="{style}">{_esc(text)}</div>'


def _render_section(sec: dict[str, Any], controls_by_id: dict[str, dict[str, Any]], theme: dict[str, Any], is_first: bool, is_last: bool) -> str:
    stype = sec.get("type", "standalone")

    if stype == "card":
        title = sec.get("title", "")
        sub = sec.get("subtitle", "")
        cid = _esc(sec.get("id", ""))
        inner: list[str] = []
        if title:
            inner.append(f'<div class="rad-card-header">{_esc(title)}</div>')
        if sub:
            inner.append(f'<div class="rad-card-subtitle">{_esc(sub)}</div>')
        for child in sec.get("children", []):
            if child.get("kind") == "row":
                row_html = "".join(
                    _render_control(controls_by_id[ctrl_id], theme)
                    for ctrl_id in child.get("controls", [])
                    if ctrl_id in controls_by_id
                )
                inner.append(f'<div class="rad-row">{row_html}</div>')
            elif child.get("kind") == "control":
                ctrl_id = child.get("id", "")
                if ctrl_id in controls_by_id:
                    inner.append(_render_control(controls_by_id[ctrl_id], theme))
            elif child.get("kind") == "section":
                inner.append(_render_section(child["section"], controls_by_id, theme, False, False))
        return f'<section id="rad_card_{cid}" class="rad-card">{"".join(inner)}</section>'

    if stype == "grid":
        cols = int(sec.get("cols", 2))
        gap = int(sec.get("gap", 16))
        items_html: list[str] = []
        for child in sec.get("children", []):
            if child.get("kind") == "section":
                items_html.append(_render_section(child["section"], controls_by_id, theme, False, False))
            elif child.get("kind") == "control":
                ctrl_id = child.get("id", "")
                if ctrl_id in controls_by_id:
                    items_html.append(_render_control(controls_by_id[ctrl_id], theme))
        return f'<div class="rad-grid-container" style="--rad-grid-cols:{cols};gap:{gap}px;">{"".join(items_html)}</div>'

    if stype == "row":
        ctrl_ids = sec.get("controls", [])
        row_html = "".join(
            _render_control(controls_by_id[cid], theme)
            for cid in ctrl_ids
            if cid in controls_by_id
        )
        cls = "rad-row rad-bottom-bar" if is_last else "rad-row"
        return f'<div class="{cls}">{row_html}</div>'

    if stype == "tabs":
        raw_cid = sec.get("id", "tabs")
        cid = _esc(raw_cid)
        jcid = _js_str(raw_cid)
        tabs = sec.get("tabs", [])
        sel_idx = int(sec.get("selected_index", 0))
        tbtns = []
        tpanels = []
        for idx, tab in enumerate(tabs):
            is_sel = idx == sel_idx
            tid = f"{cid}_tab_{idx}"
            tbtns.append(
                f'<button type="button" role="tab" id="{tid}" aria-selected="{"true" if is_sel else "false"}" '
                f'onclick="window.SimpleGUI&&window.SimpleGUI.activateTab({jcid},{idx})">{_esc(tab.get("title", f"Tab {idx+1}"))}</button>'
            )
            panel_inner = "".join(
                _render_section(s, controls_by_id, theme, False, False)
                for s in tab.get("sections", [])
            )
            hid = "" if is_sel else " hidden"
            tidx = ' tabindex="0"' if is_sel else ""
            tpanels.append(
                f'<div role="tabpanel" aria-labelledby="{tid}"{tidx}{hid}><div class="sg-tabpanel-body">{panel_inner}</div></div>'
            )
        return (
            f'<div id="{cid}" class="sg-ctrl sg-tabs">'
            f'<div class="sg-tablist" role="tablist" aria-label="Tabs">{"".join(tbtns)}</div>'
            f'{"".join(tpanels)}</div>'
        )

    if stype == "standalone":
        ctrl_id = sec.get("id", "")
        if ctrl_id in controls_by_id:
            return _render_control(controls_by_id[ctrl_id], theme)
    return ""


def generate_window_html(win: Any, *, hosted_mode: bool = False, host_token: str | None = None) -> str:
    """Render the complete self-contained HTML5 document for `SimpleWindow`."""
    theme = get_theme(win.theme)
    bg = win.background_color or theme.get("background_color", "#161618")
    fg = win.font_color or theme.get("font_color", "#f5f5f7")
    is_dark = bool(theme.get("is_dark", not is_color_bright(bg)))
    accent = theme.get("accent_color", "#0a84ff")
    accent_2 = theme.get("secondary_accent", "#bf5af2")
    accent_fg = "#000000" if is_color_bright(accent) else "#ffffff"
    card_bg = theme.get("card_background") or ("#242426" if is_dark else "#ffffff")
    card_border = theme.get("card_border") or ("rgba(255,255,255,0.12)" if is_dark else "rgba(0,0,0,0.12)")
    input_bg = "rgba(15, 23, 42, 0.52)" if is_dark else "#ffffff"
    sb_track = "rgba(255,255,255,0.04)" if is_dark else "#eef2f6"
    sb_thumb = "rgba(255,255,255,0.22)" if is_dark else "rgba(15,23,42,0.26)"

    sem_vars = semantic_css_vars(theme.get("semantic_palette", {}))
    fx_mode = normalize_fx_mode(getattr(win, "effects", "full"))
    has_fx = bool(theme.get("fx"))
    fx_head = ""
    fx_attrs_str = ""
    if has_fx:
        safe_fx_vars = re.sub(r"</style", "", fx_css_vars(theme), flags=re.IGNORECASE)
        fx_head = f'<style id="simplegui-fx-vars">:root {{ {safe_fx_vars} }}</style>\n'
        if fx_mode != "off":
            fx_head += f'<style id="simplegui-fx-css">\n{get_fx_css()}\n</style>\n<script>{get_fx_pointer_js()}</script>\n'
        attrs_dict = fx_root_attrs(theme, fx_mode)
        fx_attrs_str = " " + " ".join(f'{_esc(k)}="{_esc(v)}"' for k, v in attrs_dict.items())

    controls_by_id: dict[str, dict[str, Any]] = {}
    docked_top: list[dict[str, Any]] = []
    docked_bottom: list[dict[str, Any]] = []
    absolute_ctrls: list[dict[str, Any]] = []
    for ctrl in win.controls:
        cid = str(ctrl.get("id", ""))
        controls_by_id[cid] = ctrl
        ctype = str(ctrl.get("control_type") or ctrl.get("type") or "").lower()
        if ctype in ("menu_bar", "toolbar") or ctrl.get("dock") == "top":
            docked_top.append(ctrl)
        elif ctype == "status_bar" or ctrl.get("dock") == "bottom":
            docked_bottom.append(ctrl)
        elif ctrl.get("_absolute"):
            absolute_ctrls.append(ctrl)

    docked_ids = {str(c.get("id", "")) for c in docked_top + docked_bottom + absolute_ctrls}

    sections = win._build_render_sections(exclude_ids=docked_ids)
    body_sections: list[str] = []
    total_sec = len(sections)
    for idx, sec in enumerate(sections):
        rendered = _render_section(sec, controls_by_id, theme, idx == 0, idx == total_sec - 1)
        if rendered:
            body_sections.append(rendered)

    top_html = "".join(_render_control(c, theme) for c in docked_top)
    bottom_html = "".join(_render_control(c, theme) for c in docked_bottom)
    abs_html = "".join(_render_control(c, theme) for c in absolute_ctrls)

    registered_shortcuts = [
        k[len("shortcut_"):]
        for k in win._event_handlers.keys()
        if k.startswith("shortcut_")
    ]
    custom_scripts_html = "\n".join(
        f"<script>\n{re.sub(r'</script', r'<\\/script', str(s), flags=re.IGNORECASE)}\n</script>"
        for s in getattr(win, "custom_scripts", [])
    )

    sgu_ids = [
        str(c.get("id", ""))
        for c in win.controls
        if c.get("_sgu_component") or "data-sgu=" in str(c.get("text", ""))
    ]
    ui_client_block = ""
    if sgu_ids:
        ui_bridge_js = (
            "(function(){var ids="
            + _safe_json(sgu_ids)
            + ';var kinds=["click","change","enter","select","close","open","confirm","cancel","finish","nodeClick","edgeClick","send","stop","crop"];'
            + 'ids.forEach(function(cid){kinds.forEach(function(k){'
            + 'if(!window["on_"+cid+"_"+k]){window["on_"+cid+"_"+k]=function(val){window.sgEmit&&window.sgEmit(cid,k,val);};}'
            + "});});})();"
        )
        ui_client_block = f"<script>{ui_bridge_js}</script>\n{get_ui_client_html()}\n"

    color_scheme_css = "dark" if is_dark else "light"
    pad = int(getattr(win, "padding", 18))
    gap = int(getattr(win, "spacing", 12))

    return f"""<!DOCTYPE html>
<html lang="en"{fx_attrs_str}>
<head>
<meta charset="utf-8">
<meta name="viewport" content="width=device-width, initial-scale=1">
<meta name="color-scheme" content="dark light">
<title>{_esc(win.title)}</title>
<style id="sg-theme-vars">
:root {{
  color-scheme: {color_scheme_css};
  --bg: {_esc(bg)};
  --fg: {_esc(fg)};
  --theme-fg: var(--fg);
  --theme-muted: color-mix(in srgb, var(--fg) 62%, transparent);
  --accent: {_esc(accent)};
  --accent-2: {_esc(accent_2)};
  --accent-fg: {_esc(accent_fg)};
  --btn-fg: var(--accent-fg);
  --card-bg: {_esc(card_bg)};
  --card-border: {_esc(card_border)};
  --input-bg: {_esc(input_bg)};
  --input-border: var(--card-border);
  --sg-hairline: var(--card-border);
  --sg-hairline-strong: color-mix(in srgb, var(--fg) 22%, transparent);
  --sg-radius-md: 8px;
  --sg-radius-lg: 12px;
  --sg-shadow-xs: 0 1px 2px rgba(0, 0, 0, 0.18);
  --sg-shadow-sm: 0 2px 6px rgba(0, 0, 0, 0.22);
  --sg-shadow-md: 0 6px 18px rgba(0, 0, 0, 0.28);
  --sg-shadow-lg: 0 16px 40px rgba(0, 0, 0, 0.4);
  --sg-focus-ring: 0 0 0 2px var(--accent);
  --sg-focus-glow: 0 0 0 3px color-mix(in srgb, var(--accent) 28%, transparent);
  --sg-specular-card: inset 0 1px 0 rgba(255, 255, 255, 0.06);
  --sg-specular-top: rgba(255, 255, 255, 0.08);
  --scrollbar-track: {_esc(sb_track)};
  --scrollbar-thumb: {_esc(sb_thumb)};
  accent-color: var(--accent);
  scrollbar-color: var(--scrollbar-thumb) var(--scrollbar-track);
  {sem_vars}
}}
@supports not (scrollbar-color: auto) {{
  ::-webkit-scrollbar {{ width: 10px; height: 10px; }}
  ::-webkit-scrollbar-track {{ background: var(--scrollbar-track); }}
  ::-webkit-scrollbar-thumb {{ background: var(--scrollbar-thumb); border-radius: 999px; }}
}}
</style>
{fx_head}
<style id="sg-base-styles">
*, *::before, *::after {{ box-sizing: border-box; }}
html, body {{
  margin: 0;
  padding: 0;
  min-height: 100%;
  background: var(--bg);
  color: var(--fg);
  font-family: -apple-system, BlinkMacSystemFont, "SF Pro Text", "Segoe UI", Inter, Roboto, sans-serif;
  font-size: 13.5px;
  line-height: 1.45;
  overflow-x: hidden;
}}
#rad_responsive_root {{
  display: flex;
  flex-direction: column;
  gap: {gap}px;
  padding: {pad}px;
  width: 100%;
  max-width: 100%;
  padding-bottom: {"46px" if bottom_html else f"{pad}px"};
}}
.rad-grid-container {{
  display: grid;
  grid-template-columns: repeat(var(--rad-grid-cols, 2), minmax(0, 1fr));
  width: 100%;
  align-items: stretch;
}}
@media (max-width: 768px) {{
  .rad-grid-container {{ grid-template-columns: 1fr !important; }}
}}
.rad-grid-container > * {{ min-width: 0; }}
.rad-card {{
  background: var(--card-bg);
  border: 1px solid var(--card-border);
  border-radius: 12px;
  padding: 14px 16px;
  display: flex;
  flex-direction: column;
  gap: 10px;
  min-width: 0;
  box-shadow: 0 4px 16px rgba(0, 0, 0, 0.14);
}}
.rad-card-header {{
  font-size: 11.5px;
  font-weight: 700;
  color: var(--accent);
  text-transform: uppercase;
  letter-spacing: 0.65px;
}}
.rad-card-subtitle {{
  font-size: 11.5px;
  opacity: 0.72;
  margin-top: -6px;
}}
.rad-row {{
  display: flex;
  flex-wrap: wrap;
  align-items: center;
  gap: 8px;
  width: 100%;
}}
.rad-bottom-bar {{
  border-top: 1px solid var(--card-border);
  padding-top: 10px;
}}
.sg-heading {{ margin: 0; font-size: 21px; font-weight: 750; letter-spacing: -0.02em; }}
.sg-subheading {{ margin: 2px 0; font-size: 15.5px; font-weight: 700; }}
.sg-subtitle, .sg-caption {{ margin: 0; font-size: 12px; opacity: 0.76; }}
.sg-section-header {{ border-bottom: 1px solid var(--card-border); padding-bottom: 6px; }}
.sg-section-title {{ font-size: 14px; font-weight: 700; }}
.sg-divider {{ border: 0; border-top: 1px solid var(--card-border); width: 100%; margin: 4px 0; }}
.sg-btn {{
  display: inline-flex;
  align-items: center;
  justify-content: center;
  gap: 6px;
  padding: 7px 14px;
  border-radius: 8px;
  border: 1px solid var(--card-border);
  background: var(--accent);
  color: var(--accent-fg);
  font-size: 13px;
  font-weight: 600;
  cursor: pointer;
  white-space: nowrap;
  transition: filter 0.14s, transform 0.08s;
}}
.sg-btn:hover:not(:disabled) {{ filter: brightness(1.08); }}
.sg-btn:active:not(:disabled) {{ transform: translateY(1px); }}
.sg-btn:disabled {{ opacity: 0.5; cursor: not-allowed; }}
.sg-btn--danger.sg-btn--solid  {{ background: var(--danger); color: var(--danger-on); border-color: transparent; }}
.sg-btn--warning.sg-btn--solid {{ background: var(--warning); color: var(--warning-on); border-color: transparent; }}
.sg-btn--success.sg-btn--solid {{ background: var(--success); color: var(--success-on); border-color: transparent; }}
.sg-btn--info.sg-btn--solid    {{ background: var(--info); color: var(--info-on); border-color: transparent; }}
.sg-btn--danger.sg-btn--soft   {{ background: var(--danger-soft); color: var(--danger-text); border-color: var(--danger-border); }}
.sg-btn--warning.sg-btn--soft  {{ background: var(--warning-soft); color: var(--warning-text); border-color: var(--warning-border); }}
.sg-btn--success.sg-btn--soft  {{ background: var(--success-soft); color: var(--success-text); border-color: var(--success-border); }}
.sg-btn--info.sg-btn--soft     {{ background: var(--info-soft); color: var(--info-text); border-color: var(--info-border); }}
.sg-btn--outline {{ background: transparent !important; color: var(--fg); }}
.sg-input, .sg-select, .sg-textarea {{
  background: var(--input-bg);
  color: var(--fg);
  border: 1px solid var(--card-border);
  border-radius: 8px;
  padding: 7px 10px;
  font-size: 13px;
  font-family: inherit;
  min-width: 100px;
}}
.sg-input:focus, .sg-select:focus, .sg-textarea:focus {{
  outline: 2px solid color-mix(in srgb, var(--accent) 55%, transparent);
  outline-offset: 1px;
}}
.sg-animated-input {{ transition: width 0.2s ease, box-shadow 0.2s ease; }}
.sg-animated-input:focus {{ box-shadow: 0 0 0 3px color-mix(in srgb, var(--accent) 28%, transparent); }}
.sg-textarea {{ min-height: 76px; resize: vertical; width: 100%; }}
.sg-listbox {{
  background: var(--input-bg);
  color: var(--fg);
  border: 1px solid var(--card-border);
  border-radius: 8px;
  padding: 4px;
  font-family: inherit;
  font-size: 13px;
}}
.sg-form-row {{
  display: flex;
  align-items: center;
  gap: 10px;
  width: 100%;
  flex-wrap: wrap;
}}
.sg-form-row--top {{ align-items: flex-start; }}
.sg-form-label {{
  width: 140px;
  flex: 0 0 140px;
  font-size: 12.5px;
  font-weight: 600;
  opacity: 0.9;
}}
.sg-check-wrap, .sg-switch-wrap {{
  display: inline-flex;
  align-items: center;
  gap: 8px;
  cursor: pointer;
  user-select: none;
}}
.sg-switch-input {{
  position: absolute;
  opacity: 0;
  width: 1px;
  height: 1px;
}}
.sg-switch-track {{
  width: 38px;
  height: 22px;
  border-radius: 999px;
  background: rgba(128,128,128,0.38);
  position: relative;
  transition: background 0.16s;
  flex: 0 0 auto;
}}
.sg-switch-thumb {{
  position: absolute;
  top: 3px;
  left: 3px;
  width: 16px;
  height: 16px;
  border-radius: 50%;
  background: #ffffff;
  transition: transform 0.16s;
}}
.sg-switch-input:checked + .sg-switch-track {{ background: var(--accent); }}
.sg-switch-input:checked + .sg-switch-track .sg-switch-thumb {{ transform: translateX(16px); }}
.sg-segmented {{
  display: inline-flex;
  border: 1px solid var(--card-border);
  border-radius: 8px;
  overflow: hidden;
  background: var(--input-bg);
}}
.sg-seg-btn {{
  border: 0;
  background: transparent;
  color: inherit;
  padding: 6px 12px;
  cursor: pointer;
  font-size: 12.5px;
  font-weight: 600;
}}
.sg-seg-btn[data-active="true"] {{
  background: var(--accent);
  color: var(--accent-fg);
}}
.sg-slider-wrap {{ display: inline-flex; align-items: center; gap: 8px; }}
.sg-slider-val {{ font-variant-numeric: tabular-nums; font-size: 12.5px; font-weight: 600; min-width: 28px; }}
.sg-stepper-wrap {{ display: inline-flex; align-items: center; border: 1px solid var(--card-border); border-radius: 8px; overflow: hidden; background: var(--input-bg); }}
.sg-step-btn {{ width: 28px; height: 30px; border: 0; background: transparent; color: inherit; cursor: pointer; font-weight: 700; }}
.sg-step-btn:hover {{ background: rgba(128,128,128,0.16); }}
.sg-stepper-input {{ width: 64px; border: 0; background: transparent; color: inherit; text-align: center; font-size: 13px; }}
.sg-progress-wrap {{ display: flex; align-items: center; gap: 8px; flex: 0 0 auto; width: 100%; min-width: 180px; }}
.rad-row > .sg-progress-wrap {{ flex: 1 1 180px; width: auto; }}
.sg-inline-edit {{
  background: var(--input-bg);
  color: var(--fg);
  border: 1px solid var(--card-border);
  border-radius: 6px;
  padding: 5px 9px;
  font-size: 13px;
  font-family: inherit;
}}
.sg-inline-edit:focus {{
  outline: 2px solid color-mix(in srgb, var(--accent) 55%, transparent);
  outline-offset: 1px;
}}
.sg-nav-rail {{
  display: flex;
  flex-wrap: wrap;
  gap: 6px;
  align-items: center;
}}
.sg-nav-rail-item {{
  display: inline-flex;
  align-items: center;
  gap: 6px;
  padding: 6px 10px;
  border-radius: 8px;
  border: 1px solid var(--card-border);
  background: rgba(128,128,128,0.08);
  color: var(--fg);
  cursor: pointer;
  font-size: 12.5px;
  font-weight: 600;
}}
.sg-nav-rail-item:hover {{ background: rgba(128,128,128,0.16); }}
.sg-img-btn-icon {{ width: 18px; height: 18px; object-fit: contain; border-radius: 3px; }}
.sg-progress {{ flex: 1 1 auto; height: 10px; }}
.sg-progress-pct {{ font-size: 12px; font-weight: 600; font-variant-numeric: tabular-nums; }}
.sg-badge {{
  display: inline-flex;
  align-items: center;
  padding: 3px 9px;
  border-radius: 999px;
  font-size: 11.5px;
  font-weight: 600;
  border: 1px solid transparent;
}}
.sg-badge--info    {{ background: var(--info-soft); color: var(--info-text); border-color: var(--info-border); }}
.sg-badge--success {{ background: var(--success-soft); color: var(--success-text); border-color: var(--success-border); }}
.sg-badge--warning {{ background: var(--warning-soft); color: var(--warning-text); border-color: var(--warning-border); }}
.sg-badge--error   {{ background: var(--danger-soft); color: var(--danger-text); border-color: var(--danger-border); }}
.sg-callout {{
  padding: 10px 14px;
  border-radius: 10px;
  border: 1px solid var(--card-border);
  border-left-width: 5px;
}}
.sg-callout--info    {{ background: var(--info-soft); border-left-color: var(--info); }}
.sg-callout--success {{ background: var(--success-soft); border-left-color: var(--success); }}
.sg-callout--warning {{ background: var(--warning-soft); border-left-color: var(--warning); }}
.sg-callout--error   {{ background: var(--danger-soft); border-left-color: var(--danger); }}
.sg-callout-title {{ font-weight: 700; margin-bottom: 3px; }}
.sg-hero {{
  padding: 16px 18px;
  border-radius: 12px;
  border: 1px solid var(--card-border);
  background: linear-gradient(135deg, color-mix(in srgb, var(--accent) 18%, var(--card-bg)), var(--card-bg));
}}
.sg-hero-title {{ margin: 6px 0 4px 0; font-size: 18px; }}
.sg-hero-sub {{ margin: 0; opacity: 0.84; }}
.sg-table-wrapper {{
  width: 100%;
  max-height: 320px;
  overflow: auto;
  border: 1px solid var(--card-border);
  border-radius: 10px;
  background: var(--card-bg);
  container-type: inline-size;
}}
.sg-table {{
  width: 100%;
  border-collapse: separate;
  border-spacing: 0;
  font-size: 12.5px;
}}
.sg-table thead {{
  position: sticky;
  inset-block-start: 0;
  z-index: 1;
  background: var(--card-bg);
}}
.sg-table th, .sg-table td {{
  padding: 8px 11px;
  text-align: left;
  border-bottom: 1px solid var(--card-border);
  white-space: nowrap;
}}
.sg-table th {{
  font-weight: 700;
  font-size: 11.5px;
  text-transform: uppercase;
  letter-spacing: 0.04em;
  color: var(--accent);
  cursor: pointer;
}}
.sg-table tbody tr:hover {{ background: rgba(128,128,128,0.09); }}
.sg-table tbody tr[data-selected="true"] {{ background: color-mix(in srgb, var(--accent) 18%, transparent); }}
.sg-tablist {{
  display: flex;
  flex-wrap: nowrap;
  overflow-x: auto;
  gap: 4px;
  border-bottom: 1px solid var(--card-border);
}}
.sg-tablist [role="tab"] {{
  flex: none;
  position: relative;
  border: 0;
  background: transparent;
  color: inherit;
  padding: 9px 14px;
  font-size: 13px;
  font-weight: 600;
  cursor: pointer;
  opacity: 0.78;
}}
.sg-tablist [role="tab"][aria-selected="true"] {{
  opacity: 1;
  color: var(--accent);
}}
.sg-tablist [role="tab"][aria-selected="true"]::after {{
  content: "";
  position: absolute;
  inset: auto 0 0;
  border-block-end: 3px solid var(--accent);
}}
.sg-tabpanel-body {{ padding: 12px 0 4px 0; display: flex; flex-direction: column; gap: 10px; }}
.sg-console, .sg-code-pre {{
  margin: 0;
  padding: 10px 12px;
  border-radius: 8px;
  border: 1px solid var(--card-border);
  background: rgba(2, 6, 23, 0.45);
  font-family: ui-monospace, SFMono-Regular, Menlo, Monaco, Consolas, monospace;
  font-size: 12px;
  overflow: auto;
  max-height: 220px;
  white-space: pre-wrap;
}}
.sg-code-box {{ border: 1px solid var(--card-border); border-radius: 10px; overflow: hidden; }}
.sg-code-hdr {{ display: flex; justify-content: space-between; align-items: center; padding: 6px 10px; font-size: 11.5px; font-weight: 600; border-bottom: 1px solid var(--card-border); }}
.sg-code-copy {{ border: 1px solid var(--card-border); background: transparent; color: inherit; border-radius: 6px; padding: 2px 8px; cursor: pointer; font-size: 11px; }}
.sg-code-editor {{ width: 100%; min-height: 150px; padding: 10px; border-radius: 8px; border: 1px solid var(--card-border); background: rgba(2,6,23,0.45); color: var(--fg); font-family: ui-monospace, SFMono-Regular, Menlo, monospace; font-size: 12px; }}
.sg-donut-card {{ display: inline-flex; align-items: center; gap: 12px; padding: 8px 12px; border: 1px solid var(--card-border); border-radius: 10px; }}
.sg-donut-title {{ font-weight: 700; font-size: 13px; }}
.sg-donut-sub {{ font-size: 11.5px; opacity: 0.72; }}
.sg-stat-grid {{ display: grid; grid-template-columns: repeat(auto-fit, minmax(140px, 1fr)); gap: 10px; width: 100%; }}
.sg-stat-item {{ padding: 10px 12px; border-radius: 10px; border: 1px solid var(--card-border); background: rgba(128,128,128,0.05); }}
.sg-stat-head {{ display: flex; justify-content: space-between; align-items: center; }}
.sg-stat-label {{ font-size: 11.5px; opacity: 0.75; font-weight: 600; }}
.sg-stat-val {{ font-size: 20px; font-weight: 750; margin-top: 2px; }}
.sg-stat-sub {{ font-size: 11.5px; opacity: 0.72; }}
.sg-feed {{ display: flex; flex-direction: column; gap: 6px; max-height: 160px; overflow-y: auto; }}
.sg-feed-item {{ display: flex; gap: 10px; font-size: 12.5px; padding: 5px 8px; border-radius: 6px; background: rgba(128,128,128,0.06); }}
.sg-feed-time {{ font-family: ui-monospace, monospace; opacity: 0.7; flex: 0 0 auto; }}
.sg-chat-thread {{ display: flex; flex-direction: column; gap: 8px; max-height: 220px; overflow-y: auto; padding: 8px; border: 1px solid var(--card-border); border-radius: 10px; }}
.sg-chat-msg {{ padding: 8px 10px; border-radius: 8px; background: rgba(128,128,128,0.09); }}
.sg-chat-msg--user {{ background: color-mix(in srgb, var(--accent) 16%, transparent); align-self: flex-end; max-width: 85%; }}
.sg-chat-role {{ font-size: 10.5px; font-weight: 700; text-transform: uppercase; opacity: 0.65; margin-bottom: 2px; }}
.sg-composer {{ display: flex; gap: 8px; align-items: flex-end; width: 100%; }}
.sg-composer-input {{ min-height: 44px; flex: 1 1 auto; }}
.sg-kanban {{ display: grid; grid-template-columns: repeat(auto-fit, minmax(170px, 1fr)); gap: 10px; width: 100%; }}
.sg-kanban-col {{ border: 1px solid var(--card-border); border-radius: 10px; padding: 8px; background: rgba(128,128,128,0.04); display: flex; flex-direction: column; gap: 6px; }}
.sg-kanban-col-hdr {{ font-size: 12px; font-weight: 700; color: var(--accent); }}
.sg-kanban-card {{ padding: 8px; border-radius: 8px; border: 1px solid var(--card-border); background: var(--card-bg); cursor: pointer; font-size: 12.5px; }}
.sg-menubar {{ display: flex; gap: 4px; padding: 4px 12px; border-bottom: 1px solid var(--card-border); background: var(--card-bg); position: sticky; top: 0; z-index: 50; }}
.sg-menu-group {{ position: relative; }}
.sg-menu-trigger {{ background: transparent; border: 0; color: inherit; padding: 4px 10px; border-radius: 6px; cursor: pointer; font-size: 12.5px; font-weight: 600; }}
.sg-menu-trigger:hover {{ background: rgba(128,128,128,0.14); }}
.sg-menu-dropdown {{ position: absolute; left: 0; top: 100%; min-width: 190px; background: var(--card-bg); border: 1px solid var(--card-border); border-radius: 8px; padding: 4px; box-shadow: 0 12px 30px rgba(0,0,0,0.35); z-index: 90; display: flex; flex-direction: column; }}
.sg-menu-dropdown[hidden] {{ display: none; }}
.sg-menu-item {{ background: transparent; border: 0; color: inherit; text-align: left; padding: 6px 10px; border-radius: 6px; cursor: pointer; font-size: 12.5px; }}
.sg-menu-item:hover {{ background: var(--accent); color: var(--accent-fg); }}
.sg-menu-sep {{ border: 0; border-top: 1px solid var(--card-border); margin: 4px 0; }}
.sg-toolbar {{ display: flex; flex-wrap: wrap; gap: 6px; padding: 6px 12px; border-bottom: 1px solid var(--card-border); background: var(--card-bg); }}
.sg-tb-btn {{ background: rgba(128,128,128,0.1); border: 1px solid var(--card-border); color: inherit; padding: 4px 10px; border-radius: 6px; cursor: pointer; font-size: 12px; }}
.sg-statusbar {{ position: fixed; bottom: 0; left: 0; right: 0; padding: 5px 14px; font-size: 11.5px; background: var(--card-bg); border-top: 1px solid var(--card-border); z-index: 40; }}
.sg-swatch-row {{ display: flex; gap: 8px; flex-wrap: wrap; }}
.sg-swatch {{ width: 26px; height: 26px; border-radius: 999px; border: 2px solid transparent; cursor: pointer; }}
.sg-swatch[data-active="true"] {{ border-color: var(--fg); transform: scale(1.08); }}
.sg-context-menu {{ position: fixed; z-index: 99999; min-width: 170px; background: var(--card-bg); border: 1px solid var(--card-border); border-radius: 8px; padding: 4px; box-shadow: 0 12px 32px rgba(0,0,0,0.42); display: flex; flex-direction: column; }}
.sg-context-menu[hidden] {{ display: none; }}
.sg-flash {{ animation: sg-flash-anim 0.65s ease; }}
@keyframes sg-flash-anim {{ 0% {{ box-shadow: 0 0 0 3px var(--accent); }} 100% {{ box-shadow: none; }} }}
.sg-link {{ color: var(--accent); text-decoration: none; font-weight: 600; }}
.sg-link:hover {{ text-decoration: underline; }}
.sg-list-group {{ display: flex; flex-direction: column; border: 1px solid var(--card-border); border-radius: 8px; overflow: hidden; width: 100%; }}
.sg-list-group-item {{ display: flex; justify-content: space-between; align-items: center; padding: 8px 12px; background: transparent; border: 0; border-bottom: 1px solid var(--card-border); color: inherit; cursor: pointer; text-align: left; }}
.sg-list-group-item:last-child {{ border-bottom: 0; }}
.sg-list-group-item:hover {{ background: rgba(128,128,128,0.1); }}
.sg-count-pill {{ font-size: 11px; padding: 2px 7px; border-radius: 999px; background: rgba(128,128,128,0.18); }}
.sg-pin-wrap {{ display: flex; gap: 8px; }}
.sg-pin-box {{ width: 38px !important; min-width: 38px !important; text-align: center; font-weight: 700; font-size: 16px; }}
.sg-diff-grid {{ display: grid; grid-template-columns: 1fr 1fr; gap: 8px; width: 100%; }}
.sg-tree-list {{ list-style: none; padding-left: 14px; margin: 2px 0; }}
.sg-tree-node {{ background: transparent; border: 0; color: inherit; padding: 3px 6px; border-radius: 5px; cursor: pointer; }}
.sg-tree-node:hover {{ background: rgba(128,128,128,0.12); }}
.sg-wave {{ display: flex; align-items: flex-end; gap: 3px; height: 48px; padding: 6px 10px; border: 1px solid var(--card-border); border-radius: 8px; background: rgba(128,128,128,0.06); }}
.sg-wave-bar {{ flex: 1 1 0; min-width: 3px; border-radius: 2px; background: var(--accent); opacity: 0.85; }}
.sg-dropzone {{ border: 2px dashed var(--card-border); border-radius: 10px; padding: 18px; text-align: center; cursor: pointer; background: rgba(128,128,128,0.05); }}
.sg-dropzone:hover {{ border-color: var(--accent); background: color-mix(in srgb, var(--accent) 10%, transparent); }}
.sg-stars {{ display: inline-flex; gap: 4px; align-items: center; }}
.sg-star-btn {{ background: transparent; border: 0; font-size: 20px; cursor: pointer; color: var(--fg); opacity: 0.4; padding: 0 2px; }}
.sg-star-btn[data-active="true"] {{ color: #fbbf24; opacity: 1; }}
.sg-chips {{ display: flex; flex-wrap: wrap; gap: 6px; align-items: center; }}
.sg-chip-btn {{ border: 1px solid var(--card-border); background: rgba(128,128,128,0.1); color: var(--fg); border-radius: 999px; padding: 4px 11px; font-size: 12px; cursor: pointer; }}
.sg-chip-btn[data-active="true"] {{ background: var(--accent); color: var(--accent-fg); border-color: transparent; }}
.sg-tag-box {{ display: flex; flex-wrap: wrap; gap: 6px; align-items: center; padding: 6px 8px; border: 1px solid var(--card-border); border-radius: 8px; background: var(--input-bg); }}
.sg-tag-pill {{ display: inline-flex; align-items: center; gap: 5px; padding: 2px 8px; border-radius: 999px; background: color-mix(in srgb, var(--accent) 20%, transparent); color: var(--fg); font-size: 12px; }}
.sg-timeline {{ display: flex; flex-direction: column; gap: 8px; border-left: 2px solid var(--accent); padding-left: 12px; margin-left: 6px; max-height: 220px; overflow-y: auto; }}
.sg-timeline-item {{ font-size: 12.5px; }}
.sg-split {{ display: grid; grid-template-columns: 1fr 1fr; gap: 12px; }}
.sg-split-pane {{ border: 1px solid var(--card-border); border-radius: 8px; padding: 10px 12px; background: var(--card-bg); }}
.sg-http-card {{ border: 1px solid var(--card-border); border-radius: 10px; padding: 10px 12px; background: var(--card-bg); display: flex; flex-direction: column; gap: 6px; }}
.sg-profile-card {{ display: flex; align-items: center; gap: 12px; padding: 12px; border: 1px solid var(--card-border); border-radius: 10px; background: var(--card-bg); }}
.sg-kbd {{ display: inline-block; padding: 2px 6px; border: 1px solid var(--card-border); border-radius: 5px; font-family: ui-monospace, monospace; font-size: 11px; background: rgba(128,128,128,0.14); }}
.sg-modal-box {{ border: 1px solid var(--card-border); border-radius: 12px; padding: 14px; background: var(--card-bg); box-shadow: 0 12px 32px rgba(0,0,0,0.28); }}
.sg-html-view {{ width: 100%; max-width: 100% !important; min-width: 0; box-sizing: border-box; }}
.sg-html-view > .sgu, .sg-html-view .sgu-aid-card, .sg-html-view .sgu-gv-card {{ max-width: 100%; box-sizing: border-box; }}
@keyframes sg-shake-anim {{ 0%,100% {{ transform: translateX(0); }} 20% {{ transform: translateX(-8px); }} 40% {{ transform: translateX(8px); }} 60% {{ transform: translateX(-5px); }} 80% {{ transform: translateX(5px); }} }}
.sg-shake {{ animation: sg-shake-anim 0.36s ease; }}
</style>
</head>
<body>
{top_html}
<main id="rad_responsive_root">
{"".join(body_sections)}
{abs_html}
</main>
{bottom_html}
<div id="sg-context-menu" class="sg-context-menu" hidden></div>
{DIALOG_CLIENT_HTML}
<script>
(function() {{
  var IS_HOSTED = {"true" if hosted_mode else "false"};
  var SG_TOKEN = {_safe_json(host_token or getattr(win, "_host_token", "") or "")};
  var pendingCalls = [];

  function dispatchBridgeCall(method, args) {{
    if (!IS_HOSTED && window.pywebview && window.pywebview.api && typeof window.pywebview.api.invoke === "function") {{
      return window.pywebview.api.invoke(method, JSON.stringify(args || []));
    }}
    if (IS_HOSTED) {{
      var hdrs = {{ "Content-Type": "application/json" }};
      if (SG_TOKEN) hdrs["X-SG-Token"] = SG_TOKEN;
      return fetch("/__sg_rpc", {{
        method: "POST",
        headers: hdrs,
        body: JSON.stringify({{ name: method, args: args || [] }})
      }}).then(function(r) {{ return r.json(); }}).catch(function() {{ return null; }});
    }}
    return new Promise(function(resolve) {{
      pendingCalls.push({{ method: method, args: args || [], resolve: resolve }});
    }});
  }}

  window.addEventListener("pywebviewready", function() {{
    var q = pendingCalls.splice(0, pendingCalls.length);
    q.forEach(function(item) {{
      dispatchBridgeCall(item.method, item.args).then(item.resolve);
    }});
  }});

  window.__sgInvoke = dispatchBridgeCall;
  window.sgEmit = function(controlId, eventName, value) {{
    return dispatchBridgeCall("handleControlEventIPC", [controlId, eventName, value]);
  }};

  window.handleDialogResultIPC = function(reqId, payload) {{
    return dispatchBridgeCall("handleDialogResultIPC", [reqId, payload]);
  }};

  if (IS_HOSTED && typeof window.EventSource === "function") {{
    try {{
      var evUrl = "/__sg_events" + (SG_TOKEN ? ("?token=" + encodeURIComponent(SG_TOKEN)) : "");
      var es = new EventSource(evUrl);
      es.onmessage = function(ev) {{
        try {{
          var msg = JSON.parse(ev.data);
          if (msg && msg.t === "eval" && msg.code) {{
            (0, eval)(msg.code);
          }}
        }} catch (e) {{ console.error(e); }}
      }};
    }} catch (e) {{}}
  }}

  var lastSync = {{}};
  var debounceTimers = {{}};
  function emitChange(el) {{
    if (!el || !el.id) return;
    if (debounceTimers[el.id]) {{
      clearTimeout(debounceTimers[el.id]);
      delete debounceTimers[el.id];
    }}
    var val;
    if (el.tagName === "SELECT" && el.multiple) {{
      val = Array.from(el.selectedOptions).map(function(o) {{ return o.value; }});
    }} else if (el.type === "checkbox") {{
      val = Boolean(el.checked);
    }} else {{
      val = el.value;
    }}
    var sig = JSON.stringify(val);
    var now = Date.now();
    if (lastSync[el.id] && lastSync[el.id].sig === sig && (now - lastSync[el.id].at) < 80) return;
    lastSync[el.id] = {{ sig: sig, at: now }};
    window.sgEmit(el.id, "change", val);
  }}

  document.addEventListener("input", function(e) {{
    var t = e.target;
    if (t && t.id && (t.tagName === "INPUT" || t.tagName === "TEXTAREA")) {{
      if (debounceTimers[t.id]) clearTimeout(debounceTimers[t.id]);
      debounceTimers[t.id] = setTimeout(function() {{ emitChange(t); }}, 100);
    }}
  }});
  document.addEventListener("change", function(e) {{
    var t = e.target;
    if (t && t.id && (t.tagName === "INPUT" || t.tagName === "TEXTAREA" || t.tagName === "SELECT")) emitChange(t);
  }});
  document.addEventListener("click", function(e) {{
    var active = document.activeElement;
    if (active && active.id && (active.tagName === "INPUT" || active.tagName === "TEXTAREA")) {{
      emitChange(active);
    }}
    var anchor = e.target && e.target.closest ? e.target.closest("a") : null;
    if (anchor && anchor.href) {{
      var href = anchor.getAttribute("href") || "";
      if (href.startsWith("http://") || href.startsWith("https://") || href.startsWith("mailto:")) {{
        e.preventDefault();
        dispatchBridgeCall("openUrl", [href]);
      }}
    }}
    var ctx = document.getElementById("sg-context-menu");
    if (ctx && !ctx.hidden && (!e.target || !ctx.contains(e.target))) ctx.hidden = true;
  }}, {{ capture: true }});

  var shortcuts = {_safe_json(registered_shortcuts)};
  document.addEventListener("keydown", function(e) {{
    if (e.isComposing || e.keyCode === 229) return;
    if (e.key === "Enter") {{
      var t = e.target;
      if (t && t.id && t.tagName === "INPUT") {{
        emitChange(t);
        window.sgEmit(t.id, "enter", t.value);
      }}
    }}
    if (Array.isArray(shortcuts) && shortcuts.length > 0) {{
      var raw = String(e.key || "").toLowerCase();
      if (raw === " ") raw = "space";
      else if (raw === "esc") raw = "escape";
      var mods = [];
      if (e.ctrlKey) mods.push("ctrl");
      if (e.altKey) mods.push("alt");
      if (e.shiftKey) mods.push("shift");
      if (e.metaKey) mods.push("meta");
      var chord = mods.concat([raw]).join("+");
      if (shortcuts.indexOf(chord) >= 0) {{
        e.preventDefault();
        dispatchBridgeCall("handleShortcutIPC", [chord]);
      }}
    }}
  }}, {{ capture: true }});

  document.addEventListener("contextmenu", function(e) {{
    var target = e.target && e.target.closest ? e.target.closest("[data-context-menu]") : null;
    var items = null;
    var ctrlId = "__global__";
    if (target) {{
      try {{ items = JSON.parse(target.getAttribute("data-context-menu") || "[]"); }} catch (err) {{}}
      ctrlId = target.getAttribute("data-ctrl-id") || "__global__";
    }} else if (Array.isArray(window.globalContextMenuItems) && window.globalContextMenuItems.length > 0) {{
      items = window.globalContextMenuItems;
    }}
    if (!Array.isArray(items) || items.length === 0) return;
    e.preventDefault();
    var menu = document.getElementById("sg-context-menu");
    menu.innerHTML = "";
    items.forEach(function(item) {{
      if (item === "---") {{
        var hr = document.createElement("hr");
        hr.className = "sg-menu-sep";
        menu.appendChild(hr);
        return;
      }}
      var btn = document.createElement("button");
      btn.type = "button";
      btn.className = "sg-menu-item";
      btn.textContent = item;
      btn.addEventListener("click", function() {{
        menu.hidden = true;
        if (ctrlId === "__global__") dispatchBridgeCall("handleGlobalContextMenuIPC", [item]);
        else window.sgEmit(ctrlId, "rightclick", item);
      }});
      menu.appendChild(btn);
    }});
    menu.style.left = Math.min(e.clientX, window.innerWidth - 190) + "px";
    menu.style.top = Math.min(e.clientY, window.innerHeight - 200) + "px";
    menu.hidden = false;
  }});

  window.SimpleGUI = {{
    applyTheme: function(t) {{
      if (!t) return;
      var root = document.documentElement;
      root.style.colorScheme = t.is_dark ? "dark" : "light";
      root.style.setProperty("--bg", t.background_color);
      root.style.setProperty("--fg", t.font_color);
      root.style.setProperty("--theme-fg", t.font_color);
      root.style.setProperty("--accent", t.accent_color);
      if (t.accent_color && typeof t.accent_color === "string" && t.accent_color[0] === "#") {{
        var hex = t.accent_color.slice(1);
        if (hex.length === 3) hex = hex[0]+hex[0]+hex[1]+hex[1]+hex[2]+hex[2];
        if (hex.length === 6) {{
          var r = parseInt(hex.slice(0,2), 16), g = parseInt(hex.slice(2,4), 16), b = parseInt(hex.slice(4,6), 16);
          var lum = (0.299*r + 0.587*g + 0.114*b) / 255;
          root.style.setProperty("--accent-fg", lum > 0.58 ? "#000000" : "#ffffff");
        }}
      }}
      root.style.setProperty("--accent-2", t.secondary_accent || t.accent_color);
      root.style.setProperty("--card-bg", t.card_background);
      root.style.setProperty("--card-border", t.card_border);
      root.style.setProperty("--input-border", t.card_border);
      root.style.setProperty("--sg-hairline", t.card_border);
      root.style.setProperty("--input-bg", t.is_dark ? "rgba(15, 23, 42, 0.52)" : "#ffffff");
      var sem = t.semantic_palette || {{}};
      ["danger", "warning", "success", "info"].forEach(function(k) {{
        var tok = sem[k];
        if (!tok) return;
        root.style.setProperty("--" + k, tok.solid);
        root.style.setProperty("--" + k + "-on", tok.on);
        root.style.setProperty("--" + k + "-text", tok.text);
        root.style.setProperty("--" + k + "-soft", tok.soft);
        root.style.setProperty("--" + k + "-border", tok.border);
      }});
    }},
    activateTab: function(tabsId, idx) {{
      var root = document.getElementById(tabsId);
      if (!root) return;
      var btns = Array.from(root.querySelectorAll('[role="tab"]')).filter(function(el) {{ return el.closest(".sg-tabs") === root; }});
      var panels = Array.from(root.querySelectorAll('[role="tabpanel"]')).filter(function(el) {{ return el.closest(".sg-tabs") === root; }});
      btns.forEach(function(b, i) {{ b.setAttribute("aria-selected", i === idx ? "true" : "false"); }});
      panels.forEach(function(p, i) {{
        if (i === idx) {{ p.removeAttribute("hidden"); p.setAttribute("tabindex", "0"); }}
        else {{ p.setAttribute("hidden", ""); p.removeAttribute("tabindex"); }}
      }});
      window.sgEmit(tabsId, "change", btns[idx] ? btns[idx].textContent : String(idx));
    }},
    selectTableRow: function(tblId, tr, pid) {{
      var wrap = document.getElementById(tblId);
      if (!wrap) return;
      wrap.querySelectorAll("tbody tr").forEach(function(r) {{ r.removeAttribute("data-selected"); }});
      tr.setAttribute("data-selected", "true");
      window.sgEmit(tblId, "click", pid);
    }},
    sortTable: function(tblId, colIdx) {{
      var wrap = document.getElementById(tblId);
      if (!wrap) return;
      var tbody = wrap.querySelector("tbody");
      if (!tbody) return;
      var domColIdx = wrap.dataset.checkboxSelection === "true" ? (colIdx + 1) : colIdx;
      var asc = wrap.dataset.sortCol === String(colIdx) ? wrap.dataset.sortDir !== "asc" : true;
      wrap.dataset.sortCol = String(colIdx);
      wrap.dataset.sortDir = asc ? "asc" : "desc";
      var rows = Array.from(tbody.querySelectorAll("tr"));
      rows.sort(function(a, b) {{
        var av = (a.children[domColIdx] && a.children[domColIdx].textContent || "").trim();
        var bv = (b.children[domColIdx] && b.children[domColIdx].textContent || "").trim();
        var na = Number(av), nb = Number(bv);
        var cmp = (!isNaN(na) && !isNaN(nb) && av !== "" && bv !== "") ? (na - nb) : av.localeCompare(bv);
        return asc ? cmp : -cmp;
      }});
      var frag = document.createDocumentFragment();
      rows.forEach(function(r) {{ frag.appendChild(r); }});
      tbody.appendChild(frag);
    }},
    updateControl: function(id, patch) {{
      var el = document.getElementById(id);
      if (!el || !patch) return;
      if (patch.options !== undefined && el.tagName === "SELECT") {{
        var prev = patch.value !== undefined ? String(patch.value) : el.value;
        el.innerHTML = "";
        patch.options.forEach(function(opt) {{
          var o = document.createElement("option");
          o.value = String(opt);
          o.textContent = String(opt);
          if (String(opt) === prev) o.selected = true;
          el.appendChild(o);
        }});
      }}
      if (patch.text !== undefined) {{
        if (el.tagName === "INPUT" || el.tagName === "TEXTAREA" || el.tagName === "SELECT") el.value = String(patch.text);
        else if (el.classList.contains("sg-btn")) {{
          var sp = el.querySelector(".sg-btn-label") || el.querySelector("span:first-child");
          if (sp) sp.textContent = String(patch.text); else el.textContent = String(patch.text);
        }} else el.textContent = String(patch.text);
      }}
      if (patch.html !== undefined) el.innerHTML = String(patch.html);
      if (patch.value !== undefined) {{
        if (el.type === "checkbox") el.checked = Boolean(patch.value);
        else el.value = String(patch.value == null ? "" : patch.value);
        if (el.type === "range" && el.nextElementSibling) el.nextElementSibling.textContent = String(patch.value);
      }}
      if (patch.checked !== undefined) el.checked = Boolean(patch.checked);
      if (patch.disabled !== undefined) el.disabled = Boolean(patch.disabled);
      if (patch.hidden !== undefined) el.hidden = Boolean(patch.hidden);
      if (patch.readOnly !== undefined) el.readOnly = Boolean(patch.readOnly);
      if (patch.placeholder !== undefined) el.placeholder = String(patch.placeholder);
      if (patch.tooltip !== undefined) el.title = String(patch.tooltip);
      if (patch.tableRows !== undefined) {{
        var tbody = el.querySelector("tbody");
        if (tbody) {{
          var hasChk = el.dataset.checkboxSelection === "true";
          var frag = document.createDocumentFragment();
          patch.tableRows.forEach(function(row, idx) {{
            var tr = document.createElement("tr");
            var pid = row && row.length ? String(row[0]) : String(idx);
            tr.dataset.pid = pid;
            tr.onclick = function() {{ window.SimpleGUI.selectTableRow(id, tr, pid); }};
            tr.ondblclick = function() {{ window.sgEmit(id, "doubleclick", pid); }};
            if (hasChk) {{
              var chkTd = document.createElement("td");
              chkTd.className = "sg-tbl-chk-col";
              var chk = document.createElement("input");
              chk.type = "checkbox";
              chk.dataset.rowPid = pid;
              chkTd.appendChild(chk);
              tr.appendChild(chkTd);
            }}
            (row || []).forEach(function(cell) {{
              var td = document.createElement("td");
              td.textContent = cell == null ? "" : String(cell);
              tr.appendChild(td);
            }});
            frag.appendChild(tr);
          }});
          tbody.innerHTML = "";
          tbody.appendChild(frag);
        }}
      }}
      if (patch.activityItem) {{
        var itemDiv = document.createElement("div");
        itemDiv.className = "sg-feed-item";
        var tSpan = document.createElement("span");
        tSpan.className = "sg-feed-time";
        tSpan.textContent = patch.activityItem.time || "";
        var mSpan = document.createElement("span");
        mSpan.className = "sg-feed-msg";
        mSpan.textContent = patch.activityItem.message || "";
        itemDiv.appendChild(tSpan);
        itemDiv.appendChild(mSpan);
        el.prepend(itemDiv);
      }}
      if (patch.chatMessage) {{
        var msgDiv = document.createElement("div");
        msgDiv.className = "sg-chat-msg sg-chat-msg--" + (patch.chatMessage.role || "assistant");
        if (patch.chatMessage.id) msgDiv.id = "chat_msg_" + patch.chatMessage.id;
        var rDiv = document.createElement("div");
        rDiv.className = "sg-chat-role";
        rDiv.textContent = patch.chatMessage.role || "assistant";
        var cDiv = document.createElement("div");
        cDiv.className = "sg-chat-text";
        cDiv.textContent = patch.chatMessage.content || "";
        msgDiv.appendChild(rDiv);
        msgDiv.appendChild(cDiv);
        el.appendChild(msgDiv);
        el.scrollTop = el.scrollHeight;
      }}
      if (patch.streamChunk) {{
        var targetMsg = document.getElementById("chat_msg_" + patch.streamChunk.id);
        if (targetMsg) {{
          var txtEl = targetMsg.querySelector(".sg-chat-text");
          if (txtEl) txtEl.textContent += String(patch.streamChunk.chunk || "");
          el.scrollTop = el.scrollHeight;
        }}
      }}
      if (patch.style && typeof patch.style === "object") {{
        Object.keys(patch.style).forEach(function(k) {{ el.style[k] = patch.style[k]; }});
      }}
      if (patch.focus) el.focus();
      if (patch.flash) {{
        el.classList.remove("sg-flash");
        void el.offsetWidth;
        el.classList.add("sg-flash");
      }}
    }}
  }};
  {(f"window.globalContextMenuItems = {_safe_json(win._global_context_menu_items)};" if getattr(win, "_global_context_menu_items", None) else "")}
}})();
</script>
{ui_client_block}{custom_scripts_html}
</body>
</html>
"""
