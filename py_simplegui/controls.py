"""Fluent control reference (`SimpleControlRef`) and flexible callback invocation helpers."""

from __future__ import annotations

import asyncio
import inspect
import re
from typing import Any, Callable

_CAMEL_RE_1 = re.compile(r"(.)([A-Z][a-z]+)")
_CAMEL_RE_2 = re.compile(r"([a-z0-9])([A-Z])")


def camel_to_snake(name: str) -> str:
    s1 = _CAMEL_RE_1.sub(r"\1_\2", name)
    return _CAMEL_RE_2.sub(r"\1_\2", s1).lower()


def invoke_callback(cb: Callable[..., Any] | None, win: Any, val: Any = None) -> Any:
    """Invoke a callback supporting 0, 1 (win), or 2 (win, val) arguments and async coroutines."""
    if cb is None or not callable(cb):
        return None
    try:
        sig = inspect.signature(cb)
        params = [
            p
            for p in sig.parameters.values()
            if p.kind in (inspect.Parameter.POSITIONAL_ONLY, inspect.Parameter.POSITIONAL_OR_KEYWORD)
        ]
        has_varargs = any(p.kind == inspect.Parameter.VAR_POSITIONAL for p in sig.parameters.values())
        if has_varargs or len(params) >= 2:
            arity = 2
        elif len(params) == 1:
            arity = 1
        else:
            arity = 0
    except (ValueError, TypeError):
        arity = 2

    if arity == 2:
        res = cb(win, val)
    elif arity == 1:
        res = cb(win)
    else:
        res = cb()

    if inspect.isawaitable(res):
        try:
            loop = asyncio.get_running_loop()
        except RuntimeError:
            loop = None
        if loop and loop.is_running():
            return asyncio.ensure_future(res)
        return asyncio.run(res)
    return res


class SimpleControlRef:
    """Fluent builder and live runtime handle returned by every `win.add_*` control method."""

    def __init__(self, window: Any, spec: dict[str, Any]) -> None:
        self._window = window
        self.spec = spec

    @property
    def control_id(self) -> str:
        return str(self.spec.get("id", ""))

    def get_id(self) -> str:
        return self.control_id

    def __getattr__(self, name: str) -> Any:
        snake = camel_to_snake(name)
        if snake != name and hasattr(self, snake):
            return getattr(self, snake)
        raise AttributeError(f"{type(self).__name__!r} has no attribute {name!r}")

    def _sync_live(self, patch: dict[str, Any]) -> None:
        if getattr(self._window, "is_window_running", False):
            self._window._push_dom_update(self.control_id, patch)

    def id(self, new_id: str) -> SimpleControlRef:
        old_id = self.control_id
        clean_id = str(new_id)
        if old_id != clean_id:
            self._window._rename_control_id(old_id, clean_id, self.spec)
        return self

    def at(self, x: int | float, y: int | float) -> SimpleControlRef:
        self.spec["x"] = int(x)
        self.spec["y"] = int(y)
        self.spec["_absolute"] = True
        self._sync_live({"style": {"left": f"{int(x)}px", "top": f"{int(y)}px", "position": "absolute"}})
        return self

    pos = at

    def size(self, width: int | float, height: int | float) -> SimpleControlRef:
        self.spec["width"] = int(width)
        self.spec["height"] = int(height)
        self._sync_live({"style": {"width": f"{int(width)}px", "height": f"{int(height)}px"}})
        return self

    def width(self, w: int | float) -> SimpleControlRef:
        self.spec["width"] = int(w)
        self._sync_live({"style": {"width": f"{int(w)}px"}})
        return self

    def height(self, h: int | float) -> SimpleControlRef:
        self.spec["height"] = int(h)
        self._sync_live({"style": {"height": f"{int(h)}px"}})
        return self

    def expand_fill(self, expand: bool = True) -> SimpleControlRef:
        self.spec["expand_fill"] = bool(expand)
        self._sync_live({"style": {"flex": "1 1 auto" if expand else "", "width": "100%" if expand else ""}})
        return self

    def dock(self, side: str) -> SimpleControlRef:
        self.spec["dock"] = str(side)
        return self

    def bg(self, color: str) -> SimpleControlRef:
        self.spec["background_color"] = str(color)
        self._sync_live({"style": {"backgroundColor": str(color)}})
        return self

    background_color = bg

    def color(self, color: str) -> SimpleControlRef:
        self.spec["font_color"] = str(color)
        self._sync_live({"style": {"color": str(color)}})
        return self

    font_color = color

    def font(self, size: int | float, color: str | None = None, weight: str | int | None = None) -> SimpleControlRef:
        self.spec["font_size"] = int(size)
        style_patch: dict[str, Any] = {"fontSize": f"{int(size)}px"}
        if color is not None:
            self.spec["font_color"] = str(color)
            style_patch["color"] = str(color)
        if weight is not None:
            self.spec["font_weight"] = str(weight)
            style_patch["fontWeight"] = str(weight)
        self._sync_live({"style": style_patch})
        return self

    def font_size(self, size: int | float) -> SimpleControlRef:
        self.spec["font_size"] = int(size)
        self._sync_live({"style": {"fontSize": f"{int(size)}px"}})
        return self

    def bold(self, is_bold: bool = True) -> SimpleControlRef:
        self.spec["is_bold"] = bool(is_bold)
        self.spec["font_weight"] = "700" if is_bold else "400"
        self._sync_live({"style": {"fontWeight": self.spec["font_weight"]}})
        return self

    def italic(self, is_italic: bool = True) -> SimpleControlRef:
        self.spec["font_style"] = "italic" if is_italic else "normal"
        self._sync_live({"style": {"fontStyle": self.spec["font_style"]}})
        return self

    def align(self, alignment: str) -> SimpleControlRef:
        self.spec["text_align"] = str(alignment)
        self._sync_live({"style": {"textAlign": str(alignment)}})
        return self

    def opacity(self, percent: int | float) -> SimpleControlRef:
        val = float(percent)
        self.spec["opacity"] = val
        css_op = val / 100.0 if val > 1.0 else val
        self._sync_live({"style": {"opacity": str(css_op)}})
        return self

    def border(self, width: int = 1, color: str = "", style: str = "solid") -> SimpleControlRef:
        self.spec["border_width"] = width
        if color:
            self.spec["border_color"] = color
        self.spec["border_style"] = style
        self._sync_live({"style": {"borderWidth": f"{width}px", "borderColor": color, "borderStyle": style}})
        return self

    def radius(self, px: int) -> SimpleControlRef:
        self.spec["border_radius"] = int(px)
        self._sync_live({"style": {"borderRadius": f"{int(px)}px"}})
        return self

    border_radius = radius

    def cursor(self, name: str) -> SimpleControlRef:
        return self.style(cursor=str(name))

    def shadow(self, level: str = "medium") -> SimpleControlRef:
        self.spec["box_shadow"] = str(level)
        return self

    def style(self, **css_props: Any) -> SimpleControlRef:
        custom = self.spec.setdefault("custom_styles", {})
        custom.update(css_props)
        self._sync_live({"style": css_props})
        return self

    def tooltip(self, hint: str) -> SimpleControlRef:
        self.spec["tooltip"] = str(hint)
        self._sync_live({"tooltip": str(hint)})
        return self

    def placeholder(self, ph: str) -> SimpleControlRef:
        self.spec["placeholder"] = str(ph)
        self._sync_live({"placeholder": str(ph)})
        return self

    def enabled(self, flag: bool = True) -> SimpleControlRef:
        self.spec["enabled"] = bool(flag)
        self._sync_live({"disabled": not bool(flag)})
        return self

    def disabled(self, flag: bool = True) -> SimpleControlRef:
        return self.enabled(not bool(flag))

    def enable(self) -> SimpleControlRef:
        return self.enabled(True)

    def disable(self) -> SimpleControlRef:
        return self.enabled(False)

    set_enabled = enabled

    def is_enabled(self) -> bool:
        return bool(self.spec.get("enabled", True))

    def toggle_enabled(self) -> bool:
        nxt = not self.is_enabled()
        self.enabled(nxt)
        return nxt

    def visible(self, flag: bool = True) -> SimpleControlRef:
        self.spec["visible"] = bool(flag)
        self._sync_live({"hidden": not bool(flag)})
        return self

    def show(self) -> SimpleControlRef:
        return self.visible(True)

    def hide(self) -> SimpleControlRef:
        return self.visible(False)

    set_visible = visible

    def is_visible(self) -> bool:
        return bool(self.spec.get("visible", True))

    def toggle_visible(self) -> bool:
        nxt = not self.is_visible()
        self.visible(nxt)
        return nxt

    def read_only(self, flag: bool = True) -> SimpleControlRef:
        self.spec["read_only"] = bool(flag)
        self._sync_live({"readOnly": bool(flag)})
        return self

    def focus(self) -> SimpleControlRef:
        self._sync_live({"focus": True})
        return self

    def flash(self) -> SimpleControlRef:
        self._sync_live({"flash": True, "duration": 600})
        return self

    def highlight(self, duration_ms: int = 900) -> SimpleControlRef:
        self._sync_live({"flash": True, "duration": int(duration_ms)})
        return self

    def min(self, val: int | float) -> SimpleControlRef:
        self.spec["min_value"] = val
        return self

    def max(self, val: int | float) -> SimpleControlRef:
        self.spec["max_value"] = val
        return self

    def step(self, val: int | float) -> SimpleControlRef:
        self.spec["step"] = val
        return self

    def multi_select(self, enable: bool = True) -> SimpleControlRef:
        self.spec["multi_select"] = bool(enable)
        return self

    def checkbox_selection(self, enable: bool = True) -> SimpleControlRef:
        self.spec["checkbox_selection"] = bool(enable)
        return self

    def closable(self, enable: bool = True) -> SimpleControlRef:
        self.spec["closable"] = bool(enable)
        return self

    def sortable(self, enable: bool = True) -> SimpleControlRef:
        self.spec["sortable"] = bool(enable)
        return self

    def resizable(self, enable: bool = True) -> SimpleControlRef:
        self.spec["resizable"] = bool(enable)
        return self

    def options(self, items: list[Any]) -> SimpleControlRef:
        opts = list(items)
        self.spec["options"] = opts
        self.spec["items"] = opts
        self._sync_live({"options": opts})
        return self

    set_options = options

    def value(self, val: Any = _CAMEL_RE_1) -> Any:
        if val is _CAMEL_RE_1:
            return self.get_value()
        return self.set_value(val)

    def get_value(self) -> Any:
        return self._window.get_value(self.control_id)

    def set_value(self, val: Any) -> SimpleControlRef:
        self._window.set_value(self.control_id, val)
        return self

    def text(self, txt: Any = _CAMEL_RE_1) -> Any:
        if txt is _CAMEL_RE_1:
            return self.get_text()
        return self.set_text(str(txt))

    def get_text(self) -> str:
        return self._window.get_text(self.control_id)

    def set_text(self, txt: str) -> SimpleControlRef:
        self._window.set_text(self.control_id, txt)
        return self

    def append_text(self, text: str) -> SimpleControlRef:
        cur = self._window.get_text(self.control_id)
        self._window.set_text(self.control_id, f"{cur}{text}")
        return self

    def append_line(self, line: str) -> SimpleControlRef:
        cur = self._window.get_text(self.control_id)
        sep = "\n" if cur and not cur.endswith("\n") else ""
        self._window.set_text(self.control_id, f"{cur}{sep}{line}")
        return self

    def increment(self, delta: int | float = 1) -> int | float:
        return self._window.increment(self.control_id, delta)

    def toggle_checked(self) -> bool:
        return self._window.toggle_checked(self.control_id)

    def set_checked(self, flag: bool = True) -> SimpleControlRef:
        self._window.set_bool(self.control_id, bool(flag))
        return self

    def is_checked(self) -> bool:
        return bool(self._window.get_bool(self.control_id))

    def checked(self, flag: Any = _CAMEL_RE_1) -> Any:
        if flag is _CAMEL_RE_1:
            return self.is_checked()
        return self.set_checked(bool(flag))

    def set_html(self, html_str: str) -> SimpleControlRef:
        self._window.set_html(self.control_id, html_str)
        return self

    def html(self, html_str: Any = _CAMEL_RE_1) -> Any:
        if html_str is _CAMEL_RE_1:
            return str(self.spec.get("text", ""))
        return self.set_html(str(html_str))

    def clear(self) -> SimpleControlRef:
        ctype = str(self.spec.get("control_type") or "").lower()
        if ctype == "listbox":
            self._window.clear_list_items(self.control_id)
        elif ctype in ("table", "grid_table", "spreadsheet_grid"):
            self._window.set_table_rows(self.control_id, [])
        else:
            self._window.set_text(self.control_id, "")
        return self

    def filter_table(
        self,
        query_or_table_id: str,
        source_rows: Any = None,
        options_or_cb: Any = None,
    ) -> SimpleControlRef:
        if source_rows is not None:
            self._window.bind_table_filter(self.control_id, query_or_table_id, source_rows, options_or_cb)
            return self
        q = str(query_or_table_id or "").strip().lower()
        all_rows = self.spec.setdefault("_all_rows", list(self.spec.get("rows") or []))
        if not q:
            filtered = list(all_rows)
        else:
            filtered = [r for r in all_rows if any(q in str(cell).lower() for cell in (r or []))]
        self._window.set_table_rows(self.control_id, filtered)
        return self

    def get_selected_items(self) -> list[str]:
        val = self._window.get_value(self.control_id)
        if isinstance(val, list):
            return [str(x) for x in val]
        return [str(val)] if val not in (None, "") else []

    def get_selected_rows(self) -> list[Any]:
        return self._window.get_selected_rows(self.control_id)

    def open_modal(self) -> SimpleControlRef:
        self._sync_live({"openModal": True})
        return self

    def close_modal(self) -> SimpleControlRef:
        self._sync_live({"closeModal": True})
        return self

    def expand_all(self) -> SimpleControlRef:
        self._sync_live({"expandAll": True})
        return self

    def collapse_all(self) -> SimpleControlRef:
        self._sync_live({"collapseAll": True})
        return self

    def context_menu(self, items: list[str] | str, on_select: Callable[..., Any] | None = None) -> SimpleControlRef:
        menu_items = [x.strip() for x in items.split("|")] if isinstance(items, str) else list(items)
        self.spec["context_menu_items"] = menu_items
        self.spec["has_context_menu"] = True
        if on_select is not None:
            self._window.on_right_click(self.control_id, on_select)
        return self

    def bind_state(self, state_key: str) -> SimpleControlRef:
        self._window.bind_state(self.control_id, state_key)
        return self

    def on_click(self, handler: Callable[..., Any]) -> SimpleControlRef:
        self._window.on_click(self.control_id, handler)
        return self

    def on_double_click(self, handler: Callable[..., Any]) -> SimpleControlRef:
        self._window.on_double_click(self.control_id, handler)
        return self

    on_dbl_click = on_double_click

    def on_right_click(self, handler: Callable[..., Any]) -> SimpleControlRef:
        self._window.on_right_click(self.control_id, handler)
        return self

    def on_change(self, handler: Callable[..., Any]) -> SimpleControlRef:
        self._window.on_change(self.control_id, handler)
        return self

    def on_enter(self, handler: Callable[..., Any]) -> SimpleControlRef:
        self._window.on_enter(self.control_id, handler)
        return self

    def on_hover(self, handler: Callable[..., Any]) -> SimpleControlRef:
        self._window.on_hover(self.control_id, handler)
        return self

    def on_hover_exit(self, handler: Callable[..., Any]) -> SimpleControlRef:
        self._window.on_hover_exit(self.control_id, handler)
        return self

    def on_toggle(self, handler: Callable[..., Any]) -> SimpleControlRef:
        self._window.on_change(self.control_id, handler)
        return self

    def on_selection_change(self, handler: Callable[..., Any]) -> SimpleControlRef:
        self._window.on_selection_change(self.control_id, handler)
        return self

    def on_command(self, handler: Callable[..., Any]) -> SimpleControlRef:
        self._window.on_click(self.control_id, handler)
        return self

    def on_tab_close(self, handler: Callable[..., Any]) -> SimpleControlRef:
        self._window._register_event(self.control_id, "ontabclose", handler)
        return self

    def on_card_move(self, handler: Callable[..., Any]) -> SimpleControlRef:
        self._window._register_event(self.control_id, "oncardmove", handler)
        return self

    def on_sort(self, handler: Callable[..., Any]) -> SimpleControlRef:
        self._window._register_event(self.control_id, "onsort", handler)
        return self

    def on_resize(self, handler: Callable[..., Any]) -> SimpleControlRef:
        self._window._register_event(self.control_id, "onresize", handler)
        return self

    on_dblclick = on_double_click
    bind_click = on_click
    bind_change = on_change
    bind_enter = on_enter
    bind_dbl_click = on_double_click
    bind_double_click = on_double_click
    bind_value = bind_state
    bind_control = bind_state

    def on(self, event: str, handler: Callable[..., Any]) -> SimpleControlRef:
        ev = camel_to_snake(str(event or "click"))
        if ev.startswith("on_"):
            ev = ev[3:]
        mapping = {
            "click": self.on_click,
            "dblclick": self.on_double_click,
            "dbl_click": self.on_double_click,
            "double_click": self.on_double_click,
            "rightclick": self.on_right_click,
            "right_click": self.on_right_click,
            "change": self.on_change,
            "enter": self.on_enter,
            "hover": self.on_hover,
            "hover_exit": self.on_hover_exit,
            "toggle": self.on_toggle,
            "selection_change": self.on_selection_change,
            "command": self.on_command,
            "tab_close": self.on_tab_close,
            "card_move": self.on_card_move,
            "sort": self.on_sort,
            "resize": self.on_resize,
        }
        fn = mapping.get(ev)
        if fn is not None:
            return fn(handler)
        self._window._register_event(self.control_id, f"on{ev.replace('_', '')}", handler)
        return self

    def hover(
        self,
        on_enter: Callable[..., Any],
        on_exit: Callable[..., Any] | None = None,
    ) -> SimpleControlRef:
        self.on_hover(on_enter)
        if on_exit is not None:
            self.on_hover_exit(on_exit)
        return self

    def bind_detail(
        self,
        column_to_control_map: dict[Any, str] | list[str | None],
        on_row_select: Callable[..., Any] | None = None,
    ) -> SimpleControlRef:
        self._window.bind_master_detail(self.control_id, column_to_control_map, on_row_select)
        return self

    def bind_views(
        self,
        view_groups_map: dict[Any, list[str]],
        on_tab_change: Callable[..., Any] | None = None,
    ) -> SimpleControlRef:
        self._window.bind_tab_views(self.control_id, view_groups_map, on_tab_change)
        return self

    def trigger_click(self, val: Any = None) -> Any:
        return self._window.trigger_click(self.control_id, val)

    def trigger_change(self, val: Any = None) -> Any:
        return self._window.trigger_change(self.control_id, val)

    def trigger_enter(self, val: Any = None) -> Any:
        return self._window.trigger_enter(self.control_id, val)
