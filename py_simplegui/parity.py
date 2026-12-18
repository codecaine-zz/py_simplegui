"""Full Bun SimpleGUI parity mixin for `SimpleWindow`: 49 enterprise/pack UI widgets, 28 mid-tier controls, native window APIs, aliases, and headless test helpers."""

from __future__ import annotations

import html as _html
import json
import re
from pathlib import Path
from typing import Any, Callable

from .components import get_ui_default_sizes, render_ui_component
from .controls import SimpleControlRef, invoke_callback
from .system import (
    clipboard,
    copy_to_clipboard,
    delete_secret,
    get_displays,
    get_primary_display,
    get_secret,
    get_system_appearance,
    get_system_places,
    move_to_trash,
    notify,
    open_in_editor,
    open_in_terminal,
    open_path,
    open_url,
    prevent_sleep,
    read_clipboard_image,
    read_clipboard_text,
    redact_system_info,
    request_single_instance_lock,
    reveal_in_folder,
    save_state_to_file,
    set_dock_badge,
    set_secret,
    watch_path,
    write_clipboard_image,
)


def _esc(val: Any) -> str:
    return _html.escape("" if val is None else str(val), quote=True)


def _hex_bytes(data: Any) -> list[int]:
    if isinstance(data, (bytes, bytearray)):
        return list(data)
    if isinstance(data, list):
        return [int(x) & 0xFF for x in data]
    if isinstance(data, str):
        return list(data.encode("utf-8"))
    return []


class _SimpleWindowParityMixin:
    """Mixin attached to `SimpleWindow` providing complete Bun SimpleGUI API parity."""

    # ------------------------------------------------------------------
    # Core 49 Enterprise & Extension Pack Components (ui + uiCall)
    # ------------------------------------------------------------------
    def ui(
        self,
        comp_type: str,
        cfg: dict[str, Any] | None = None,
        **kwargs: Any,
    ) -> SimpleControlRef:
        merged: dict[str, Any] = {**(cfg or {}), **kwargs}
        sizes = get_ui_default_sizes()
        dw, dh = sizes.get(comp_type, [320, 60])
        if comp_type in ("backdrop", "tour") and merged.get("trigger"):
            dw = max(int(dw), 150)
            dh = 38

        cid = merged.get("id")
        markup = render_ui_component(comp_type, merged)
        spec: dict[str, Any] = {
            "control_type": "html_view",
            "text": markup,
            "_sgu_component": comp_type,
        }
        if cid:
            spec["id"] = str(cid)
        if merged.get("width") is not None:
            spec["width"] = int(merged["width"])
        if merged.get("height") is not None:
            spec["height"] = int(merged["height"])
        elif dh:
            spec["height"] = int(dh)
        if "persist" in merged:
            spec["persist"] = merged["persist"]

        ref = self._register_control(spec)  # type: ignore[attr-defined]
        on_click = merged.get("onClick") or merged.get("on_click")
        on_change = merged.get("onChange") or merged.get("on_change")
        on_enter = merged.get("onEnter") or merged.get("on_enter")
        if callable(on_click):
            ref.on_click(on_click)
        if callable(on_change):
            ref.on_change(on_change)
        if callable(on_enter):
            ref.on_enter(on_enter)
        return ref

    def ui_call(self, control_id: str, method: str, *args: Any) -> Any:
        if getattr(self, "is_window_running", False):
            self.eval_js(  # type: ignore[attr-defined]
                f"window.SimpleUI&&window.SimpleUI.call({json.dumps(str(control_id))},{json.dumps(str(method))},{json.dumps(list(args), ensure_ascii=False)});"
            )
        return self

    # --- 33 Enterprise Components (Feedback, Navigation, Overlay, Inputs, Display) ---
    def skeleton(self, opts: dict[str, Any] | None = None, **kwargs: Any) -> SimpleControlRef:
        return self.ui("skeleton", opts, **kwargs)

    add_skeleton = skeleton

    def paper(self, title: str = "", text: str = "", opts: dict[str, Any] | None = None, **kwargs: Any) -> SimpleControlRef:
        return self.ui("paper", {"title": title, "text": text, **(opts or {})}, **kwargs)

    add_paper = paper

    def empty_state(self, title: str = "Nothing here yet", text: str = "", opts: dict[str, Any] | None = None, **kwargs: Any) -> SimpleControlRef:
        return self.ui("emptyState", {"title": title, "text": text, **(opts or {})}, **kwargs)

    add_empty_state = empty_state

    def result(self, status: str = "success", title: str = "Done", subtitle: str = "", opts: dict[str, Any] | None = None, **kwargs: Any) -> SimpleControlRef:
        return self.ui("result", {"status": status, "title": title, "subtitle": subtitle, **(opts or {})}, **kwargs)

    add_result = result

    def app_bar(self, title: str = "", items: list[Any] | None = None, opts: dict[str, Any] | None = None, **kwargs: Any) -> SimpleControlRef:
        return self.ui("appBar", {"title": title, "items": list(items or []), **(opts or {})}, **kwargs)

    add_app_bar = app_bar

    def bottom_nav(self, items: list[Any] | None = None, opts: dict[str, Any] | None = None, **kwargs: Any) -> SimpleControlRef:
        return self.ui("bottomNav", {"items": list(items or []), **(opts or {})}, **kwargs)

    add_bottom_nav = bottom_nav

    def fab(self, icon: str = "add", opts: dict[str, Any] | None = None, **kwargs: Any) -> SimpleControlRef:
        return self.ui("fab", {"icon": icon, **(opts or {})}, **kwargs)

    add_fab = fab

    def speed_dial(self, actions: list[Any] | None = None, opts: dict[str, Any] | None = None, **kwargs: Any) -> SimpleControlRef:
        return self.ui("speedDial", {"actions": list(actions or []), **(opts or {})}, **kwargs)

    add_speed_dial = speed_dial

    def back_to_top(self, opts: dict[str, Any] | None = None, **kwargs: Any) -> SimpleControlRef:
        return self.ui("backToTop", opts, **kwargs)

    add_back_to_top = back_to_top

    def drawer(self, title: str = "", opts: dict[str, Any] | None = None, **kwargs: Any) -> SimpleControlRef:
        return self.ui("drawer", {"title": title, **(opts or {})}, **kwargs)

    add_drawer = drawer

    def backdrop(self, opts: dict[str, Any] | None = None, **kwargs: Any) -> SimpleControlRef:
        return self.ui("backdrop", opts, **kwargs)

    add_backdrop = backdrop

    def popover(self, label: str = "Details", opts: dict[str, Any] | None = None, **kwargs: Any) -> SimpleControlRef:
        return self.ui("popover", {"label": label, **(opts or {})}, **kwargs)

    add_popover = popover

    def popconfirm(self, label: str = "Delete", title: str = "Are you sure?", opts: dict[str, Any] | None = None, **kwargs: Any) -> SimpleControlRef:
        return self.ui("popconfirm", {"label": label, "title": title, **(opts or {})}, **kwargs)

    add_popconfirm = popconfirm

    def tour(self, steps: list[dict[str, Any]] | None = None, opts: dict[str, Any] | None = None, **kwargs: Any) -> SimpleControlRef:
        return self.ui("tour", {"steps": list(steps or []), **(opts or {})}, **kwargs)

    add_tour = tour

    def autocomplete(self, options: list[Any] | None = None, opts: dict[str, Any] | None = None, **kwargs: Any) -> SimpleControlRef:
        return self.ui("autocomplete", {"options": list(options or []), **(opts or {})}, **kwargs)

    add_autocomplete = autocomplete

    def cascader(self, options: list[Any] | None = None, opts: dict[str, Any] | None = None, **kwargs: Any) -> SimpleControlRef:
        return self.ui("cascader", {"options": list(options or []), **(opts or {})}, **kwargs)

    add_cascader = cascader

    def tree_select(self, options: list[Any] | None = None, opts: dict[str, Any] | None = None, **kwargs: Any) -> SimpleControlRef:
        return self.ui("treeSelect", {"options": list(options or []), **(opts or {})}, **kwargs)

    add_tree_select = tree_select

    def mentions(self, options: list[Any] | None = None, opts: dict[str, Any] | None = None, **kwargs: Any) -> SimpleControlRef:
        return self.ui("mentions", {"options": list(options or []), **(opts or {})}, **kwargs)

    add_mentions = mentions

    def signature_pad(self, opts: dict[str, Any] | None = None, **kwargs: Any) -> SimpleControlRef:
        return self.ui("signaturePad", opts, **kwargs)

    add_signature_pad = signature_pad

    def rich_text(self, opts: dict[str, Any] | None = None, **kwargs: Any) -> SimpleControlRef:
        return self.ui("richText", opts, **kwargs)

    add_rich_text = rich_text

    def avatar_group(self, avatars: list[Any] | None = None, opts: dict[str, Any] | None = None, **kwargs: Any) -> SimpleControlRef:
        return self.ui("avatarGroup", {"avatars": list(avatars or []), **(opts or {})}, **kwargs)

    add_avatar_group = avatar_group

    def descriptions(self, title: str = "", items: list[Any] | None = None, opts: dict[str, Any] | None = None, **kwargs: Any) -> SimpleControlRef:
        return self.ui("descriptions", {"title": title, "items": list(items or []), **(opts or {})}, **kwargs)

    add_descriptions = descriptions

    def statistic(self, title: str = "", value: Any = 0, opts: dict[str, Any] | None = None, **kwargs: Any) -> SimpleControlRef:
        return self.ui("statistic", {"title": title, "value": value, **(opts or {})}, **kwargs)

    add_statistic = statistic

    def countdown(self, title: str = "", opts: dict[str, Any] | None = None, **kwargs: Any) -> SimpleControlRef:
        return self.ui("countdown", {"title": title, **(opts or {})}, **kwargs)

    add_countdown = countdown

    def watermark(self, mark: str = "CONFIDENTIAL", content: str = "", opts: dict[str, Any] | None = None, **kwargs: Any) -> SimpleControlRef:
        return self.ui("watermark", {"mark": mark, "content": content, **(opts or {})}, **kwargs)

    add_watermark = watermark

    def masonry(self, items: list[Any] | None = None, opts: dict[str, Any] | None = None, **kwargs: Any) -> SimpleControlRef:
        return self.ui("masonry", {"items": list(items or []), **(opts or {})}, **kwargs)

    add_masonry = masonry

    def image_compare(self, before: str = "", after: str = "", opts: dict[str, Any] | None = None, **kwargs: Any) -> SimpleControlRef:
        return self.ui("imageCompare", {"before": before, "after": after, **(opts or {})}, **kwargs)

    add_image_compare = image_compare

    def marquee(self, items: list[Any] | None = None, opts: dict[str, Any] | None = None, **kwargs: Any) -> SimpleControlRef:
        return self.ui("marquee", {"items": list(items or []), **(opts or {})}, **kwargs)

    add_marquee = marquee

    def typography(self, variant: str = "body1", text: str = "", opts: dict[str, Any] | None = None, **kwargs: Any) -> SimpleControlRef:
        return self.ui("typography", {"variant": variant, "text": text, **(opts or {})}, **kwargs)

    add_typography = typography

    def chips(self, chips_list: list[Any] | None = None, opts: dict[str, Any] | None = None, **kwargs: Any) -> SimpleControlRef:
        return self.ui("chips", {"chips": list(chips_list or []), **(opts or {})}, **kwargs)

    add_chips = chips

    def virtual_list(self, items: list[Any] | None = None, opts: dict[str, Any] | None = None, **kwargs: Any) -> SimpleControlRef:
        return self.ui("virtualList", {"items": list(items or []), **(opts or {})}, **kwargs)

    add_virtual_list = virtual_list

    def anchor(self, items: list[Any] | None = None, opts: dict[str, Any] | None = None, **kwargs: Any) -> SimpleControlRef:
        return self.ui("anchor", {"items": list(items or []), **(opts or {})}, **kwargs)

    add_anchor = anchor

    def scroll_progress(self, opts: dict[str, Any] | None = None, **kwargs: Any) -> SimpleControlRef:
        return self.ui("scrollProgress", opts, **kwargs)

    add_scroll_progress = scroll_progress

    # --- 7 Extension Pack UI Widgets (AI/Dev + Grid/Viz) ---
    def query_builder(self, fields: list[Any] | None = None, opts: dict[str, Any] | None = None, **kwargs: Any) -> SimpleControlRef:
        return self.ui("queryBuilder", {"fields": list(fields or []), **(opts or {})}, **kwargs)

    add_query_builder = query_builder

    def node_graph(self, nodes: list[dict[str, Any]] | None = None, edges: list[dict[str, Any]] | None = None, opts: dict[str, Any] | None = None, **kwargs: Any) -> SimpleControlRef:
        norm_nodes: list[dict[str, Any]] = []
        for idx, raw_node in enumerate(nodes or []):
            n = dict(raw_node) if isinstance(raw_node, dict) else {"id": f"n{idx + 1}", "title": str(raw_node)}
            if "title" not in n and "label" in n:
                n["title"] = n["label"]
            if "x" not in n:
                n["x"] = 24 + (idx % 3) * 210
            if "y" not in n:
                n["y"] = 28 + (idx // 3) * 110
            norm_nodes.append(n)
        return self.ui("nodeGraph", {"nodes": norm_nodes, "edges": list(edges or []), **(opts or {})}, **kwargs)

    add_node_graph = node_graph

    def cron_builder(self, value: str = "*/5 * * * *", opts: dict[str, Any] | None = None, **kwargs: Any) -> SimpleControlRef:
        return self.ui("cronBuilder", {"value": value, **(opts or {})}, **kwargs)

    add_cron_builder = cron_builder

    def hex_viewer(self, data: bytes | bytearray | list[int] | str = "", opts: dict[str, Any] | None = None, **kwargs: Any) -> SimpleControlRef:
        return self.ui("hexViewer", {"bytes": _hex_bytes(data), **(opts or {})}, **kwargs)

    add_hex_viewer = hex_viewer

    def gantt_timeline(self, tasks: list[dict[str, Any]] | None = None, opts: dict[str, Any] | None = None, **kwargs: Any) -> SimpleControlRef:
        return self.ui("ganttTimeline", {"tasks": list(tasks or []), **(opts or {})}, **kwargs)

    add_gantt_timeline = gantt_timeline

    def image_cropper(self, src: str = "", opts: dict[str, Any] | None = None, **kwargs: Any) -> SimpleControlRef:
        return self.ui("imageCropper", {"src": src, **(opts or {})}, **kwargs)

    add_image_cropper = image_cropper

    def mic_recorder(self, opts: dict[str, Any] | None = None, **kwargs: Any) -> SimpleControlRef:
        return self.ui("micRecorder", opts, **kwargs)

    add_mic_recorder = mic_recorder

    # --- Widget Runtime Control Helpers ---
    def open_drawer(self, control_id: str) -> Any:
        return self.ui_call(control_id, "open")

    def close_drawer(self, control_id: str) -> Any:
        return self.ui_call(control_id, "close")

    def toggle_drawer(self, control_id: str) -> Any:
        return self.ui_call(control_id, "toggle")

    def show_backdrop(self, control_id: str) -> Any:
        return self.ui_call(control_id, "show")

    def hide_backdrop(self, control_id: str) -> Any:
        return self.ui_call(control_id, "hide")

    def start_tour(self, control_id: str, step: int = 0) -> Any:
        return self.ui_call(control_id, "start", int(step))

    def stop_tour(self, control_id: str) -> Any:
        return self.ui_call(control_id, "stop")

    def set_node_graph_status(self, control_id: str, node_id: str, status: str, badge: str | None = None) -> Any:
        if badge is None:
            return self.ui_call(control_id, "setNodeStatus", node_id, status)
        return self.ui_call(control_id, "setNodeStatus", node_id, status, badge)

    def set_pin_code_value(self, control_id: str, code: str) -> Any:
        return self.set_value(control_id, str(code))  # type: ignore[attr-defined]

    def get_pin_code_value(self, control_id: str) -> str:
        val = self.get_value(control_id)  # type: ignore[attr-defined]
        return "" if val is None else str(val)

    def set_pagination_page(self, control_id: str, page: int) -> Any:
        spec = self.find_control(control_id)  # type: ignore[attr-defined]
        if spec:
            spec["current_page"] = int(page)
        return self.set_value(control_id, int(page))  # type: ignore[attr-defined]

    def set_badge_count(self, count_or_label: int | str | None = None) -> bool:
        return set_dock_badge(count_or_label)

    def set_breadcrumbs(self, control_id: str, segments: list[str]) -> Any:
        spec = self.find_control(control_id)  # type: ignore[attr-defined]
        items = list(segments)
        if spec:
            spec["items"] = items
        crumbs = " / ".join(_esc(s) for s in items)
        self.set_html(control_id, crumbs)  # type: ignore[attr-defined]
        return self

    def set_chart_data(self, control_id: str, series: list[dict[str, Any]], labels: list[str] | None = None) -> Any:
        spec = self.find_control(control_id)  # type: ignore[attr-defined]
        if spec:
            spec["series"] = list(series)
            if labels is not None:
                spec["labels"] = list(labels)
        return self

    def set_sparkline_data(self, control_id: str, values: list[float]) -> Any:
        spec = self.find_control(control_id)  # type: ignore[attr-defined]
        if spec:
            spec["values"] = list(values)
        return self

    def set_circular_progress(self, control_id: str, value: float, title: str | None = None) -> Any:
        spec = self.find_control(control_id)  # type: ignore[attr-defined]
        if spec and title is not None:
            spec["title"] = str(title)
        return self.set_value(control_id, value)  # type: ignore[attr-defined]

    def set_gauge_value(self, control_id: str, value: float) -> Any:
        return self.set_value(control_id, value)  # type: ignore[attr-defined]

    def set_progress(self, control_id: str, value: float) -> Any:
        return self.set_value(control_id, value)  # type: ignore[attr-defined]

    def set_metric_card_value(self, control_id: str, value: Any, subtitle: str | None = None) -> Any:
        spec = self.find_control(control_id)  # type: ignore[attr-defined]
        if spec:
            spec["score"] = value
            if subtitle is not None:
                spec["subtitle"] = str(subtitle)
        return self.set_value(control_id, value)  # type: ignore[attr-defined]

    def set_markdown_view_text(self, control_id: str, markdown_text: str) -> Any:
        return self.set_text(control_id, markdown_text)  # type: ignore[attr-defined]

    def set_property_grid_value(self, control_id: str, properties: dict[str, Any]) -> Any:
        spec = self.find_control(control_id)  # type: ignore[attr-defined]
        if spec:
            spec["properties"] = dict(properties)
        rows_html = "".join(
            f'<tr><th scope="row" class="sg-prop-key">{_esc(k)}</th><td class="sg-prop-val">{_esc(v)}</td></tr>'
            for k, v in properties.items()
        )
        if getattr(self, "is_window_running", False):
            self._push_dom_update(control_id, {"html": f'<table class="sg-table sg-prop-table"><tbody>{rows_html}</tbody></table>'})  # type: ignore[attr-defined]
        return self

    def set_table_data(self, control_id: str, rows: list[list[Any]]) -> Any:
        return self.set_table_rows(control_id, rows)  # type: ignore[attr-defined]

    def table_row_count(self, control_id: str) -> int:
        spec = self.find_control(control_id)  # type: ignore[attr-defined]
        return len(spec.get("rows") or []) if spec else 0

    def set_list_items(self, control_id: str, items: list[Any]) -> Any:
        spec = self.find_control(control_id)  # type: ignore[attr-defined]
        clean = list(items)
        if spec:
            spec["options"] = clean
            self._push_dom_update(control_id, {"options": clean})  # type: ignore[attr-defined]
        return self

    def select_all_list_items(self, control_id: str) -> Any:
        spec = self.find_control(control_id)  # type: ignore[attr-defined]
        if spec:
            opts = list(spec.get("options") or [])
            return self.set_value(control_id, opts)  # type: ignore[attr-defined]
        return self

    # ------------------------------------------------------------------
    # 28 Mid-Tier Controls (Safe HTML + window.sgEmit wiring)
    # ------------------------------------------------------------------
    def _mid_html(self, control_type: str, markup: str, control_id: str | None = None, **extra: Any) -> SimpleControlRef:
        spec: dict[str, Any] = {"control_type": "html_view", "text": markup, "_mid_type": control_type, **extra}
        if control_id:
            spec["id"] = str(control_id)
        return self._register_control(spec)  # type: ignore[attr-defined]

    def add_audio_waveform(self, control_id: str = "audio_wave", bars: int = 32, opts: dict[str, Any] | None = None, **kwargs: Any) -> SimpleControlRef:
        heights = [22 + ((i * 37) % 72) for i in range(max(4, int(bars)))]
        bars_html = "".join(f'<div class="sg-wave-bar" style="height:{h}%"></div>' for h in heights)
        return self._mid_html("audio_waveform", f'<div class="sg-wave" role="img" aria-label="Audio waveform">{bars_html}</div>', control_id, **{**(opts or {}), **kwargs})

    def add_browser_view(self, url: str = "about:blank", width: int = 520, height: int = 260, opts: dict[str, Any] | None = None, **kwargs: Any) -> SimpleControlRef:
        safe = _esc(url)
        frame = (
            f'<div style="border:1px solid var(--card-border);border-radius:10px;overflow:hidden;">'
            f'<div style="padding:5px 10px;font-size:11.5px;border-bottom:1px solid var(--card-border);opacity:0.8;">🌐 {safe}</div>'
            f'<iframe src="{safe}" sandbox="allow-scripts allow-same-origin" style="width:100%;height:{int(height)}px;border:0;background:#fff;"></iframe></div>'
        )
        return self._mid_html("browser_view", frame, width=width, **{**(opts or {}), **kwargs})

    def add_calendar_view(self, id_or_date: str = "cal_view", date_or_opts: Any = None, opts: dict[str, Any] | None = None, **kwargs: Any) -> SimpleControlRef:
        cid = id_or_date if not re.match(r"^\d{4}-\d{2}", str(id_or_date)) else "cal_view"
        init_val = date_or_opts if isinstance(date_or_opts, str) else (id_or_date if cid == "cal_view" and "-" in id_or_date else "")
        merged = {**(date_or_opts if isinstance(date_or_opts, dict) else {}), **(opts or {}), **kwargs}
        return self.add_date_picker(init_val, opts=merged).id(cid)  # type: ignore[attr-defined]

    def add_carousel(self, *args: Any, **kwargs: Any) -> SimpleControlRef:
        items = args[0] if args and isinstance(args[0], list) else (args[1] if len(args) > 1 and isinstance(args[1], list) else [])
        cid = args[0] if args and isinstance(args[0], str) else kwargs.pop("id", self._next_id("carousel"))  # type: ignore[attr-defined]
        slides = "".join(
            f'<div style="min-width:220px;padding:12px;border:1px solid var(--card-border);border-radius:10px;background:var(--card-bg);">'
            f'{_esc(it.get("title") if isinstance(it, dict) else it)}</div>'
            for it in (items or ["Slide 1", "Slide 2"])
        )
        return self._mid_html("carousel", f'<div style="display:flex;gap:10px;overflow-x:auto;padding-bottom:4px;">{slides}</div>', cid, **kwargs)

    add_slideshow = add_carousel

    def add_command_palette(
        self,
        id_or_items: str | list[Any] = "cmd_palette",
        items_or_on_select: Any = None,
        on_select: Callable[..., Any] | None = None,
        opts: dict[str, Any] | None = None,
        **kwargs: Any,
    ) -> SimpleControlRef:
        if isinstance(id_or_items, list):
            cid = self._next_id("cmd")  # type: ignore[attr-defined]
            items = id_or_items
            cb = items_or_on_select if callable(items_or_on_select) else on_select
        else:
            cid = str(id_or_items)
            items = list(items_or_on_select or []) if isinstance(items_or_on_select, list) else []
            cb = on_select
        ecid = _esc(cid)
        btns = "".join(
            f'<button type="button" class="sg-list-group-item" onclick="window.sgEmit(\'{ecid}\',\'click\',{_esc(json.dumps(str(it)))})">{_esc(it)}</button>'
            for it in items
        )
        html_doc = (
            f'<div style="border:1px solid var(--card-border);border-radius:10px;overflow:hidden;">'
            f'<input class="sg-input" style="width:100%;border:0;border-bottom:1px solid var(--card-border);border-radius:0;" '
            f'placeholder="Type a command..." oninput="window.sgEmit(\'{ecid}\',\'change\',this.value)">'
            f'<div class="sg-list-group" style="border:0;border-radius:0;">{btns}</div></div>'
        )
        ref = self._mid_html("command_palette", html_doc, cid, **{**(opts or {}), **kwargs})
        if callable(cb):
            ref.on_click(cb)
        return ref

    add_quick_open = add_command_palette

    def add_date_time_picker(self, control_id: str, initial_dt: str = "", opts: dict[str, Any] | None = None, **kwargs: Any) -> SimpleControlRef:
        ecid = _esc(control_id)
        val = _esc(initial_dt)
        html_doc = (
            f'<input type="datetime-local" class="sg-input" value="{val}" '
            f'onchange="window.sgEmit(\'{ecid}\',\'change\',this.value)">'
        )
        return self._mid_html("date_time_picker", html_doc, control_id, value=initial_dt, **{**(opts or {}), **kwargs})

    def add_date_range_picker(self, control_id: str, start_date: str = "", end_date: str = "", opts: dict[str, Any] | None = None, **kwargs: Any) -> SimpleControlRef:
        ecid = _esc(control_id)
        html_doc = (
            f'<div class="rad-row">'
            f'<input type="date" class="sg-input" value="{_esc(start_date)}" onchange="window.sgEmit(\'{ecid}\',\'change\',this.value)">'
            f'<span>to</span>'
            f'<input type="date" class="sg-input" value="{_esc(end_date)}" onchange="window.sgEmit(\'{ecid}\',\'change\',this.value)">'
            f'</div>'
        )
        return self._mid_html("date_range_picker", html_doc, control_id, value=[start_date, end_date], **{**(opts or {}), **kwargs})

    def add_drop_zone(self, control_id: str = "drop_zone", prompt_text: str = "Drag & Drop files here or click to browse", opts: dict[str, Any] | None = None, **kwargs: Any) -> SimpleControlRef:
        ecid = _esc(control_id)
        html_doc = (
            f'<div class="sg-dropzone" role="button" tabindex="0" '
            f'onclick="window.sgEmit(\'{ecid}\',\'click\',\'browse\')" '
            f'ondragover="event.preventDefault()" '
            f'ondrop="event.preventDefault();window.sgEmit(\'{ecid}\',\'change\',Array.from(event.dataTransfer.files||[]).map(function(f){{return f.name;}}))">'
            f'📁 {_esc(prompt_text)}</div>'
        )
        return self._mid_html("drop_zone", html_doc, control_id, **{**(opts or {}), **kwargs})

    add_form_drop_zone = add_drop_zone

    def add_dropdown_menu(
        self,
        id_or_label: str | list[Any] = "Select Action",
        label_or_items: Any = None,
        items_or_on_select: Any = None,
        on_select: Callable[..., Any] | None = None,
        opts: dict[str, Any] | None = None,
        **kwargs: Any,
    ) -> SimpleControlRef:
        if isinstance(id_or_label, list):
            return self.add_dropdown(id_or_label, None, label_or_items, on_select, opts=opts, **kwargs)  # type: ignore[attr-defined]
        if isinstance(label_or_items, list):
            return self.add_dropdown(id_or_label, label_or_items, None, items_or_on_select, opts=opts, **kwargs)  # type: ignore[attr-defined]
        items = list(items_or_on_select or [str(label_or_items or id_or_label)])
        return self.add_dropdown(str(id_or_label), items, None, on_select, opts=opts, **kwargs)  # type: ignore[attr-defined]

    add_popup_menu = add_dropdown_menu

    def add_env_vars(self, control_id: str = "env_list", vars_dict: dict[str, str] | None = None, opts: dict[str, Any] | None = None, **kwargs: Any) -> SimpleControlRef:
        data = dict(vars_dict or {"ENV": "development", "DEBUG": "false"})
        return self.add_property_grid(control_id, data, opts=opts, **kwargs)  # type: ignore[attr-defined]

    def add_filter_chips(
        self,
        control_id: str,
        chips_list: list[str],
        selected: list[str] | None = None,
        on_change: Callable[..., Any] | None = None,
        opts: dict[str, Any] | None = None,
        **kwargs: Any,
    ) -> SimpleControlRef:
        sel_set = set(selected or [])
        ecid = _esc(control_id)
        btns = "".join(
            f'<button type="button" class="sg-chip-btn" data-active="{"true" if ch in sel_set else "false"}" '
            f'onclick="var a=this.getAttribute(\'data-active\')===\'true\';this.setAttribute(\'data-active\',a?\'false\':\'true\');window.sgEmit(\'{ecid}\',\'change\',{_esc(json.dumps(str(ch)))})">{_esc(ch)}</button>'
            for ch in chips_list
        )
        ref = self._mid_html("filter_chips", f'<div class="sg-chips">{btns}</div>', control_id, value=list(sel_set), **{**(opts or {}), **kwargs})
        if callable(on_change):
            ref.on_change(on_change)
        return ref

    def add_hotkey_badge(self, keys: str | list[str], opts: dict[str, Any] | None = None, **kwargs: Any) -> SimpleControlRef:
        parts = [keys] if isinstance(keys, str) else list(keys)
        kbds = " + ".join(f'<kbd class="sg-kbd">{_esc(k)}</kbd>' for k in parts)
        return self._mid_html("hotkey_badge", f'<span style="display:inline-flex;align-items:center;gap:4px;">{kbds}</span>', **{**(opts or {}), **kwargs})

    def add_http_request_card(
        self,
        method: str = "GET",
        url: str = "https://api.example.com/v1/data",
        status: int = 200,
        latency: str = "42ms",
        opts: dict[str, Any] | None = None,
        **kwargs: Any,
    ) -> SimpleControlRef:
        badge_cls = "sg-badge--success" if int(status) < 400 else "sg-badge--danger"
        html_doc = (
            f'<div class="sg-http-card">'
            f'<div class="rad-row"><span class="sg-badge sg-badge--info">{_esc(method)}</span>'
            f'<code>{_esc(url)}</code>'
            f'<span class="sg-badge {badge_cls}">{_esc(status)}</span>'
            f'<span class="sg-count-pill">{_esc(latency)}</span></div></div>'
        )
        return self._mid_html("http_request_card", html_doc, **{**(opts or {}), **kwargs})

    def add_image_gallery(
        self,
        images: list[Any],
        width: int = 520,
        height: int = 180,
        opts: dict[str, Any] | None = None,
        **kwargs: Any,
    ) -> SimpleControlRef:
        cards = []
        for item in images:
            src = item.get("src", "") if isinstance(item, dict) else str(item)
            cap = item.get("caption", "") if isinstance(item, dict) else ""
            cards.append(
                f'<figure style="margin:0;border:1px solid var(--card-border);border-radius:8px;overflow:hidden;">'
                f'<img src="{_esc(src)}" alt="{_esc(cap)}" style="width:100%;height:{int(height)}px;object-fit:cover;display:block;">'
                f'{"<figcaption style=\'padding:4px 8px;font-size:11.5px;\'>" + _esc(cap) + "</figcaption>" if cap else ""}</figure>'
            )
        return self._mid_html(
            "image_gallery",
            f'<div style="display:grid;grid-template-columns:repeat(auto-fit,minmax(140px,1fr));gap:10px;">{"".join(cards)}</div>',
            width=width,
            **{**(opts or {}), **kwargs},
        )

    def add_knob(
        self,
        control_id: str,
        min_val: float = 0,
        max_val: float = 100,
        val: float = 50,
        on_change: Callable[..., Any] | None = None,
        opts: dict[str, Any] | None = None,
        **kwargs: Any,
    ) -> SimpleControlRef:
        ref = self.add_slider(min_val, max_val, val, on_change=on_change, opts=opts, **kwargs).id(control_id)  # type: ignore[attr-defined]
        return ref

    def add_masked_input(self, control_id: str = "txt_masked", mask: str = "(999) 999-9999", opts: dict[str, Any] | None = None, **kwargs: Any) -> SimpleControlRef:
        return self.add_input(control_id, "", placeholder=mask, opts=opts, **kwargs)  # type: ignore[attr-defined]

    def add_media_player(self, src: str, title: str = "Media Playback", opts: dict[str, Any] | None = None, **kwargs: Any) -> SimpleControlRef:
        safe_src = _esc(src)
        tag = "video" if str(src).lower().endswith((".mp4", ".webm", ".mov")) else "audio"
        html_doc = (
            f'<div style="border:1px solid var(--card-border);border-radius:10px;padding:10px;background:var(--card-bg);">'
            f'<div style="font-size:12px;font-weight:700;margin-bottom:6px;">{_esc(title)}</div>'
            f'<{tag} controls src="{safe_src}" style="width:100%;max-height:240px;"></{tag}></div>'
        )
        return self._mid_html("media_player", html_doc, **{**(opts or {}), **kwargs})

    def add_shortcut_recorder(
        self,
        control_id: str = "shortcut_rec",
        initial: str = "",
        on_change: Callable[..., Any] | None = None,
        opts: dict[str, Any] | None = None,
        **kwargs: Any,
    ) -> SimpleControlRef:
        ecid = _esc(control_id)
        html_doc = (
            f'<input class="sg-input" readonly value="{_esc(initial)}" placeholder="Press shortcut..." '
            f'onkeydown="event.preventDefault();var m=[];if(event.ctrlKey)m.push(\'ctrl\');if(event.altKey)m.push(\'alt\');'
            f'if(event.shiftKey)m.push(\'shift\');if(event.metaKey)m.push(\'meta\');'
            f'var k=String(event.key||\'\').toLowerCase();if([\'control\',\'shift\',\'alt\',\'meta\'].indexOf(k)<0)m.push(k);'
            f'this.value=m.join(\'+\');window.sgEmit(\'{ecid}\',\'change\',this.value);">'
        )
        ref = self._mid_html("shortcut_recorder", html_doc, control_id, value=initial, **{**(opts or {}), **kwargs})
        if callable(on_change):
            ref.on_change(on_change)
        return ref

    def add_sidebar(
        self,
        id_or_title: str | list[Any] = "Navigation",
        title_or_items: Any = None,
        items_or_on_click: Any = None,
        on_click: Callable[..., Any] | None = None,
        opts: dict[str, Any] | None = None,
        **kwargs: Any,
    ) -> SimpleControlRef:
        if isinstance(id_or_title, list):
            return self.add_nav_rail(id_or_title, title_or_items if callable(title_or_items) else on_click, opts=opts, **kwargs)  # type: ignore[attr-defined]
        items = items_or_on_click if isinstance(items_or_on_click, list) else (title_or_items if isinstance(title_or_items, list) else [])
        cb = on_click if callable(on_click) else (items_or_on_click if callable(items_or_on_click) else None)
        ref = self.add_nav_rail(items, cb, opts=opts, **kwargs)  # type: ignore[attr-defined]
        if isinstance(id_or_title, str) and not items == []:
            ref.id(id_or_title)
        return ref

    def add_split_pane(self, control_id: str = "split_pane", left_text: str = "Left Pane", right_text: str = "Right Pane", opts: dict[str, Any] | None = None, **kwargs: Any) -> SimpleControlRef:
        html_doc = (
            f'<div class="sg-split">'
            f'<div class="sg-split-pane">{_esc(left_text)}</div>'
            f'<div class="sg-split-pane">{_esc(right_text)}</div></div>'
        )
        return self._mid_html("split_pane", html_doc, control_id, **{**(opts or {}), **kwargs})

    add_splitter = add_split_pane

    def add_star_rating(
        self,
        control_id: str = "star_rating",
        value: int = 4,
        max_val: int = 5,
        on_change: Callable[..., Any] | None = None,
        opts: dict[str, Any] | None = None,
        **kwargs: Any,
    ) -> SimpleControlRef:
        ecid = _esc(control_id)
        stars = "".join(
            f'<button type="button" class="sg-star-btn" data-active="{"true" if i <= int(value) else "false"}" '
            f'aria-label="{i} stars" onclick="var p=this.parentElement;p.querySelectorAll(\'.sg-star-btn\').forEach(function(b,idx){{b.setAttribute(\'data-active\',idx<{i}?\'true\':\'false\');}});window.sgEmit(\'{ecid}\',\'change\',{i})">★</button>'
            for i in range(1, max(1, int(max_val)) + 1)
        )
        ref = self._mid_html("star_rating", f'<div class="sg-stars">{stars}</div>', control_id, value=int(value), **{**(opts or {}), **kwargs})
        if callable(on_change):
            ref.on_change(on_change)
        return ref

    add_rating = add_star_rating

    def add_feedback_mood(self, control_id: str = "feedback_mood", selected: str = "", on_change: Callable[..., Any] | None = None, opts: dict[str, Any] | None = None, **kwargs: Any) -> SimpleControlRef:
        moods = ["😞 Poor", "😐 Okay", "🙂 Good", "🤩 Great"]
        return self.add_filter_chips(control_id, moods, [selected] if selected else [], on_change=on_change, opts=opts, **kwargs)

    def add_tag_input(
        self,
        control_id: str = "tag_input",
        tags: list[str] | None = None,
        on_change: Callable[..., Any] | None = None,
        opts: dict[str, Any] | None = None,
        **kwargs: Any,
    ) -> SimpleControlRef:
        tag_list = list(tags or ["gui", "desktop", "rad"])
        ecid = _esc(control_id)
        pills = "".join(f'<span class="sg-tag-pill">{_esc(t)}</span>' for t in tag_list)
        html_doc = (
            f'<div class="sg-tag-box">{pills}'
            f'<input class="sg-input" style="border:0;min-width:90px;flex:1;" placeholder="Add tag..." '
            f'onkeydown="if(event.key===\'Enter\'&&this.value.trim()){{var s=document.createElement(\'span\');s.className=\'sg-tag-pill\';s.textContent=this.value.trim();this.parentElement.insertBefore(s,this);window.sgEmit(\'{ecid}\',\'change\',this.value.trim());this.value=\'\';}}"></div>'
        )
        ref = self._mid_html("tag_input", html_doc, control_id, value=tag_list, **{**(opts or {}), **kwargs})
        if callable(on_change):
            ref.on_change(on_change)
        return ref

    add_token_field = add_tag_input
    add_tag_input_field = add_tag_input

    def add_tag_cloud(self, tags: list[str], opts: dict[str, Any] | None = None, **kwargs: Any) -> SimpleControlRef:
        pills = "".join(f'<span class="sg-tag-pill">{_esc(t)}</span>' for t in tags)
        return self._mid_html("tag_cloud", f'<div class="sg-chips">{pills}</div>', **{**(opts or {}), **kwargs})

    def add_timeline(self, control_id: str = "timeline", height: int = 160, items: list[dict[str, str]] | None = None, opts: dict[str, Any] | None = None, **kwargs: Any) -> SimpleControlRef:
        entries = list(items or [])
        body = "".join(
            f'<div class="sg-timeline-item"><strong>{_esc(it.get("title", ""))}</strong> '
            f'<span style="opacity:0.7;font-size:11px;">{_esc(it.get("time", ""))}</span>'
            f'<div>{_esc(it.get("subtitle", ""))}</div></div>'
            for it in entries
        )
        return self._mid_html("timeline", f'<div class="sg-timeline" style="max-height:{int(height)}px;">{body}</div>', control_id, items=entries, **{**(opts or {}), **kwargs})

    def add_timeline_item(self, control_id: str, time_str: str, title: str, subtitle: str = "") -> Any:
        spec = self.find_control(control_id)  # type: ignore[attr-defined]
        if not spec:
            return self
        items = spec.setdefault("items", [])
        items.append({"time": time_str, "title": title, "subtitle": subtitle})
        body = "".join(
            f'<div class="sg-timeline-item"><strong>{_esc(it.get("title", ""))}</strong> '
            f'<span style="opacity:0.7;font-size:11px;">{_esc(it.get("time", ""))}</span>'
            f'<div>{_esc(it.get("subtitle", ""))}</div></div>'
            for it in items
        )
        self.set_html(control_id, f'<div class="sg-timeline">{body}</div>')  # type: ignore[attr-defined]
        return self

    def add_transfer_list(
        self,
        control_id: str,
        left_items: list[str] | None = None,
        right_items: list[str] | None = None,
        on_change_or_opts: Any = None,
        opts: dict[str, Any] | None = None,
        **kwargs: Any,
    ) -> SimpleControlRef:
        left_html = "".join(f'<div class="sg-list-group-item">{_esc(x)}</div>' for x in (left_items or []))
        right_html = "".join(f'<div class="sg-list-group-item">{_esc(x)}</div>' for x in (right_items or []))
        html_doc = (
            f'<div class="sg-split">'
            f'<div class="sg-list-group">{left_html}</div>'
            f'<div class="sg-list-group">{right_html}</div></div>'
        )
        merged = {**(on_change_or_opts if isinstance(on_change_or_opts, dict) else {}), **(opts or {}), **kwargs}
        ref = self._mid_html("transfer_list", html_doc, control_id, **merged)
        if callable(on_change_or_opts):
            ref.on_change(on_change_or_opts)
        return ref

    def add_user_profile_card(self, user: dict[str, Any], opts: dict[str, Any] | None = None, **kwargs: Any) -> SimpleControlRef:
        name = _esc(user.get("name", "User"))
        handle = _esc(user.get("handle", "@user"))
        bio = _esc(user.get("bio", ""))
        initials = _esc((str(user.get("name", "U"))[:2] or "U").upper())
        html_doc = (
            f'<div class="sg-profile-card">'
            f'<div style="width:42px;height:42px;border-radius:999px;background:var(--accent);color:var(--accent-fg);display:flex;align-items:center;justify-content:center;font-weight:700;">{initials}</div>'
            f'<div><div style="font-weight:700;">{name} <span style="opacity:0.65;font-weight:400;">{handle}</span></div>'
            f'<div style="font-size:12px;opacity:0.78;">{bio}</div></div></div>'
        )
        return self._mid_html("user_profile_card", html_doc, **{**(opts or {}), **kwargs})

    add_avatar_card = add_user_profile_card

    def add_accordion_group(self, items: list[dict[str, Any]], opts: dict[str, Any] | None = None, **kwargs: Any) -> SimpleControlRef:
        sections = []
        for it in items:
            op = " open" if it.get("expanded") else ""
            sections.append(
                f'<details class="sg-disclosure"{op}><summary>{_esc(it.get("title", "Section"))}</summary>'
                f'<div class="sg-disclosure-body">{_esc(it.get("content", ""))}</div></details>'
            )
        return self._mid_html("accordion_group", f'<div style="display:flex;flex-direction:column;gap:6px;">{"".join(sections)}</div>', **{**(opts or {}), **kwargs})

    def add_modal(
        self,
        id_or_title: str = "Modal Dialog",
        title_or_msg: Any = None,
        msg_or_cb: Any = None,
        on_confirm: Callable[..., Any] | None = None,
        opts: dict[str, Any] | None = None,
        **kwargs: Any,
    ) -> SimpleControlRef:
        cid = id_or_title if isinstance(title_or_msg, str) else self._next_id("modal")  # type: ignore[attr-defined]
        title = title_or_msg if isinstance(title_or_msg, str) else id_or_title
        body = msg_or_cb if isinstance(msg_or_cb, str) else ""
        cb = on_confirm or (msg_or_cb if callable(msg_or_cb) else (title_or_msg if callable(title_or_msg) else None))
        ecid = _esc(cid)
        html_doc = (
            f'<div class="sg-modal-box">'
            f'<div style="font-weight:700;font-size:15px;margin-bottom:6px;">{_esc(title)}</div>'
            f'<div style="opacity:0.86;margin-bottom:10px;">{_esc(body)}</div>'
            f'<button type="button" class="sg-btn" onclick="window.sgEmit(\'{ecid}\',\'click\',\'confirm\')">OK</button></div>'
        )
        ref = self._mid_html("modal", html_doc, cid, **{**(opts or {}), **kwargs})
        if callable(cb):
            ref.on_click(cb)
        return ref

    add_modal_dialog = add_modal

    # ------------------------------------------------------------------
    # Container, Control & Convenience Aliases (Bun Parity)
    # ------------------------------------------------------------------
    def begin_flex(self, *_args: Any, **_kwargs: Any) -> Any:
        return self.begin_row()  # type: ignore[attr-defined]

    def end_flex(self) -> Any:
        return self.end_row()  # type: ignore[attr-defined]

    def flex(self) -> Any:
        return self.row()  # type: ignore[attr-defined]

    begin_flex_box = begin_flex
    end_flex_box = end_flex

    def begin_group_box(self, title: str = "", subtitle: str = "") -> Any:
        return self.begin_card(title, subtitle)  # type: ignore[attr-defined]

    def end_group_box(self) -> Any:
        return self.end_card()  # type: ignore[attr-defined]

    def group_box(self, title: str = "", subtitle: str = "") -> Any:
        return self.card(title, subtitle)  # type: ignore[attr-defined]

    def add_card(self, title: str = "", body_or_cb: Any = "", opts: dict[str, Any] | None = None, **kwargs: Any) -> SimpleControlRef:
        return self.paper(title, "" if callable(body_or_cb) else str(body_or_cb), opts=opts, **kwargs)

    add_content_card = add_card

    def add_spacer(self, size: int = 12) -> SimpleControlRef:
        return self.add_vertical_spacer(size)  # type: ignore[attr-defined]

    add_space = add_spacer

    def add_text_field(self, label_or_placeholder: str = "", initial_val: str = "", opts: dict[str, Any] | None = None, **kwargs: Any) -> SimpleControlRef:
        return self.add_text_input(label_or_placeholder, initial_val, opts=opts, **kwargs)  # type: ignore[attr-defined]

    def add_select(self, *args: Any, **kwargs: Any) -> SimpleControlRef:
        return self.add_dropdown(*args, **kwargs)  # type: ignore[attr-defined]

    def add_toggle(self, label: str, checked: bool = False, on_change: Callable[..., Any] | None = None, opts: dict[str, Any] | None = None, **kwargs: Any) -> SimpleControlRef:
        return self.add_switch(label, checked, on_change=on_change, opts=opts, **kwargs)  # type: ignore[attr-defined]

    def add_progress(self, value: float = 0, max_val: float = 100, opts: dict[str, Any] | None = None, **kwargs: Any) -> SimpleControlRef:
        return self.add_progress_bar(value, max_val, opts=opts, **kwargs)  # type: ignore[attr-defined]

    def add_progress_indicator(self, value: float = 0, title: str = "Progress", subtitle: str = "", opts: dict[str, Any] | None = None, **kwargs: Any) -> SimpleControlRef:
        return self.add_circular_progress(self._next_id("circ"), value, title, subtitle, opts=opts, **kwargs)  # type: ignore[attr-defined]

    def add_number_input(self, min_val: float = 0, max_val: float = 100, value: float = 0, on_change: Callable[..., Any] | None = None, opts: dict[str, Any] | None = None, **kwargs: Any) -> SimpleControlRef:
        return self.add_stepper(min_val, max_val, value, on_change=on_change, opts=opts, **kwargs)  # type: ignore[attr-defined]

    def add_level_indicator(self, value: float = 50, max_val: float = 100, opts: dict[str, Any] | None = None, **kwargs: Any) -> SimpleControlRef:
        return self.add_progress_bar(value, max_val, opts=opts, **kwargs)  # type: ignore[attr-defined]

    def add_markdown(self, text_or_id: str, md_body: str | None = None, opts: dict[str, Any] | None = None, **kwargs: Any) -> SimpleControlRef:
        if md_body is not None:
            return self.add_markdown_view(text_or_id, md_body, opts=opts, **kwargs)  # type: ignore[attr-defined]
        return self.add_markdown_view(self._next_id("md"), text_or_id, opts=opts, **kwargs)  # type: ignore[attr-defined]

    def add_code_block(self, code: str, language: str = "python", opts: dict[str, Any] | None = None, **kwargs: Any) -> SimpleControlRef:
        return self.add_code_view(code, language, opts=opts, **kwargs)  # type: ignore[attr-defined]

    def add_radial_gauge(self, title: str, value: float = 50, opts: dict[str, Any] | None = None, **kwargs: Any) -> SimpleControlRef:
        return self.add_gauge(self._next_id("gauge"), title, value, opts=opts, **kwargs)  # type: ignore[attr-defined]

    def add_kpi_card(self, title: str, value: Any, subtitle: str = "", grade: str = "", opts: dict[str, Any] | None = None, **kwargs: Any) -> SimpleControlRef:
        return self.add_score_card(title, value, subtitle, grade, opts=opts, **kwargs)  # type: ignore[attr-defined]

    add_metric_card = add_kpi_card

    def add_status_indicator(self, text: str, kind: str = "success", opts: dict[str, Any] | None = None, **kwargs: Any) -> SimpleControlRef:
        return self.add_badge(f"● {text}", kind, opts=opts, **kwargs)  # type: ignore[attr-defined]

    def add_color_picker(self, initial_color: str = "#38bdf8", on_change: Callable[..., Any] | None = None, opts: dict[str, Any] | None = None, **kwargs: Any) -> SimpleControlRef:
        return self.add_color_well(initial_color, on_change=on_change, opts=opts, **kwargs)  # type: ignore[attr-defined]

    def add_color_grid(self, colors: list[str] | None = None, selected: str = "#0284c7", on_change: Callable[..., Any] | None = None, opts: dict[str, Any] | None = None, **kwargs: Any) -> SimpleControlRef:
        return self.add_color_palette(self._next_id("palette"), colors, selected, on_change=on_change, opts=opts, **kwargs)  # type: ignore[attr-defined]

    add_color_swatch_panel = add_color_grid

    def add_multi_list_box(self, items: list[str], selected: Any = None, on_change: Callable[..., Any] | None = None, opts: dict[str, Any] | None = None, **kwargs: Any) -> SimpleControlRef:
        return self.add_list_box(items, selected, on_change, opts=opts, **kwargs).multi_select(True)  # type: ignore[attr-defined]

    def add_tree_grid(self, nodes: list[Any], on_select: Callable[..., Any] | None = None, opts: dict[str, Any] | None = None, **kwargs: Any) -> SimpleControlRef:
        return self.add_tree_view(nodes, on_select=on_select, opts=opts, **kwargs)  # type: ignore[attr-defined]

    add_tree_table = add_tree_grid

    def add_file_path_bar(self, control_id: str, placeholder: str = "/tmp/demo/file.txt", opts: dict[str, Any] | None = None, **kwargs: Any) -> SimpleControlRef:
        return self.add_file_picker_field(control_id, placeholder, opts=opts, **kwargs)  # type: ignore[attr-defined]

    add_file_path_field = add_file_path_bar
    add_path_control = add_file_path_bar

    def add_theme_menu(self, control_id: str = "dd_theme", label: str = "Theme:", on_change: Callable[..., Any] | None = None) -> SimpleControlRef:
        return self.add_theme_selector(control_id, label, on_change=on_change)  # type: ignore[attr-defined]

    def add_alert_banner(self, message: str, style: str = "warning", opts: dict[str, Any] | None = None, **kwargs: Any) -> SimpleControlRef:
        return self.add_banner(message, style, opts=opts, **kwargs)  # type: ignore[attr-defined]

    def add_note_panel(self, title: str, body: str = "", opts: dict[str, Any] | None = None, **kwargs: Any) -> SimpleControlRef:
        return self.add_info_callout(title, body, "info", opts=opts, **kwargs)  # type: ignore[attr-defined]

    def add_count_badge(self, text: str, count: int = 0, opts: dict[str, Any] | None = None, **kwargs: Any) -> SimpleControlRef:
        return self.add_badge(f"{text} ({count})", "info", opts=opts, **kwargs)  # type: ignore[attr-defined]

    add_circular_badge = add_count_badge

    def add_divider_line(self, opts: dict[str, Any] | None = None, **kwargs: Any) -> SimpleControlRef:
        return self.add_divider(opts=opts, **kwargs)  # type: ignore[attr-defined]

    def add_header(self, title: str, subtitle: str = "", opts: dict[str, Any] | None = None, **kwargs: Any) -> SimpleControlRef:
        return self.add_heading(title, subtitle, opts=opts, **kwargs)  # type: ignore[attr-defined]

    def add_status_label(self, text_or_id: str, text_arg: str | None = None, opts: dict[str, Any] | None = None, **kwargs: Any) -> SimpleControlRef:
        return self.add_label(text_or_id, text_arg, opts=opts, **kwargs)  # type: ignore[attr-defined]

    def add_step_tracker(self, control_id: str, steps: list[str], current_index: int = 0, on_click: Callable[..., Any] | None = None, opts: dict[str, Any] | None = None, **kwargs: Any) -> SimpleControlRef:
        return self.add_breadcrumbs(control_id, steps, on_click=on_click, opts={"current_index": current_index, **(opts or {})}, **kwargs)  # type: ignore[attr-defined]

    def add_tab_pills(self, control_id: str, options: list[str], selected_index: int = 0, on_change: Callable[..., Any] | None = None, opts: dict[str, Any] | None = None, **kwargs: Any) -> SimpleControlRef:
        return self.add_pill_toggle(control_id, options, selected_index, on_change=on_change, opts=opts, **kwargs)  # type: ignore[attr-defined]

    def add_icon_segments(self, items: list[str], selected_index: int = 0, on_change: Callable[..., Any] | None = None, opts: dict[str, Any] | None = None, **kwargs: Any) -> SimpleControlRef:
        return self.add_segmented_control(items, selected_index, on_change=on_change, opts=opts, **kwargs)  # type: ignore[attr-defined]

    def add_action_bar(self, actions: list[Any], on_select: Callable[..., Any] | None = None, opts: dict[str, Any] | None = None, **kwargs: Any) -> SimpleControlRef:
        return self.add_quick_action_bar(actions, on_select=on_select, opts=opts, **kwargs)  # type: ignore[attr-defined]

    add_action_row = add_action_bar
    add_button_bar = add_action_bar

    def add_badged_list(self, items: list[Any], on_select: Callable[..., Any] | None = None, opts: dict[str, Any] | None = None, **kwargs: Any) -> SimpleControlRef:
        return self.add_list_group(items, on_select=on_select, opts=opts, **kwargs)  # type: ignore[attr-defined]

    def add_list_items(self, control_id: str, items: list[str]) -> Any:
        for item in items:
            self.add_list_item(control_id, item)  # type: ignore[attr-defined]
        return self

    def add_auto_form(self, schema: dict[str, dict[str, Any]], on_submit: Callable[..., Any] | None = None, submit_label: str = "Submit", card_title: str | None = None) -> dict[str, SimpleControlRef]:
        return self.auto_form(schema, on_submit=on_submit, submit_label=submit_label, card_title=card_title)  # type: ignore[attr-defined]

    def add_file_watcher(self, control_id: str, path_to_watch: str, on_event: Callable[..., Any] | None = None) -> SimpleControlRef:
        ref = self.add_status_indicator(f"Watching {path_to_watch}", "info").id(control_id)
        watcher = watch_path(
            path_to_watch,
            lambda ev, p: (
                self.set_text(control_id, f"● {ev}: {Path(p).name}"),  # type: ignore[attr-defined]
                invoke_callback(on_event, self, {"event": ev, "path": p}) if on_event else None,
            ),
        )
        watchers = getattr(self, "_watchers", [])
        watchers.append(watcher)
        self._watchers = watchers
        return ref

    # --- State, Form, Dialog & Utility Method Parity ---
    def set_checked(self, control_id: str, flag: bool) -> Any:
        return self.set_bool(control_id, flag)  # type: ignore[attr-defined]

    def set_many_texts(self, mapping: dict[str, Any]) -> Any:
        for cid, txt in mapping.items():
            self.set_text(cid, str(txt))  # type: ignore[attr-defined]
        return self

    def set_many_checked(self, mapping: dict[str, bool]) -> Any:
        for cid, flag in mapping.items():
            self.set_bool(cid, bool(flag))  # type: ignore[attr-defined]
        return self

    def set_many_numbers(self, mapping: dict[str, int | float]) -> Any:
        for cid, val in mapping.items():
            self.set_value(cid, val)  # type: ignore[attr-defined]
        return self

    def set_many_enabled(self, mapping: dict[str, bool]) -> Any:
        for cid, flag in mapping.items():
            ref = self.get_control(cid)  # type: ignore[attr-defined]
            if ref:
                ref.enabled(bool(flag))
        return self

    def set_many_visibility(self, mapping: dict[str, bool]) -> Any:
        for cid, flag in mapping.items():
            ref = self.get_control(cid)  # type: ignore[attr-defined]
            if ref:
                ref.visible(bool(flag))
        return self

    def set_many_errors(self, mapping: dict[str, str | None]) -> Any:
        for cid, err in mapping.items():
            ref = self.get_control(cid)  # type: ignore[attr-defined]
            if ref:
                if err:
                    ref.border(2, "var(--danger)", "solid").tooltip(str(err))
                else:
                    ref.border(1, "var(--card-border)", "solid").tooltip("")
        return self

    def set_many_placeholders(self, mapping: dict[str, str]) -> Any:
        for cid, ph in mapping.items():
            ref = self.get_control(cid)  # type: ignore[attr-defined]
            if ref:
                ref.placeholder(str(ph))
        return self

    def set_many_tooltips(self, mapping: dict[str, str]) -> Any:
        for cid, tip in mapping.items():
            ref = self.get_control(cid)  # type: ignore[attr-defined]
            if ref:
                ref.tooltip(str(tip))
        return self

    def toggle_enabled(self, control_id: str) -> bool:
        ref = self.get_control(control_id)  # type: ignore[attr-defined]
        return ref.toggle_enabled() if ref else False

    def toggle_visible(self, control_id: str) -> bool:
        ref = self.get_control(control_id)  # type: ignore[attr-defined]
        return ref.toggle_visible() if ref else False

    def toggle_controls_enabled(self, ids: list[str], enabled: bool | None = None) -> Any:
        for cid in ids:
            ref = self.get_control(cid)  # type: ignore[attr-defined]
            if ref:
                ref.enabled(not ref.is_enabled() if enabled is None else bool(enabled))
        return self

    def toggle_controls_visible(self, ids: list[str], visible: bool | None = None) -> Any:
        for cid in ids:
            ref = self.get_control(cid)  # type: ignore[attr-defined]
            if ref:
                ref.visible(not ref.is_visible() if visible is None else bool(visible))
        return self

    def toggle_window_theme(self, dark_key: str = "apple_dark", light_key: str = "apple_light") -> str:
        from .themes import get_theme
        is_dark = bool(get_theme(self.theme).get("is_dark", True))  # type: ignore[attr-defined]
        nxt = light_key if is_dark else dark_key
        self.set_theme(nxt, persist=True)  # type: ignore[attr-defined]
        return nxt

    def set_theme_safe(self, theme_key: str, persist: bool = True) -> Any:
        return self.set_theme(theme_key, persist=persist)  # type: ignore[attr-defined]

    def set_dark_theme(self, enabled: bool = True) -> Any:
        return self.set_theme("apple_dark" if enabled else "apple_light", persist=True)  # type: ignore[attr-defined]

    def set_form_values(self, values: dict[str, Any]) -> Any:
        return self.set_all(values)  # type: ignore[attr-defined]

    def values(self) -> dict[str, Any]:
        return self.get_form_values()  # type: ignore[attr-defined]

    def get(self, key: str, default: Any = None) -> Any:
        return self.get_state_or(key, default)  # type: ignore[attr-defined]

    def set(self, key: str, value: Any) -> Any:
        return self.set_state(key, value)  # type: ignore[attr-defined]

    def validate_form(self, rules: dict[str, Callable[[Any], str | bool | None] | dict[str, Any]]) -> dict[str, str]:
        """Validate control values against `{control_id: fn_or_rule_dict}` returning `{control_id: error}`."""
        errors: dict[str, str] = {}
        for cid, rule in rules.items():
            val = self.get_value(cid)  # type: ignore[attr-defined]
            if callable(rule):
                res = rule(val)
                if isinstance(res, str) and res:
                    errors[cid] = res
                elif res is False:
                    errors[cid] = "Invalid value"
            elif isinstance(rule, dict):
                s = "" if val is None else str(val).strip()
                if rule.get("required") and not s:
                    errors[cid] = str(rule.get("message") or "Required field")
                elif rule.get("minLength") and len(s) < int(rule["minLength"]):
                    errors[cid] = str(rule.get("message") or f"Must be at least {rule['minLength']} characters")
                elif rule.get("maxLength") and len(s) > int(rule["maxLength"]):
                    errors[cid] = str(rule.get("message") or f"Must be at most {rule['maxLength']} characters")
                elif rule.get("pattern") and not re.search(str(rule["pattern"]), s):
                    errors[cid] = str(rule.get("message") or "Invalid format")
        self.set_many_errors({cid: errors.get(cid) for cid in rules})
        return errors

    def to_html(self, hosted_mode: bool = False) -> str:
        return self.generate_html(hosted_mode=hosted_mode)  # type: ignore[attr-defined]

    def success(self, title: str, message: str = "", callback: Callable[..., Any] | None = None) -> Any:
        return self.fire({"title": title, "text": message, "icon": "success"}, callback=callback)  # type: ignore[attr-defined]

    def swal(self, *args: Any, **kwargs: Any) -> Any:
        return self.fire(*args, **kwargs)  # type: ignore[attr-defined]

    def show_confirm(self, message: str, title: str = "Confirm", callback: Callable[[bool], Any] | None = None) -> bool:
        return self.ask(message, title=title, callback=callback)  # type: ignore[attr-defined]

    def show_webview_file_dialog(self, opts: dict[str, Any] | None = None, callback: Callable[[str | None], Any] | None = None) -> str | None:
        return self.open_file(opts, callback=callback)  # type: ignore[attr-defined]

    def save_webview_file_dialog(self, opts: dict[str, Any] | None = None, callback: Callable[[str | None], Any] | None = None) -> str | None:
        return self.save_file(opts, callback=callback)  # type: ignore[attr-defined]

    open_file_dialog = show_webview_file_dialog
    save_file_dialog = save_webview_file_dialog

    def open_folder_dialog(self, opts: dict[str, Any] | None = None, callback: Callable[[str | None], Any] | None = None) -> str | None:
        return self.open_folder(opts, callback=callback)  # type: ignore[attr-defined]

    def send_notification(self, title: str, message: str = "") -> bool:
        return notify(title, message)

    def write_clipboard_sync(self, text: str) -> bool:
        return copy_to_clipboard(text)

    def read_clipboard(self) -> str:
        return read_clipboard_text()

    def write_file_atomic(self, file_path: str | Path, data: Any) -> Path:
        if isinstance(data, str):
            p = Path(file_path).expanduser()
            p.parent.mkdir(parents=True, exist_ok=True)
            p.write_text(data, encoding="utf-8")
            return p
        return save_state_to_file(file_path, data)

    def undo_stack(self, max_history: int = 50) -> Any:
        return self.enable_undo_redo(max_history=max_history)  # type: ignore[attr-defined]

    def save_state_json(self, app_id: str | None = None) -> Path:
        return self.save_app_state(app_id)  # type: ignore[attr-defined]

    def save_window_session(self, app_id: str | None = None) -> Path:
        return self.save_app_form_state(app_id)  # type: ignore[attr-defined]

    def set_padding(self, padding: int) -> Any:
        self.padding = int(padding)
        return self

    def set_spacing(self, spacing: int) -> Any:
        self.spacing = int(spacing)
        return self

    def set_responsive_layout(self, enabled: bool = True) -> Any:
        self.responsive = bool(enabled)
        return self

    def set_debug_mode(self, enabled: bool = True) -> Any:
        self.debug = bool(enabled)
        return self

    def set_background_color(self, color: str) -> Any:
        self.background_color = str(color)
        if getattr(self, "is_window_running", False):
            self.eval_js(f"document.documentElement.style.setProperty('--bg', {json.dumps(str(color))});")  # type: ignore[attr-defined]
        return self

    def set_font_color(self, color: str) -> Any:
        self.font_color = str(color)
        if getattr(self, "is_window_running", False):
            self.eval_js(f"document.documentElement.style.setProperty('--fg', {json.dumps(str(color))});document.documentElement.style.setProperty('--theme-fg', {json.dumps(str(color))});")  # type: ignore[attr-defined]
        return self

    def set_caption(self, control_id: str, caption: str) -> Any:
        return self.set_text(control_id, caption)  # type: ignore[attr-defined]

    def set_subtitle(self, control_id: str, subtitle: str) -> Any:
        spec = self.find_control(control_id)  # type: ignore[attr-defined]
        if spec:
            spec["subtitle"] = str(subtitle)
        return self

    def set_focus(self, control_id: str) -> Any:
        ref = self.get_control(control_id)  # type: ignore[attr-defined]
        if ref:
            ref.focus()
        return self

    def set_control_enabled(self, control_id: str, flag: bool = True) -> Any:
        ref = self.get_control(control_id)  # type: ignore[attr-defined]
        if ref:
            ref.enabled(flag)
        return self

    def set_control_visible(self, control_id: str, flag: bool = True) -> Any:
        ref = self.get_control(control_id)  # type: ignore[attr-defined]
        if ref:
            ref.visible(flag)
        return self

    def set_control_alignment(self, control_id: str, alignment: str) -> Any:
        ref = self.get_control(control_id)  # type: ignore[attr-defined]
        if ref:
            ref.align(alignment)
        return self

    def set_control_expand_fill(self, control_id: str, expand: bool = True) -> Any:
        ref = self.get_control(control_id)  # type: ignore[attr-defined]
        if ref:
            ref.expand_fill(expand)
        return self

    def set_loading(self, control_id: str, loading: bool = True) -> Any:
        spec = self.find_control(control_id)  # type: ignore[attr-defined]
        if spec:
            spec["loading"] = bool(loading)
        return self.set_control_enabled(control_id, not bool(loading))

    def watch_path(self, target_path: str | Path, callback: Callable[[str, str], Any], interval_ms: int = 500) -> Any:
        watcher = watch_path(target_path, callback, interval_ms=interval_ms)
        watchers = getattr(self, "_watchers", [])
        watchers.append(watcher)
        self._watchers = watchers
        return watcher

    def set_secret(self, account: str, value: str, service: str | None = None) -> bool:
        return set_secret(service or self.get_app_id(), account, value)  # type: ignore[attr-defined]

    def get_secret(self, account: str, service: str | None = None) -> str | None:
        return get_secret(service or self.get_app_id(), account)  # type: ignore[attr-defined]

    def delete_secret(self, account: str, service: str | None = None) -> bool:
        return delete_secret(service or self.get_app_id(), account)  # type: ignore[attr-defined]

    def single_instance(self, app_id: str | None = None) -> bool:
        lock = request_single_instance_lock(app_id or self.get_app_id())  # type: ignore[attr-defined]
        if lock.acquired:
            self._single_instance_lock = lock
        return lock.acquired

    def add_tray_icon(self, tooltip: str = "", icon: str = "⚡", opts: dict[str, Any] | None = None) -> SimpleControlRef:
        spec = {"control_type": "tray_icon", "tooltip": tooltip, "icon": icon, **(opts or {})}
        return self._register_control(spec, non_visual=True)  # type: ignore[attr-defined]

    # ------------------------------------------------------------------
    # Native Window Geometries, Appearance & Manipulation APIs
    # ------------------------------------------------------------------
    def set_position(self, x: int, y: int) -> Any:
        self._x = int(x)
        self._y = int(y)
        wv = getattr(self, "_webview_window", None)
        if wv is not None:
            try:
                wv.move(self._x, self._y)
            except Exception:
                pass
        return self

    def get_position(self) -> tuple[int, int]:
        wv = getattr(self, "_webview_window", None)
        if wv is not None:
            try:
                return (int(getattr(wv, "x", 0)), int(getattr(wv, "y", 0)))
            except Exception:
                pass
        return (int(getattr(self, "_x", 0) or 0), int(getattr(self, "_y", 0) or 0))

    def set_bounds(self, x: int, y: int, width: int, height: int) -> Any:
        self.set_position(x, y)
        self.set_size(width, height)  # type: ignore[attr-defined]
        return self

    def get_bounds(self) -> dict[str, int]:
        x, y = self.get_position()
        return {"x": x, "y": y, "width": int(self.width), "height": int(self.height)}  # type: ignore[attr-defined]

    def center(self) -> Any:
        disp = get_primary_display()
        wa = disp.get("workArea") or disp
        dx = int(wa.get("x", 0))
        dy = int(wa.get("y", 0))
        dw = int(wa.get("width", 1440))
        dh = int(wa.get("height", 900))
        cx = dx + max(0, (dw - int(self.width)) // 2)  # type: ignore[attr-defined]
        cy = dy + max(0, (dh - int(self.height)) // 2)  # type: ignore[attr-defined]
        return self.set_position(cx, cy)

    def snap_to_edge(self, edge: str = "left") -> Any:
        disp = get_primary_display()
        wa = disp.get("workArea") or disp
        x0 = int(wa.get("x", 0))
        y0 = int(wa.get("y", 0))
        sw = int(wa.get("width", 1440))
        sh = int(wa.get("height", 900))
        e = str(edge).strip().lower()
        if e == "left":
            return self.set_bounds(x0, y0, sw // 2, sh)
        if e == "right":
            return self.set_bounds(x0 + sw // 2, y0, sw // 2, sh)
        if e == "top":
            return self.set_bounds(x0, y0, sw, sh // 2)
        if e == "bottom":
            return self.set_bounds(x0, y0 + sh // 2, sw, sh // 2)
        return self.center()

    def maximize(self) -> Any:
        self._maximized = True
        wv = getattr(self, "_webview_window", None)
        if wv is not None:
            try:
                wv.maximize()
            except Exception:
                pass
        return self

    def unmaximize(self) -> Any:
        self._maximized = False
        wv = getattr(self, "_webview_window", None)
        if wv is not None:
            try:
                wv.restore()
            except Exception:
                pass
        return self

    unmaximize_window = unmaximize
    restore = unmaximize

    def hide_window(self) -> Any:
        self._hidden = True
        wv = getattr(self, "_webview_window", None)
        if wv is not None:
            try:
                wv.hide()
            except Exception:
                pass
        return self

    def show_window(self) -> Any:
        self._hidden = False
        wv = getattr(self, "_webview_window", None)
        if wv is not None:
            try:
                wv.show()
            except Exception:
                pass
        return self

    def focus_window(self) -> Any:
        wv = getattr(self, "_webview_window", None)
        if wv is not None:
            try:
                wv.show()
            except Exception:
                pass
        if getattr(self, "is_window_running", False):
            self.eval_js("window.focus && window.focus();")  # type: ignore[attr-defined]
        return self

    def set_fullscreen(self, flag: bool = True) -> Any:
        want = bool(flag)
        if bool(getattr(self, "fullscreen", False)) != want:
            self.toggle_fullscreen()  # type: ignore[attr-defined]
        return self

    def set_resizable(self, flag: bool = True) -> Any:
        self._resizable = bool(flag)
        return self

    def set_min_size(self, width: int, height: int) -> Any:
        self._min_size = (int(width), int(height))
        return self

    def set_max_size(self, width: int, height: int) -> Any:
        self._max_size = (int(width), int(height))
        return self

    def set_fixed_size(self, width: int, height: int) -> Any:
        self.set_resizable(False)
        self.set_min_size(width, height)
        self.set_max_size(width, height)
        return self.set_size(width, height)  # type: ignore[attr-defined]

    def set_aspect_ratio(self, ratio: float) -> Any:
        self._aspect_ratio = float(ratio)
        return self

    def set_opacity(self, opacity: float) -> Any:
        val = max(0.05, min(1.0, float(opacity)))
        self._opacity = val
        if getattr(self, "is_window_running", False):
            self.eval_js(f"document.body.style.opacity = {json.dumps(str(val))};")  # type: ignore[attr-defined]
        return self

    def set_vibrancy(self, material: str = "sidebar") -> Any:
        self._vibrancy = str(material)
        return self

    def set_background_blur(self, enabled: bool = True) -> Any:
        self._background_blur = bool(enabled)
        return self

    def set_corner_radius(self, px: int) -> Any:
        self._corner_radius = int(px)
        return self

    def set_has_shadow(self, flag: bool = True) -> Any:
        self._has_shadow = bool(flag)
        return self

    def set_window_appearance(self, mode: str = "dark") -> Any:
        self._window_appearance = str(mode)
        return self

    def set_window_level(self, level: str = "normal") -> Any:
        is_top = str(level).strip().lower() in ("floating", "top", "always_on_top", "modal")
        return self.set_always_on_top(is_top)  # type: ignore[attr-defined]

    def set_ignores_mouse_events(self, ignore: bool = True) -> Any:
        self._ignores_mouse_events = bool(ignore)
        if getattr(self, "is_window_running", False):
            self.eval_js(f"document.body.style.pointerEvents = {'\"none\"' if ignore else '\"auto\"'};")  # type: ignore[attr-defined]
        return self

    def set_closable(self, flag: bool = True) -> Any:
        self._closable = bool(flag)
        return self

    def set_minimizable(self, flag: bool = True) -> Any:
        self._minimizable = bool(flag)
        return self

    def set_maximizable(self, flag: bool = True) -> Any:
        self._maximizable = bool(flag)
        return self

    def set_movable(self, flag: bool = True) -> Any:
        self._movable = bool(flag)
        return self

    def set_movable_by_window_background(self, flag: bool = True) -> Any:
        self._movable_by_bg = bool(flag)
        return self

    def set_titlebar_visible(self, flag: bool = True) -> Any:
        self._frameless = not bool(flag)
        return self

    def shake_window(self) -> Any:
        if getattr(self, "is_window_running", False):
            self.eval_js(  # type: ignore[attr-defined]
                "var r=document.getElementById('rad_responsive_root')||document.body;"
                "r.classList.remove('sg-shake');void r.offsetWidth;r.classList.add('sg-shake');"
            )
        return self

    trigger_shake = shake_window

    # ------------------------------------------------------------------
    # Headless Test Dispatch Helpers
    # ------------------------------------------------------------------
    def trigger_event(self, control_id: str, event_type: str, val: Any = None) -> Any:
        return self._dispatch_ipc("handleControlEventIPC", [control_id, event_type, val])  # type: ignore[attr-defined]

    def trigger_click(self, control_id: str, val: Any = None) -> Any:
        return self.trigger_event(control_id, "click", val)

    def trigger_change(self, control_id: str, val: Any = None) -> Any:
        return self.trigger_event(control_id, "change", val)

    def trigger_enter(self, control_id: str, val: Any = None) -> Any:
        return self.trigger_event(control_id, "enter", val)

    def trigger_shortcut(self, chord: str) -> Any:
        norm = str(chord).strip().lower().replace("cmd+", "meta+")
        return self._dispatch_ipc("handleShortcutIPC", [norm])  # type: ignore[attr-defined]

    # ------------------------------------------------------------------
    # Additional Table, Master-Detail, Console, W3 & VLang Helpers
    # ------------------------------------------------------------------
    def get_table_headers(self, control_id: str) -> list[str]:
        spec = self.find_control(control_id)  # type: ignore[attr-defined]
        return list(spec.get("headers") or []) if spec else []

    def get_table_rows(self, control_id: str) -> list[list[Any]]:
        spec = self.find_control(control_id)  # type: ignore[attr-defined]
        return [list(r) for r in (spec.get("rows") or [])] if spec else []

    def get_table_objects(self, control_id: str) -> list[dict[str, Any]]:
        headers = self.get_table_headers(control_id)
        rows = self.get_table_rows(control_id)
        return [{headers[i] if i < len(headers) else f"col_{i}": val for i, val in enumerate(r)} for r in rows]

    def add_table_row(self, control_id: str, row: list[Any]) -> Any:
        return self.append_table_row(control_id, row)  # type: ignore[attr-defined]

    def remove_table_row(self, control_id: str, index: int) -> Any:
        spec = self.find_control(control_id)  # type: ignore[attr-defined]
        if spec:
            rows = list(spec.get("rows") or [])
            if 0 <= int(index) < len(rows):
                rows.pop(int(index))
                self.set_table_rows(control_id, rows)  # type: ignore[attr-defined]
        return self

    def select_table_row(self, control_id: str, index: int) -> Any:
        spec = self.find_control(control_id)  # type: ignore[attr-defined]
        if spec:
            rows = spec.get("rows") or []
            val = rows[int(index)] if 0 <= int(index) < len(rows) else None
            self.set_value(control_id, val)  # type: ignore[attr-defined]
        return self

    def export_table_csv(self, control_id: str, file_path: str | Path | None = None) -> str:
        import csv
        import io
        buf = io.StringIO()
        writer = csv.writer(buf)
        headers = self.get_table_headers(control_id)
        if headers:
            writer.writerow(headers)
        for row in self.get_table_rows(control_id):
            writer.writerow(row)
        csv_text = buf.getvalue()
        if file_path is not None:
            self.write_file_atomic(file_path, csv_text)
        return csv_text

    def export_table_json(self, control_id: str, file_path: str | Path | None = None) -> str:
        json_text = json.dumps(self.get_table_objects(control_id), indent=2, ensure_ascii=False)
        if file_path is not None:
            self.write_file_atomic(file_path, json_text)
        return json_text

    def bind_master_detail(
        self,
        table_id: str,
        column_to_control_map: dict[Any, str] | list[str | None],
        on_row_select: Callable[..., Any] | None = None,
    ) -> Any:
        def _on_pick(w: Any, row_pid: Any) -> None:
            rows = self.get_table_rows(table_id)
            picked = next((r for r in rows if r and str(r[0]) == str(row_pid)), rows[0] if rows else [])
            if isinstance(column_to_control_map, list):
                for idx, target_cid in enumerate(column_to_control_map):
                    if target_cid and idx < len(picked):
                        w.set_value(target_cid, picked[idx])
            elif isinstance(column_to_control_map, dict):
                headers = self.get_table_headers(table_id)
                for col_key, target_cid in column_to_control_map.items():
                    if not target_cid:
                        continue
                    idx = int(col_key) if isinstance(col_key, int) else (headers.index(col_key) if col_key in headers else -1)
                    if 0 <= idx < len(picked):
                        w.set_value(target_cid, picked[idx])
            if on_row_select:
                invoke_callback(on_row_select, w, picked)

        self.on_click(table_id, _on_pick)  # type: ignore[attr-defined]
        return self

    def bind_tab_views(
        self,
        tab_control_id: str,
        view_groups_map: dict[Any, list[str]],
        on_tab_change: Callable[..., Any] | None = None,
    ) -> Any:
        def _apply(w: Any, active_key: Any) -> None:
            all_ids = {cid for ids in view_groups_map.values() for cid in ids}
            active_ids = set(view_groups_map.get(active_key) or view_groups_map.get(str(active_key), []))
            if not active_ids and isinstance(active_key, str) and active_key.isdigit():
                active_ids = set(view_groups_map.get(int(active_key), []))
            w.hide_controls(list(all_ids - active_ids))
            w.show_controls(list(active_ids))
            if on_tab_change:
                invoke_callback(on_tab_change, w, active_key)

        self.on_change(tab_control_id, _apply)  # type: ignore[attr-defined]
        return self

    apply_tab_view = bind_tab_views

    def bind_table_filter(
        self,
        search_control_id: str,
        table_id: str,
        source_rows: list[list[Any]] | Callable[[], list[list[Any]]],
        options_or_cb: Any = None,
    ) -> Any:
        def _filter(w: Any, query: Any) -> None:
            rows = source_rows() if callable(source_rows) else list(source_rows)
            q = str(query or "").strip().lower()
            if not q:
                filtered = rows
            elif callable(options_or_cb):
                filtered = [r for r in rows if options_or_cb(r, q)]
            else:
                cols = options_or_cb.get("columns") if isinstance(options_or_cb, dict) else None
                filtered = [
                    r for r in rows
                    if any(
                        q in str(r[idx] if isinstance(cols, list) and idx < len(r) else cell).lower()
                        for idx, cell in ([(c, r[c] if c < len(r) else "") for c in cols] if isinstance(cols, list) else enumerate(r))
                    )
                ]
            w.set_table_rows(table_id, filtered)
            if isinstance(options_or_cb, dict) and options_or_cb.get("countControlId"):
                w.set_text(options_or_cb["countControlId"], str(len(filtered)))

        self.on_change(search_control_id, _filter)  # type: ignore[attr-defined]
        return self

    # Console / List / Batch helpers
    def append_console(self, control_id: str, text: str) -> Any:
        return self.append_log_entry(control_id, "INFO", text)  # type: ignore[attr-defined]

    def append_line(self, control_id: str, line: str) -> Any:
        ref = self.get_control(control_id)  # type: ignore[attr-defined]
        if ref:
            ref.append_line(line)
        return self

    def append_text(self, control_id: str, text: str) -> Any:
        ref = self.get_control(control_id)  # type: ignore[attr-defined]
        if ref:
            ref.append_text(text)
        return self

    def append_log_entries(self, control_id: str, entries: list[Any]) -> Any:
        for entry in entries:
            if isinstance(entry, dict):
                self.append_log_entry(control_id, str(entry.get("level", "INFO")), str(entry.get("message", "")))  # type: ignore[attr-defined]
            else:
                self.append_log_entry(control_id, "INFO", str(entry))  # type: ignore[attr-defined]
        return self

    def clear_console(self, control_id: str) -> Any:
        spec = self.find_control(control_id)  # type: ignore[attr-defined]
        if spec:
            spec["lines"] = []
        return self.set_text(control_id, "")  # type: ignore[attr-defined]

    def get_list_items(self, control_id: str) -> list[Any]:
        spec = self.find_control(control_id)  # type: ignore[attr-defined]
        return list(spec.get("options") or []) if spec else []

    def get_list_count(self, control_id: str) -> int:
        return len(self.get_list_items(control_id))

    def remove_list_item(self, control_id: str, index: int) -> Any:
        items = self.get_list_items(control_id)
        if 0 <= int(index) < len(items):
            items.pop(int(index))
            self.set_list_items(control_id, items)
        return self

    def clear_list_selection(self, control_id: str) -> Any:
        return self.set_value(control_id, "")  # type: ignore[attr-defined]

    def update_list_items(self, control_id: str, items: list[Any]) -> Any:
        return self.set_list_items(control_id, items)

    def clear_input(self, control_id: str) -> Any:
        return self.set_text(control_id, "")  # type: ignore[attr-defined]

    def clear_inputs(self, ids: list[str]) -> Any:
        for cid in ids:
            self.set_text(cid, "")  # type: ignore[attr-defined]
        return self

    clear_many = clear_inputs

    def get_values(self) -> dict[str, Any]:
        return self.get_form_values()  # type: ignore[attr-defined]

    get_all_values = get_values

    def set_values(self, values: dict[str, Any]) -> Any:
        return self.set_all(values)  # type: ignore[attr-defined]

    def reset_form(self) -> Any:
        return self.clear_form()  # type: ignore[attr-defined]

    def get_checked(self, control_id: str) -> bool:
        return bool(self.get_bool(control_id))  # type: ignore[attr-defined]

    def enable_all(self) -> Any:
        return self.enable_controls(self.list_controls())  # type: ignore[attr-defined]

    enable_all_controls = enable_all

    def disable_all(self) -> Any:
        return self.disable_controls(self.list_controls())  # type: ignore[attr-defined]

    disable_all_controls = disable_all

    def flash_control(self, control_id: str) -> Any:
        ref = self.get_control(control_id)  # type: ignore[attr-defined]
        if ref:
            ref.flash()
        return self

    def highlight_control(self, control_id: str, duration_ms: int = 900) -> Any:
        ref = self.get_control(control_id)  # type: ignore[attr-defined]
        if ref:
            ref.highlight(duration_ms)
        return self

    def get_html(self, control_id: str) -> str:
        spec = self.find_control(control_id)  # type: ignore[attr-defined]
        return str(spec.get("text", "")) if spec else ""

    def get_theme(self) -> str:
        return str(getattr(self, "theme", "apple_dark"))

    def is_dark_theme(self) -> bool:
        from .themes import get_theme
        return bool(get_theme(self.get_theme()).get("is_dark", True))

    def follow_system_theme(self, dark_key: str = "apple_dark", light_key: str = "apple_light") -> Any:
        app = get_system_appearance()
        self.set_theme(dark_key if app.get("is_dark") else light_key, persist=False)  # type: ignore[attr-defined]
        return self

    # Dialog & System Parity Shorthands
    def alert(self, message: str, title: str = "Notice", callback: Callable[..., Any] | None = None) -> Any:
        return self.show_alert(message, title=title, callback=callback)  # type: ignore[attr-defined]

    def question(self, message: str, title: str = "Confirm", callback: Callable[..., Any] | None = None) -> bool:
        return self.ask(message, title=title, callback=callback)  # type: ignore[attr-defined]

    def error_dialog(self, title: str, message: str = "", callback: Callable[..., Any] | None = None) -> Any:
        return self.error(title, message, callback=callback)  # type: ignore[attr-defined]

    def browse_file(self, opts: dict[str, Any] | None = None, callback: Callable[..., Any] | None = None) -> str | None:
        return self.open_file(opts, callback=callback)  # type: ignore[attr-defined]

    def browse_folder(self, opts: dict[str, Any] | None = None, callback: Callable[..., Any] | None = None) -> str | None:
        return self.open_folder(opts, callback=callback)  # type: ignore[attr-defined]

    open_webview_file_dialog = browse_file
    open_webview_folder_dialog = browse_folder

    def open_url(self, url: str) -> bool:
        return open_url(url)

    open_external = open_url

    def open_path(self, target_path: str | Path) -> bool:
        return open_path(target_path)

    def reveal_in_folder(self, target_path: str | Path) -> bool:
        return reveal_in_folder(target_path)

    def open_in_terminal(self, target_path: str | Path | None = None) -> bool:
        return open_in_terminal(target_path)

    def open_in_editor(self, target_path: str | Path) -> bool:
        return open_in_editor(target_path)

    def move_to_trash(self, target_path: str | Path) -> bool:
        return move_to_trash(target_path)

    def notify(self, title: str, message: str = "") -> bool:
        return notify(title, message)

    def prevent_sleep(self, reason: str = "py_simplegui active") -> Any:
        return prevent_sleep(reason)

    def get_displays(self) -> list[dict[str, Any]]:
        return get_displays()

    def get_system_places(self) -> list[dict[str, str]]:
        return get_system_places()

    def save_state_to_file(self, file_path: str | Path, data: Any) -> Path:
        return save_state_to_file(file_path, data)

    def load_state_json(self, app_id: str | None = None) -> dict[str, Any]:
        return self.load_app_state(app_id)  # type: ignore[attr-defined]

    def restore_window_session(self, app_id: str | None = None) -> bool:
        return self.restore_app_form_state(app_id)  # type: ignore[attr-defined]

    def get_clipboard_text(self) -> str:
        return read_clipboard_text()

    def copy_image_to_clipboard(self, png_bytes: bytes) -> bool:
        return write_clipboard_image(png_bytes)

    def get_clipboard_image(self) -> bytes | None:
        return read_clipboard_image()

    clipboard = clipboard

    def redactor(self, text: str, force: bool = False) -> str:
        return redact_system_info(text, force=force)

    # Window Lifecycle / Bounds Shorthands
    def center_window(self) -> Any:
        return self.center()

    def close_window(self) -> None:
        self.close()  # type: ignore[attr-defined]

    exit = close_window
    exit_app = close_window
    exit_application = close_window
    quit_application = close_window

    def maximize_window(self) -> Any:
        return self.maximize()

    def minimize_window(self) -> Any:
        return self.minimize()  # type: ignore[attr-defined]

    def hide_app(self) -> Any:
        return self.hide_window()

    def on_close(self, handler: Callable[..., Any]) -> Any:
        return self.on_lifecycle("close", handler)  # type: ignore[attr-defined]

    # Nameless VLang / Pack / W3 Shorthand Parity
    def button(self, caption: str, on_click: Callable[..., Any] | None = None) -> SimpleControlRef:
        return self.add_button(caption, on_click)  # type: ignore[attr-defined]

    def checkbox(self, label: str, checked: bool = False, on_change: Callable[..., Any] | None = None) -> SimpleControlRef:
        return self.add_checkbox(label, checked, on_change=on_change)  # type: ignore[attr-defined]

    def dropdown(self, items: list[str], selected: Any = None, on_change: Callable[..., Any] | None = None) -> SimpleControlRef:
        return self.add_dropdown(items, selected, on_change)  # type: ignore[attr-defined]

    def heading(self, title: str, subtitle: str = "") -> SimpleControlRef:
        return self.add_heading(title, subtitle)  # type: ignore[attr-defined]

    def subheading(self, title: str) -> SimpleControlRef:
        return self.add_subheading(title)  # type: ignore[attr-defined]

    def label(self, text: str) -> SimpleControlRef:
        return self.add_label(text)  # type: ignore[attr-defined]

    def divider(self) -> SimpleControlRef:
        return self.add_divider()  # type: ignore[attr-defined]

    def input(self, placeholder: str = "", initial_val: str = "") -> SimpleControlRef:
        return self.add_text_input(placeholder, initial_val)  # type: ignore[attr-defined]

    def input_named(self, control_id: str, initial_val: str = "", placeholder: str = "") -> SimpleControlRef:
        return self.add_input(control_id, initial_val, placeholder)  # type: ignore[attr-defined]

    def textarea(self, placeholder: str = "", initial_val: str = "") -> SimpleControlRef:
        return self.add_text_area(placeholder, initial_val)  # type: ignore[attr-defined]

    def textarea_named(self, control_id: str, initial_val: str = "", placeholder: str = "") -> SimpleControlRef:
        return self.add_text_area(placeholder, initial_val).id(control_id)  # type: ignore[attr-defined]

    def slider(self, min_val: float = 0, max_val: float = 100, value: float = 50, on_change: Callable[..., Any] | None = None) -> SimpleControlRef:
        return self.add_slider(min_val, max_val, value, on_change=on_change)  # type: ignore[attr-defined]

    def toggle(self, label: str, checked: bool = False, on_change: Callable[..., Any] | None = None) -> SimpleControlRef:
        return self.add_switch(label, checked, on_change=on_change)  # type: ignore[attr-defined]

    toggle_switch = toggle

    def progress(self, value: float = 0, max_val: float = 100) -> SimpleControlRef:
        return self.add_progress_bar(value, max_val)  # type: ignore[attr-defined]

    def radio(self, label: str, group_name: str, checked: bool = False) -> SimpleControlRef:
        return self.add_radio(label, group_name, checked)  # type: ignore[attr-defined]

    def table(self, headers: list[str], rows: list[list[Any]]) -> SimpleControlRef:
        return self.add_table(headers, rows)  # type: ignore[attr-defined]

    def table_named(self, control_id: str, headers: list[str], rows: list[list[Any]]) -> SimpleControlRef:
        return self.add_table(control_id, headers, rows)  # type: ignore[attr-defined]

    def number(self, min_val: float = 0, max_val: float = 100, value: float = 0) -> SimpleControlRef:
        return self.add_stepper(min_val, max_val, value)  # type: ignore[attr-defined]

    def segmented(self, items: list[str], selected_index: int = 0) -> SimpleControlRef:
        return self.add_segmented_control(items, selected_index)  # type: ignore[attr-defined]

    def section(self, title: str, subtitle: str = "") -> SimpleControlRef:
        return self.add_section_header(title, subtitle)  # type: ignore[attr-defined]

    def status_bar(self, text: str = "Ready") -> SimpleControlRef:
        return self.add_status_bar(text)  # type: ignore[attr-defined]

    def menu_bar(self, control_id: str, menus: list[dict[str, Any]], on_click: Callable[..., Any] | None = None) -> SimpleControlRef:
        return self.add_menu_bar(control_id, menus, on_click=on_click)  # type: ignore[attr-defined]

    def tool_bar(self, control_id: str, items: list[str], on_click: Callable[..., Any] | None = None) -> SimpleControlRef:
        return self.add_toolbar(control_id, items, on_click=on_click)  # type: ignore[attr-defined]

    def copy_button(self, text: str, copy_text: str | None = None) -> SimpleControlRef:
        return self.add_copy_button(text, copy_text=copy_text)  # type: ignore[attr-defined]

    def loading_button(self, text: str, on_click: Callable[..., Any] | None = None) -> SimpleControlRef:
        return self.add_loading_button(text, on_click=on_click)  # type: ignore[attr-defined]

    def raw_html(self, html_str: str) -> SimpleControlRef:
        return self.add_html_view(html_str)  # type: ignore[attr-defined]

    # W3 & remaining descriptive widget shorthands
    def add_w3_animated_input(self, placeholder: str = "", value: str = "", on_change: Callable[..., Any] | None = None) -> SimpleControlRef:
        return self.add_animated_input(placeholder, value, on_change=on_change)  # type: ignore[attr-defined]

    def add_w3_badge(self, text: str, badge_type: str = "info") -> SimpleControlRef:
        return self.add_badge(text, badge_type)  # type: ignore[attr-defined]

    def add_w3_button_group(self, buttons: list[Any], on_click: Callable[..., Any] | None = None) -> SimpleControlRef:
        return self.add_button_group(buttons, on_click=on_click)  # type: ignore[attr-defined]

    def add_w3_card(self, title: str = "", body: str = "") -> SimpleControlRef:
        return self.paper(title, body)

    def add_w3_code(self, code: str, language: str = "python") -> SimpleControlRef:
        return self.add_code_view(code, language)  # type: ignore[attr-defined]

    def add_w3_display(self, title: str, subtitle: str = "") -> SimpleControlRef:
        return self.add_hero_banner(title, subtitle)  # type: ignore[attr-defined]

    def add_w3_dropdown(self, items: list[str], selected: Any = None, on_change: Callable[..., Any] | None = None) -> SimpleControlRef:
        return self.add_dropdown(items, selected, on_change)  # type: ignore[attr-defined]

    def add_w3_list(self, items: list[Any], on_select: Callable[..., Any] | None = None) -> SimpleControlRef:
        return self.add_list_group(items, on_select=on_select)  # type: ignore[attr-defined]

    def add_w3_modal(self, title: str, body: str = "", on_confirm: Callable[..., Any] | None = None) -> SimpleControlRef:
        return self.add_modal(title, body, on_confirm)

    def add_w3_panel(self, title: str, body: str = "") -> SimpleControlRef:
        return self.add_info_callout(title, body)  # type: ignore[attr-defined]

    def add_w3_sidebar(self, items: list[Any], on_select: Callable[..., Any] | None = None) -> SimpleControlRef:
        return self.add_nav_rail(items, on_select=on_select)  # type: ignore[attr-defined]

    def add_w3_slideshow(self, items: list[Any]) -> SimpleControlRef:
        return self.add_carousel(items)

    def add_w3_tooltip(self, text: str, content: str = "") -> SimpleControlRef:
        return self.popover(text, content=content)

    def chat_thread(self, control_id: str, messages: list[dict[str, str]] | None = None) -> SimpleControlRef:
        return self.add_chat_thread(control_id, messages)  # type: ignore[attr-defined]
    kpi_card = add_kpi_card
    multi_series_chart = lambda self, cid, chart_type="line", height=160, series=None, labels=None: self.add_chart(cid, chart_type, height, series, labels)  # type: ignore[attr-defined]
    property_grid = lambda self, cid, props: self.add_property_grid(cid, props)  # type: ignore[attr-defined]
    qr_code = lambda self, cid, text, size=140: self.add_qr_code(cid, text, size)  # type: ignore[attr-defined]
    spreadsheet_grid = lambda self, cid, headers, rows: self.add_table(cid, headers, rows)  # type: ignore[attr-defined]
    unit_input = lambda self, cid, value=0, unit="ms": self.add_unit_input(cid, value, unit)  # type: ignore[attr-defined]
    log_viewer = lambda self, cid, entries=None, height=180: self.add_log_viewer(cid, entries, height)  # type: ignore[attr-defined]
    log_console = lambda self, cid, height=160, lines=None: self.add_console(cid, height, lines)  # type: ignore[attr-defined]
    prompt_composer = lambda self, cid, placeholder="Type a prompt...", on_send=None: self.add_prompt_composer(cid, placeholder, on_send)  # type: ignore[attr-defined]
    drop_zone = add_drop_zone
    form_drop_zone = add_drop_zone
    calendar_view = add_calendar_view
    media_player = add_media_player
    knob = add_knob
    tag_input = add_tag_input
    user_profile = add_user_profile_card
    filter_builder = query_builder
    flow_canvas = node_graph
    schedule_picker = cron_builder
    byte_inspector = hex_viewer
    gantt_chart = gantt_timeline
    audio_recorder = mic_recorder
    hotkey_help_modal = lambda self, button_text="⌨️ Shortcuts": self.add_shortcut_help_modal(button_text)  # type: ignore[attr-defined]
    health_indicator = lambda self, cid, fn, interval_ms=5000: self.add_health_pill(cid, fn, interval_ms)  # type: ignore[attr-defined]

    def add_activity_heatmap(self, control_id: str = "heatmap", title: str = "Activity", values: list[int] | None = None) -> SimpleControlRef:
        cells = list(values or [1, 3, 2, 4, 0, 2, 5, 3, 1, 4, 2, 5, 0, 1])
        boxes = "".join(
            f'<span style="width:14px;height:14px;border-radius:3px;display:inline-block;'
            f'background:color-mix(in srgb,var(--accent) {18 + min(80, int(v)*16)}%,transparent);" title="{_esc(v)}"></span>'
            for v in cells
        )
        return self._mid_html("activity_heatmap", f'<div><div style="font-size:12px;font-weight:700;margin-bottom:4px;">{_esc(title)}</div><div style="display:flex;gap:4px;flex-wrap:wrap;">{boxes}</div></div>', control_id)

    heatmap = add_activity_heatmap

    def add_activity_rings(self, control_id: str = "rings", title: str = "Goals", value: float = 72) -> SimpleControlRef:
        return self.add_circular_progress(control_id, value, title)  # type: ignore[attr-defined]

    activity_rings = add_activity_rings

    def add_product_card(self, title: str = "Product", price: str = "$19", subtitle: str = "", cta: str = "Buy") -> SimpleControlRef:
        return self.paper(title, f"{price} — {subtitle}".strip(" —"), footer=cta)

    product_card = add_product_card

