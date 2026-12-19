"""Core `SimpleWindow` engine: layouts, 90+ controls, reactive state, persistence, pywebview & browser runtime."""

from __future__ import annotations

import inspect
import json
import re
import threading
import time
import uuid
from contextlib import contextmanager
from pathlib import Path
from typing import Any, Callable, Iterator

from .controls import SimpleControlRef, camel_to_snake, invoke_callback
from .dialogs import DialogResult, SimpleDialogs
from .dx_helpers import (
    UndoRedoController,
    add_health_pill,
    add_shortcut_help_modal,
    build_auto_form,
    enable_undo_redo,
    encode_qr_svg,
)
from .host import BrowserHostServer, HostedSession
from .parity import _SimpleWindowParityMixin
from .renderer import generate_window_html
from .system import (
    copy_to_clipboard,
    get_app_state_dir,
    load_state_from_file,
    open_url,
    save_state_to_file,
)
from .themes import (
    DEFAULT_FAVORITE_SIMPLEGUI_THEMES,
    SIMPLEGUI_THEMES,
    auto_short_theme_name,
    get_saved_theme,
    get_theme,
    get_theme_keys,
    save_theme,
)

_NON_PERSISTED_PREFIXES = ("btn_", "lbl_", "hdg_", "div_", "sep_")
_SENSITIVE_HINTS = ("password", "passwd", "secret", "token", "api_key", "apikey", "pin")
_LOG_HINTS = ("output", "stdout", "stderr", "console", "log", "terminal")


def should_persist_control(spec: dict[str, Any]) -> bool:
    """Filter sensitive passwords, log/console outputs, and stateless labels/buttons from auto-persistence."""
    if not isinstance(spec, dict):
        return False
    if spec.get("persist") is False:
        return False
    if spec.get("persist") is True:
        return True
    cid = str(spec.get("id", "")).lower()
    ctype = str(spec.get("control_type") or spec.get("type") or "").lower()
    if ctype in (
        "label",
        "heading",
        "subheading",
        "caption",
        "section_header",
        "button",
        "help_button",
        "split_button",
        "badge_button",
        "image_button",
        "loading_button",
        "copy_button",
        "divider",
        "separator",
        "vertical_spacer",
        "horizontal_spacer",
        "password_input",
        "password",
        "form_password",
        "console",
        "terminal_view",
        "log_viewer",
        "status_bar",
        "menu_bar",
        "toolbar",
        "progress_bar",
        "circular_progress",
        "donut_chart",
        "gauge",
        "chart",
        "multi_series_chart",
        "sparkline",
        "activity_feed",
        "table",
        "grid_table",
    ):
        return False
    if cid.startswith(_NON_PERSISTED_PREFIXES):
        return False
    if any(h in cid for h in _SENSITIVE_HINTS):
        return False
    if any(h in cid for h in _LOG_HINTS):
        return False
    return True


class _PyWebviewApi:
    """Single fixed-signature bridge exposed to pywebview's window.pywebview.api."""

    def __init__(self, window: SimpleWindow) -> None:
        self._window = window

    def invoke(self, method: str, args_json: str = "[]") -> Any:
        try:
            args = json.loads(args_json) if args_json else []
        except Exception:
            args = []
        if not isinstance(args, list):
            args = [args]
        return self._window._dispatch_ipc(method, args)


class SimpleWindow(_SimpleWindowParityMixin):
    """Fluent, cross-platform desktop RAD GUI window powered by pywebview and modern web UI."""

    def __init__(
        self,
        title: str = "SimpleGUI Application",
        width: int = 860,
        height: int = 620,
        options: dict[str, Any] | None = None,
        **kwargs: Any,
    ) -> None:
        opts = {**(options or {}), **kwargs}
        self.title: str = str(opts.get("title", title))
        self.width: int = int(opts.get("width", width))
        self.height: int = int(opts.get("height", height))
        chosen_theme = opts.get("theme") or get_saved_theme("apple_dark")
        self.theme: str = get_theme(chosen_theme)["key"]
        self.background_color: str | None = opts.get("background_color")
        self.font_color: str | None = opts.get("font_color")
        self.padding: int = int(opts.get("padding", 18))
        self.spacing: int = int(opts.get("spacing", 12))
        self.always_on_top: bool = bool(opts.get("always_on_top", opts.get("alwaysOnTop", False)))
        self.fullscreen: bool = bool(opts.get("fullscreen", False))
        self.responsive: bool = bool(opts.get("responsive", True))
        self.effects: str = str(opts.get("effects", "full"))
        self.auto_save_state: bool = bool(
            opts.get(
                "auto_save_state",
                opts.get("autoSaveState", opts.get("auto_save", opts.get("autoSave", True))),
            )
        )
        self._app_id: str = str(opts.get("app_id") or opts.get("appId") or "")
        self.debug: bool = bool(opts.get("debug", False))

        self.controls: list[dict[str, Any]] = []
        self.non_visual_controls: list[dict[str, Any]] = []
        self._control_index: dict[str, dict[str, Any]] = {}
        self._id_counter = 0

        self.form_values_store: dict[str, Any] = {}
        self.state_store: dict[str, Any] = {}
        self._state_listeners: dict[str, list[Callable[..., Any]]] = {}
        self._state_bindings: dict[str, str] = {}
        self._control_to_state: dict[str, str] = {}
        self._event_handlers: dict[str, Callable[..., Any]] = {}
        self._global_context_menu_items: list[str] = []
        self._global_context_menu_cb: Callable[..., Any] | None = None
        self.custom_scripts: list[str] = []

        self._container_stack: list[dict[str, Any]] = []
        self._root_sections: list[dict[str, Any]] = []

        self.dialogs = SimpleDialogs(self)
        self.is_window_running: bool = False
        self._webview_window: Any = None
        self._bridge = _PyWebviewApi(self)
        self._hosted_session: HostedSession | None = None
        self._is_hosted: bool = False
        self._ui_thread_id: int | None = None
        self._timers: dict[str, threading.Event] = {}
        self._undo_controller: UndoRedoController | None = None
        self._lifecycle_handlers: dict[str, list[Callable[..., Any]]] = {}
        self._state_lock = threading.RLock()
        self._close_lock = threading.Lock()
        self._closed_once = False

    def __getattr__(self, name: str) -> Any:
        snake = camel_to_snake(name)
        if snake != name and hasattr(self, snake):
            return getattr(self, snake)
        raise AttributeError(f"{type(self).__name__!r} has no attribute {name!r}")

    # ------------------------------------------------------------------
    # App ID, Theme, Window State
    # ------------------------------------------------------------------
    def get_app_id(self) -> str:
        if self._app_id:
            return self._app_id
        slug = re.sub(r"[^a-zA-Z0-9]+", "_", self.title.lower()).strip("_")
        return slug or "simplegui_app"

    def set_app_id(self, app_id: str) -> SimpleWindow:
        self._app_id = str(app_id)
        return self

    def get_title(self) -> str:
        return self.title

    def set_title(self, title: str) -> SimpleWindow:
        self.title = str(title)
        if self._webview_window is not None:
            try:
                self._webview_window.set_title(self.title)
            except Exception:
                pass
        if self.is_window_running:
            self.eval_js(f"document.title = {json.dumps(self.title)};")
        return self

    def set_theme(self, theme_key: str, persist: bool = True) -> SimpleWindow:
        theme = get_theme(theme_key)
        self.theme = theme["key"]
        if persist:
            try:
                save_theme(self.theme)
            except OSError:
                pass
        if self.is_window_running:
            self.eval_js(f"window.SimpleGUI && window.SimpleGUI.applyTheme({json.dumps(theme)});")
        return self

    def restore_saved_theme(self) -> SimpleWindow:
        return self.set_theme(get_saved_theme("apple_dark"), persist=False)

    def cycle_theme(self, direction: int = 1) -> str:
        keys = get_theme_keys()
        if not keys:
            return self.theme
        idx = keys.index(self.theme) if self.theme in keys else 0
        nxt = keys[(idx + (1 if direction >= 0 else -1)) % len(keys)]
        self.set_theme(nxt, persist=True)
        return nxt

    def set_effects(self, mode: str) -> SimpleWindow:
        self.effects = str(mode)
        return self

    def set_always_on_top(self, flag: bool = True) -> SimpleWindow:
        self.always_on_top = bool(flag)
        if self._webview_window is not None:
            try:
                self._webview_window.on_top = self.always_on_top
            except Exception:
                pass
        return self

    def toggle_fullscreen(self) -> SimpleWindow:
        self.fullscreen = not self.fullscreen
        if self._webview_window is not None:
            try:
                self._webview_window.toggle_fullscreen()
            except Exception:
                pass
        return self

    def minimize(self) -> SimpleWindow:
        if self._webview_window is not None:
            try:
                self._webview_window.minimize()
            except Exception:
                pass
        return self

    def set_size(self, width: int, height: int) -> SimpleWindow:
        self.width = int(width)
        self.height = int(height)
        if self._webview_window is not None:
            try:
                self._webview_window.resize(self.width, self.height)
            except Exception:
                pass
        return self

    resize = set_size

    def set_control_width(self, width: int, control_id: str) -> SimpleWindow:
        spec = self.find_control(control_id)
        if spec:
            spec["width"] = int(width)
            self._push_dom_update(control_id, {"style": {"width": f"{int(width)}px"}})
        return self

    def set_control_height(self, height: int, control_id: str) -> SimpleWindow:
        spec = self.find_control(control_id)
        if spec:
            spec["height"] = int(height)
            self._push_dom_update(control_id, {"style": {"height": f"{int(height)}px"}})
        return self

    def is_running(self) -> bool:
        return self.is_window_running

    def add_script(self, script: str) -> SimpleWindow:
        self.custom_scripts.append(str(script))
        if self.is_window_running:
            self.eval_js(str(script))
        return self

    # ------------------------------------------------------------------
    # Layout Container Builders + Context Managers
    # ------------------------------------------------------------------
    def _next_id(self, prefix: str) -> str:
        self._id_counter += 1
        return f"{prefix}_{self._id_counter}"

    def _current_container(self) -> dict[str, Any] | None:
        return self._container_stack[-1] if self._container_stack else None

    def _append_section(self, section: dict[str, Any]) -> None:
        cur = self._current_container()
        if cur is None:
            self._root_sections.append(section)
            return
        if cur["type"] == "tab_panel":
            cur["sections"].append(section)
        elif cur["type"] in ("card", "grid"):
            cur["children"].append({"kind": "section", "section": section})

    def begin_row(self) -> SimpleWindow:
        row = {"type": "row", "id": self._next_id("row"), "controls": []}
        self._container_stack.append(row)
        return self

    def end_row(self) -> SimpleWindow:
        if self._container_stack and self._container_stack[-1]["type"] == "row":
            row = self._container_stack.pop()
            cur = self._current_container()
            if cur and cur["type"] in ("card", "grid"):
                cur["children"].append({"kind": "row", "controls": row["controls"]})
            elif cur and cur["type"] == "tab_panel":
                cur["sections"].append(row)
            else:
                self._root_sections.append(row)
        return self

    @contextmanager
    def row(self) -> Iterator[SimpleWindow]:
        self.begin_row()
        try:
            yield self
        finally:
            self.end_row()

    def begin_card(self, title: str = "", subtitle: str = "") -> SimpleWindow:
        card = {
            "type": "card",
            "id": self._next_id("card"),
            "title": str(title),
            "subtitle": str(subtitle),
            "children": [],
        }
        self._container_stack.append(card)
        return self

    def end_card(self) -> SimpleWindow:
        if self._container_stack and self._container_stack[-1]["type"] == "card":
            card = self._container_stack.pop()
            self._append_section(card)
        return self

    @contextmanager
    def card(self, title: str = "", subtitle: str = "") -> Iterator[SimpleWindow]:
        self.begin_card(title, subtitle)
        try:
            yield self
        finally:
            self.end_card()

    def begin_grid(self, cols: int = 2, gap: int = 16) -> SimpleWindow:
        grid = {
            "type": "grid",
            "id": self._next_id("grid"),
            "cols": int(cols),
            "gap": int(gap),
            "children": [],
        }
        self._container_stack.append(grid)
        return self

    def end_grid(self) -> SimpleWindow:
        if self._container_stack and self._container_stack[-1]["type"] == "grid":
            grid = self._container_stack.pop()
            self._append_section(grid)
        return self

    @contextmanager
    def grid(self, cols: int = 2, gap: int = 16) -> Iterator[SimpleWindow]:
        self.begin_grid(cols, gap)
        try:
            yield self
        finally:
            self.end_grid()

    def begin_tabs(self, selected_index: int = 0) -> SimpleWindow:
        tabs = {
            "type": "tabs",
            "id": self._next_id("tabs"),
            "selected_index": int(selected_index),
            "tabs": [],
        }
        self._container_stack.append(tabs)
        return self

    def begin_tab(self, title: str) -> SimpleWindow:
        panel = {"type": "tab_panel", "title": str(title), "sections": []}
        self._container_stack.append(panel)
        return self

    def end_tab(self) -> SimpleWindow:
        if self._container_stack and self._container_stack[-1]["type"] == "tab_panel":
            panel = self._container_stack.pop()
            cur = self._current_container()
            if cur and cur["type"] == "tabs":
                cur["tabs"].append(panel)
        return self

    def end_tabs(self) -> SimpleWindow:
        if self._container_stack and self._container_stack[-1]["type"] == "tabs":
            tabs = self._container_stack.pop()
            self._append_section(tabs)
        return self

    @contextmanager
    def tabs(self, selected_index: int = 0) -> Iterator[SimpleWindow]:
        self.begin_tabs(selected_index)
        try:
            yield self
        finally:
            self.end_tabs()

    @contextmanager
    def tab(self, title: str) -> Iterator[SimpleWindow]:
        self.begin_tab(title)
        try:
            yield self
        finally:
            self.end_tab()

    def _build_render_sections(self, exclude_ids: set[str] | None = None) -> list[dict[str, Any]]:
        excluded = exclude_ids or set()

        def _filter_sec(sec: dict[str, Any]) -> dict[str, Any] | None:
            st = sec.get("type")
            if st == "standalone":
                return None if sec.get("id") in excluded else sec
            if st == "row":
                ctrls = [cid for cid in sec.get("controls", []) if cid not in excluded]
                return {**sec, "controls": ctrls} if ctrls else None
            if st in ("card", "grid"):
                new_children = []
                for ch in sec.get("children", []):
                    if ch["kind"] == "row":
                        ctrls = [cid for cid in ch["controls"] if cid not in excluded]
                        if ctrls:
                            new_children.append({"kind": "row", "controls": ctrls})
                    elif ch["kind"] == "control":
                        if ch["id"] not in excluded:
                            new_children.append(ch)
                    elif ch["kind"] == "section":
                        sub = _filter_sec(ch["section"])
                        if sub:
                            new_children.append({"kind": "section", "section": sub})
                return {**sec, "children": new_children}
            if st == "tabs":
                new_tabs = []
                for t in sec.get("tabs", []):
                    secs = [s for s in (_filter_sec(x) for x in t.get("sections", [])) if s is not None]
                    new_tabs.append({**t, "sections": secs})
                return {**sec, "tabs": new_tabs}
            return sec

        out: list[dict[str, Any]] = []
        for s in self._root_sections:
            fs = _filter_sec(s)
            if fs is not None:
                out.append(fs)
        return out

    # ------------------------------------------------------------------
    # Control Registration & Inspection
    # ------------------------------------------------------------------
    def _register_control(self, spec: dict[str, Any], non_visual: bool = False) -> SimpleControlRef:
        cid = str(spec.get("id") or self._next_id(spec.get("control_type", "ctrl")))
        spec["id"] = cid
        if non_visual:
            self.non_visual_controls.append(spec)
        else:
            self.controls.append(spec)
            cur = self._current_container()
            if cur is None:
                self._root_sections.append({"type": "standalone", "id": cid})
            elif cur["type"] == "row":
                cur["controls"].append(cid)
            elif cur["type"] in ("card", "grid"):
                cur["children"].append({"kind": "control", "id": cid})
            elif cur["type"] == "tab_panel":
                cur["sections"].append({"type": "standalone", "id": cid})
        self._control_index[cid] = spec
        if "value" in spec and spec["value"] is not None:
            self.form_values_store.setdefault(cid, spec["value"])
        elif "checked" in spec:
            self.form_values_store.setdefault(cid, bool(spec["checked"]))
        ref = SimpleControlRef(self, spec)
        for key, binder in (
            ("on_click", ref.on_click),
            ("onClick", ref.on_click),
            ("on_change", ref.on_change),
            ("onChange", ref.on_change),
            ("on_enter", ref.on_enter),
            ("onEnter", ref.on_enter),
        ):
            cb = spec.get(key)
            if callable(cb):
                spec.pop(key, None)
                binder(cb)
        return ref

    def _rename_control_id(self, old_id: str, new_id: str, spec: dict[str, Any]) -> None:
        if old_id in self._control_index:
            self._control_index.pop(old_id, None)
        spec["id"] = new_id
        self._control_index[new_id] = spec
        if old_id in self.form_values_store:
            self.form_values_store[new_id] = self.form_values_store.pop(old_id)

        # Rename references inside sections
        def _rename_in_sections(secs: list[dict[str, Any]]) -> None:
            for s in secs:
                st = s.get("type")
                if st == "standalone" and s.get("id") == old_id:
                    s["id"] = new_id
                elif st == "row":
                    s["controls"] = [new_id if x == old_id else x for x in s.get("controls", [])]
                elif st in ("card", "grid"):
                    for ch in s.get("children", []):
                        if ch["kind"] == "control" and ch["id"] == old_id:
                            ch["id"] = new_id
                        elif ch["kind"] == "row":
                            ch["controls"] = [new_id if x == old_id else x for x in ch["controls"]]
                        elif ch["kind"] == "section":
                            _rename_in_sections([ch["section"]])
                elif st == "tabs":
                    for t in s.get("tabs", []):
                        _rename_in_sections(t.get("sections", []))

        _rename_in_sections(self._root_sections)
        for c in self._container_stack:
            if c["type"] == "row":
                c["controls"] = [new_id if x == old_id else x for x in c["controls"]]
            elif c["type"] in ("card", "grid"):
                for ch in c["children"]:
                    if ch["kind"] == "control" and ch["id"] == old_id:
                        ch["id"] = new_id
                    elif ch["kind"] == "row":
                        ch["controls"] = [new_id if x == old_id else x for x in ch["controls"]]
            elif c["type"] == "tab_panel":
                _rename_in_sections(c.get("sections", []))

        # Move all registered event handlers & state bindings
        prefix = f"{old_id}:"
        for k in list(self._event_handlers.keys()):
            if k.startswith(prefix):
                evt = k[len(prefix):]
                self._event_handlers[f"{new_id}:{evt}"] = self._event_handlers.pop(k)
        if old_id in self._control_to_state:
            sk = self._control_to_state.pop(old_id)
            self._control_to_state[new_id] = sk
            bound = self._state_bindings.get(sk)
            if isinstance(bound, list):
                self._state_bindings[sk] = [new_id if x == old_id else x for x in bound]
            elif bound == old_id:
                self._state_bindings[sk] = new_id

    def find_control(self, control_id: str) -> dict[str, Any] | None:
        if not control_id:
            return None
        if control_id in self._control_index:
            return self._control_index[control_id]
        for c in self.controls + self.non_visual_controls:
            if c.get("id") == control_id:
                self._control_index[control_id] = c
                return c
        return None

    def has_control(self, control_id: str) -> bool:
        return self.find_control(control_id) is not None

    def get_control(self, control_id: str) -> SimpleControlRef | None:
        spec = self.find_control(control_id)
        return SimpleControlRef(self, spec) if spec else None

    def get_controls(self) -> list[dict[str, Any]]:
        return list(self.controls)

    def list_controls(self) -> list[str]:
        return [str(c.get("id", "")) for c in self.controls + self.non_visual_controls]

    def get_form_spec(self) -> dict[str, Any]:
        t = get_theme(self.theme)
        return {
            "title": self.title,
            "width": self.width,
            "height": self.height,
            "theme": self.theme,
            "background_color": self.background_color or t.get("background_color"),
            "font_color": self.font_color or t.get("font_color"),
            "accent_color": t.get("accent_color"),
            "card_background": t.get("card_background"),
            "card_border": t.get("card_border"),
            "padding": self.padding,
            "spacing": self.spacing,
            "controls": list(self.controls),
            "non_visual_controls": list(self.non_visual_controls),
        }

    # ------------------------------------------------------------------
    # Standard, Compound, Dashboard & Parity Controls
    # ------------------------------------------------------------------
    def _merge_opts(self, base: dict[str, Any], opts: dict[str, Any] | None, kwargs: dict[str, Any]) -> dict[str, Any]:
        merged = {**base, **(opts or {}), **kwargs}
        return merged

    def add_label(self, text_or_id: str, text_arg: str | None = None, opts: dict[str, Any] | None = None, **kwargs: Any) -> SimpleControlRef:
        if text_arg is not None and not isinstance(text_arg, dict):
            spec = self._merge_opts({"control_type": "label", "id": text_or_id, "text": text_arg}, opts, kwargs)
        else:
            spec = self._merge_opts({"control_type": "label", "text": text_or_id}, opts, kwargs)
        return self._register_control(spec)

    def add_heading(self, title: str, subtitle: str = "", opts: dict[str, Any] | None = None, **kwargs: Any) -> SimpleControlRef:
        return self._register_control(self._merge_opts({"control_type": "heading", "text": title, "subtitle": subtitle}, opts, kwargs))

    def add_subheading(self, title: str, opts: dict[str, Any] | None = None, **kwargs: Any) -> SimpleControlRef:
        return self._register_control(self._merge_opts({"control_type": "subheading", "text": title}, opts, kwargs))

    def add_caption(self, text: str, opts: dict[str, Any] | None = None, **kwargs: Any) -> SimpleControlRef:
        return self._register_control(self._merge_opts({"control_type": "caption", "text": text}, opts, kwargs))

    def add_section_header(self, title: str, subtitle: str = "", opts: dict[str, Any] | None = None, **kwargs: Any) -> SimpleControlRef:
        return self._register_control(self._merge_opts({"control_type": "section_header", "text": title, "subtitle": subtitle}, opts, kwargs))

    def add_divider(self, opts: dict[str, Any] | None = None, **kwargs: Any) -> SimpleControlRef:
        return self._register_control(self._merge_opts({"control_type": "divider"}, opts, kwargs))

    add_separator = add_divider

    def add_vertical_spacer(self, height: int = 12) -> SimpleControlRef:
        return self._register_control({"control_type": "vertical_spacer", "height": int(height)})

    def add_horizontal_spacer(self, width: int = 12) -> SimpleControlRef:
        return self._register_control({"control_type": "horizontal_spacer", "width": int(width)})

    def add_button(
        self,
        text_or_id: str,
        text_or_cb: str | Callable[..., Any] | None = None,
        on_click: Callable[..., Any] | None = None,
        opts: dict[str, Any] | None = None,
        **kwargs: Any,
    ) -> SimpleControlRef:
        cid: str | None = None
        caption = text_or_id
        cb = on_click
        if isinstance(text_or_cb, str):
            cid = text_or_id
            caption = text_or_cb
        elif callable(text_or_cb):
            cb = text_or_cb
        spec = self._merge_opts({"control_type": "button", "text": caption}, opts, kwargs)
        if cid:
            spec["id"] = cid
        ref = self._register_control(spec)
        if cb is not None:
            self.on_click(ref.control_id, cb)
        return ref

    def add_loading_button(self, text: str, on_click: Callable[..., Any] | None = None, opts: dict[str, Any] | None = None, **kwargs: Any) -> SimpleControlRef:
        ref = self._register_control(self._merge_opts({"control_type": "loading_button", "text": text, "loading": False}, opts, kwargs))
        if on_click:
            self.on_click(ref.control_id, on_click)
        return ref

    def add_copy_button(self, text: str, copy_text: str | None = None, opts: dict[str, Any] | None = None, **kwargs: Any) -> SimpleControlRef:
        return self._register_control(self._merge_opts({"control_type": "copy_button", "text": text, "copy_text": copy_text or text}, opts, kwargs))

    def add_help_button(self, tooltip_text: str = "Help", on_click: Callable[..., Any] | None = None, opts: dict[str, Any] | None = None, **kwargs: Any) -> SimpleControlRef:
        ref = self._register_control(self._merge_opts({"control_type": "help_button", "tooltip": tooltip_text}, opts, kwargs))
        if on_click:
            self.on_click(ref.control_id, on_click)
        return ref

    def add_badge_button(self, caption: str, badge_count: int = 0, on_click: Callable[..., Any] | None = None, opts: dict[str, Any] | None = None, **kwargs: Any) -> SimpleControlRef:
        ref = self._register_control(self._merge_opts({"control_type": "badge_button", "text": caption, "badge_count": badge_count}, opts, kwargs))
        if on_click:
            self.on_click(ref.control_id, on_click)
        return ref

    def add_split_button(self, caption: str, menu_items: list[str] | None = None, on_click: Callable[..., Any] | None = None, opts: dict[str, Any] | None = None, **kwargs: Any) -> SimpleControlRef:
        ref = self._register_control(self._merge_opts({"control_type": "split_button", "text": caption, "items": menu_items or []}, opts, kwargs))
        if on_click:
            self.on_click(ref.control_id, on_click)
        return ref

    def add_image_button(self, src: str, caption: str = "", on_click: Callable[..., Any] | None = None, opts: dict[str, Any] | None = None, **kwargs: Any) -> SimpleControlRef:
        ref = self._register_control(self._merge_opts({"control_type": "image_button", "src": src, "caption": caption}, opts, kwargs))
        if on_click:
            self.on_click(ref.control_id, on_click)
        return ref

    def add_button_group(self, buttons: list[Any], on_click: Callable[..., Any] | None = None, opts: dict[str, Any] | None = None, **kwargs: Any) -> SimpleControlRef:
        ref = self._register_control(self._merge_opts({"control_type": "button_group", "items": buttons}, opts, kwargs))
        if on_click:
            self.on_click(ref.control_id, on_click)
        return ref

    def add_quick_action_bar(self, actions: list[Any], on_select: Callable[..., Any] | None = None, opts: dict[str, Any] | None = None, **kwargs: Any) -> SimpleControlRef:
        ref = self._register_control(self._merge_opts({"control_type": "quick_action_bar", "items": actions}, opts, kwargs))
        if on_select:
            self.on_click(ref.control_id, on_select)
        return ref

    def add_floating_toolbar(self, tools: list[Any], on_select: Callable[..., Any] | None = None, opts: dict[str, Any] | None = None, **kwargs: Any) -> SimpleControlRef:
        ref = self._register_control(self._merge_opts({"control_type": "floating_toolbar", "items": tools}, opts, kwargs))
        if on_select:
            self.on_click(ref.control_id, on_select)
        return ref

    def add_text_input(self, placeholder: str = "", initial_val: str = "", opts: dict[str, Any] | None = None, **kwargs: Any) -> SimpleControlRef:
        return self._register_control(self._merge_opts({"control_type": "text_input", "placeholder": placeholder, "value": initial_val}, opts, kwargs))

    def add_input(self, control_id: str, initial_val: str = "", placeholder: str = "", opts: dict[str, Any] | None = None, **kwargs: Any) -> SimpleControlRef:
        return self._register_control(self._merge_opts({"control_type": "text_input", "id": control_id, "value": initial_val, "placeholder": placeholder}, opts, kwargs))

    def add_password_input(self, placeholder: str = "••••••••", opts: dict[str, Any] | None = None, **kwargs: Any) -> SimpleControlRef:
        return self._register_control(self._merge_opts({"control_type": "password_input", "placeholder": placeholder, "value": ""}, opts, kwargs))

    def add_password(self, id_or_placeholder: str = "", placeholder: str = "••••••••", initial_val: str = "", opts: dict[str, Any] | None = None, **kwargs: Any) -> SimpleControlRef:
        if placeholder != "••••••••" or initial_val:
            spec = self._merge_opts({"control_type": "password_input", "id": id_or_placeholder, "placeholder": placeholder, "value": initial_val}, opts, kwargs)
        else:
            spec = self._merge_opts({"control_type": "password_input", "placeholder": id_or_placeholder or placeholder, "value": ""}, opts, kwargs)
        return self._register_control(spec)

    def add_text_area(self, placeholder: str = "", initial_val: str = "", opts: dict[str, Any] | None = None, **kwargs: Any) -> SimpleControlRef:
        return self._register_control(self._merge_opts({"control_type": "textarea", "placeholder": placeholder, "value": initial_val}, opts, kwargs))

    add_textarea = add_text_area

    def add_search_input(self, placeholder: str = "Search...", on_change: Callable[..., Any] | None = None, opts: dict[str, Any] | None = None, **kwargs: Any) -> SimpleControlRef:
        ref = self._register_control(self._merge_opts({"control_type": "search_input", "placeholder": placeholder, "value": ""}, opts, kwargs))
        if on_change:
            self.on_change(ref.control_id, on_change)
        return ref

    add_search = add_search_input
    add_search_field = add_search_input

    def add_animated_input(self, placeholder: str = "Search...", value: str = "", on_change: Callable[..., Any] | None = None, opts: dict[str, Any] | None = None, **kwargs: Any) -> SimpleControlRef:
        ref = self._register_control(self._merge_opts({"control_type": "animated_input", "placeholder": placeholder, "value": value}, opts, kwargs))
        if on_change:
            self.on_change(ref.control_id, on_change)
        return ref

    def add_inline_editable_label(self, control_id: str | None = None, text: str = "", opts: dict[str, Any] | None = None, **kwargs: Any) -> SimpleControlRef:
        spec = self._merge_opts({"control_type": "inline_editable_label", "value": text}, opts, kwargs)
        if control_id:
            spec["id"] = control_id
        return self._register_control(spec)

    def add_file_picker_field(self, control_id: str, placeholder: str = "/tmp/demo/file.txt", opts: dict[str, Any] | None = None, **kwargs: Any) -> SimpleControlRef:
        ref = self._register_control(self._merge_opts({"control_type": "file_picker_field", "id": control_id, "placeholder": placeholder, "value": ""}, opts, kwargs))

        def _pick(w: SimpleWindow, _val: Any) -> None:
            picked = w.open_file({"title": "Select File"})
            if picked:
                w.set_value(ref.control_id, picked)

        self.on_click(ref.control_id, _pick)
        return ref

    def add_checkbox(self, label: str, checked: bool = False, on_change: Callable[..., Any] | None = None, opts: dict[str, Any] | None = None, **kwargs: Any) -> SimpleControlRef:
        ref = self._register_control(self._merge_opts({"control_type": "checkbox", "label": label, "checked": bool(checked), "value": bool(checked)}, opts, kwargs))
        if on_change:
            self.on_change(ref.control_id, on_change)
        return ref

    def add_switch(self, label: str, checked: bool = False, on_change: Callable[..., Any] | None = None, opts: dict[str, Any] | None = None, **kwargs: Any) -> SimpleControlRef:
        ref = self._register_control(self._merge_opts({"control_type": "switch", "label": label, "checked": bool(checked), "value": bool(checked)}, opts, kwargs))
        if on_change:
            self.on_change(ref.control_id, on_change)
        return ref

    def add_radio(self, label: str, group_name: str, checked: bool = False, opts: dict[str, Any] | None = None, **kwargs: Any) -> SimpleControlRef:
        return self._register_control(self._merge_opts({"control_type": "radio", "label": label, "group": group_name, "checked": bool(checked)}, opts, kwargs))

    def add_radio_group(self, group_name: str, options: list[str], selected: str | None = None, on_change: Callable[..., Any] | None = None, opts: dict[str, Any] | None = None, **kwargs: Any) -> SimpleControlRef:
        val = selected if selected is not None else (options[0] if options else "")
        ref = self._register_control(self._merge_opts({"control_type": "radio_group", "id": group_name, "items": list(options), "value": val}, opts, kwargs))
        if on_change:
            self.on_change(ref.control_id, on_change)
        return ref

    def add_segmented_control(self, items: list[str], selected_index: int = 0, on_change: Callable[..., Any] | None = None, opts: dict[str, Any] | None = None, **kwargs: Any) -> SimpleControlRef:
        val = items[selected_index] if 0 <= selected_index < len(items) else ""
        ref = self._register_control(self._merge_opts({"control_type": "segmented_control", "items": list(items), "selected_index": int(selected_index), "value": val}, opts, kwargs))
        if on_change:
            self.on_change(ref.control_id, on_change)
        return ref

    def add_pill_toggle(self, control_id: str, options: list[str], selected_index: int = 0, on_change: Callable[..., Any] | None = None, opts: dict[str, Any] | None = None, **kwargs: Any) -> SimpleControlRef:
        val = options[selected_index] if 0 <= selected_index < len(options) else ""
        ref = self._register_control(self._merge_opts({"control_type": "pill_toggle", "id": control_id, "items": list(options), "selected_index": int(selected_index), "value": val}, opts, kwargs))
        if on_change:
            self.on_change(ref.control_id, on_change)
        return ref

    def add_mode_control(self, control_id: str, modes: list[str], selected_index: int = 0, on_change: Callable[..., Any] | None = None, opts: dict[str, Any] | None = None, **kwargs: Any) -> SimpleControlRef:
        return self.add_pill_toggle(control_id, modes, selected_index, on_change, opts, **kwargs)

    def add_dropdown(
        self,
        items_or_id: list[str] | str,
        selected_or_items: Any = None,
        on_change_or_selected: Any = None,
        on_change: Callable[..., Any] | None = None,
        opts: dict[str, Any] | None = None,
        **kwargs: Any,
    ) -> SimpleControlRef:
        cid: str | None = None
        if isinstance(items_or_id, str):
            cid = items_or_id
            items = list(selected_or_items or [])
            sel = on_change_or_selected
            cb = on_change
        else:
            items = list(items_or_id or [])
            sel = selected_or_items
            cb = on_change_or_selected if callable(on_change_or_selected) else on_change

        if isinstance(sel, int) and 0 <= sel < len(items):
            sel_val = items[sel]
        elif sel is not None:
            # Support partial match like "Pro" -> "Pro ($19/mo)"
            sel_str = str(sel)
            matched = next((x for x in items if str(x) == sel_str), None) or next((x for x in items if sel_str in str(x)), None)
            sel_val = matched if matched is not None else sel_str
        else:
            sel_val = items[0] if items else ""

        spec = self._merge_opts({"control_type": "dropdown", "options": items, "value": sel_val}, opts, kwargs)
        if cid:
            spec["id"] = cid
        ref = self._register_control(spec)
        if cb:
            self.on_change(ref.control_id, cb)
        return ref

    add_combo_box = add_dropdown
    add_pull_down = add_dropdown

    def add_theme_selector(self, control_id: str = "dd_theme", label: str = "Theme:", on_change: Callable[..., Any] | None = None) -> SimpleControlRef:
        if label:
            self.add_label(label)
        ref = self._register_control(
            {
                "control_type": "theme_selector",
                "id": control_id,
                "value": self.theme,
                "is_theme_selector": True,
                "favorite_themes": list(DEFAULT_FAVORITE_SIMPLEGUI_THEMES),
            }
        )

        def _on_pick(w: SimpleWindow, val: Any) -> None:
            if val:
                w.set_theme(str(val), persist=True)
                w.toast(f"Theme: {auto_short_theme_name(str(val))}")
                if on_change:
                    invoke_callback(on_change, w, val)

        self.on_change(control_id, _on_pick)
        return ref

    def add_list_box(
        self,
        items_or_id: list[str] | str,
        selected_or_items: Any = None,
        on_change_or_selected: Any = None,
        on_change: Callable[..., Any] | None = None,
        opts: dict[str, Any] | None = None,
        **kwargs: Any,
    ) -> SimpleControlRef:
        cid: str | None = None
        if isinstance(items_or_id, str):
            cid = items_or_id
            items = list(selected_or_items or [])
            sel = on_change_or_selected
            cb = on_change
        else:
            items = list(items_or_id or [])
            sel = selected_or_items
            cb = on_change_or_selected if callable(on_change_or_selected) else on_change
        if isinstance(sel, int) and 0 <= sel < len(items):
            sel = items[sel]
        spec = self._merge_opts({"control_type": "listbox", "options": items, "value": sel}, opts, kwargs)
        if cid:
            spec["id"] = cid
        ref = self._register_control(spec)
        if cb:
            self.on_change(ref.control_id, cb)
        return ref

    add_listbox = add_list_box

    def add_slider(self, min_val: float = 0, max_val: float = 100, value: float = 50, on_change: Callable[..., Any] | None = None, opts: dict[str, Any] | None = None, **kwargs: Any) -> SimpleControlRef:
        ref = self._register_control(self._merge_opts({"control_type": "slider", "min_value": min_val, "max_value": max_val, "value": value}, opts, kwargs))
        if on_change:
            self.on_change(ref.control_id, on_change)
        return ref

    def add_vertical_slider(self, control_id: str, min_val: float = 0, max_val: float = 100, value: float = 50, opts: dict[str, Any] | None = None, **kwargs: Any) -> SimpleControlRef:
        return self._register_control(self._merge_opts({"control_type": "vertical_slider", "id": control_id, "min_value": min_val, "max_value": max_val, "value": value}, opts, kwargs))

    def add_range_slider(self, control_id: str, min_val: float = 0, max_val: float = 100, low: float = 20, high: float = 80, opts: dict[str, Any] | None = None, **kwargs: Any) -> SimpleControlRef:
        return self._register_control(self._merge_opts({"control_type": "range_slider", "id": control_id, "min_value": min_val, "max_value": max_val, "low": low, "high": high, "value": [low, high]}, opts, kwargs))

    def add_stepper(self, min_val: float = 0, max_val: float = 100, value: float = 0, on_change: Callable[..., Any] | None = None, opts: dict[str, Any] | None = None, **kwargs: Any) -> SimpleControlRef:
        ref = self._register_control(self._merge_opts({"control_type": "stepper", "min_value": min_val, "max_value": max_val, "value": value}, opts, kwargs))
        if on_change:
            self.on_change(ref.control_id, on_change)
        return ref

    def add_unit_input(self, control_id: str, value: float = 0, unit: str = "ms", opts: dict[str, Any] | None = None, **kwargs: Any) -> SimpleControlRef:
        return self._register_control(self._merge_opts({"control_type": "unit_input", "id": control_id, "value": value, "unit": unit}, opts, kwargs))

    def add_progress_bar(self, value: float = 0, max_val: float = 100, opts: dict[str, Any] | None = None, **kwargs: Any) -> SimpleControlRef:
        return self._register_control(self._merge_opts({"control_type": "progress_bar", "value": value, "max_value": max_val}, opts, kwargs))

    def add_color_well(self, initial_color: str = "#38bdf8", on_change: Callable[..., Any] | None = None, opts: dict[str, Any] | None = None, **kwargs: Any) -> SimpleControlRef:
        ref = self._register_control(self._merge_opts({"control_type": "color_well", "value": initial_color}, opts, kwargs))
        if on_change:
            self.on_change(ref.control_id, on_change)
        return ref

    def add_color_palette(self, control_id: str, colors: list[str] | None = None, selected: str = "#0284c7", on_change: Callable[..., Any] | None = None, opts: dict[str, Any] | None = None, **kwargs: Any) -> SimpleControlRef:
        ref = self._register_control(self._merge_opts({"control_type": "color_palette", "id": control_id, "colors": colors or ["#0284c7", "#10b981", "#f59e0b", "#ef4444"], "value": selected}, opts, kwargs))
        if on_change:
            self.on_change(ref.control_id, on_change)
        return ref

    def add_date_picker(self, initial_date: str = "", on_change: Callable[..., Any] | None = None, opts: dict[str, Any] | None = None, **kwargs: Any) -> SimpleControlRef:
        ref = self._register_control(self._merge_opts({"control_type": "date_picker", "value": initial_date}, opts, kwargs))
        if on_change:
            self.on_change(ref.control_id, on_change)
        return ref

    def add_time_picker(self, initial_time: str = "", on_change: Callable[..., Any] | None = None, opts: dict[str, Any] | None = None, **kwargs: Any) -> SimpleControlRef:
        ref = self._register_control(self._merge_opts({"control_type": "time_picker", "value": initial_time}, opts, kwargs))
        if on_change:
            self.on_change(ref.control_id, on_change)
        return ref

    def add_badge(self, text: str, badge_type: str = "info", opts: dict[str, Any] | None = None, **kwargs: Any) -> SimpleControlRef:
        return self._register_control(self._merge_opts({"control_type": "badge", "text": text, "badge_type": badge_type}, opts, kwargs))

    def add_banner(self, message: str, style: str = "info", opts: dict[str, Any] | None = None, **kwargs: Any) -> SimpleControlRef:
        return self._register_control(self._merge_opts({"control_type": "banner", "text": message, "badge_type": style}, opts, kwargs))

    add_status_banner = add_banner

    def add_info_callout(self, title: str, body: str = "", alert_type: str = "info", opts: dict[str, Any] | None = None, **kwargs: Any) -> SimpleControlRef:
        return self._register_control(self._merge_opts({"control_type": "info_callout", "title": title, "body": body, "alert_type": alert_type}, opts, kwargs))

    add_callout_panel = add_info_callout

    def add_hero_banner(self, title: str, subtitle: str = "", badge: str = "", opts: dict[str, Any] | None = None, **kwargs: Any) -> SimpleControlRef:
        return self._register_control(self._merge_opts({"control_type": "hero_banner", "title": title, "subtitle": subtitle, "badge": badge}, opts, kwargs))

    add_hero_display = add_hero_banner

    def add_link(self, text: str, url: str = "#", opts: dict[str, Any] | None = None, **kwargs: Any) -> SimpleControlRef:
        return self._register_control(self._merge_opts({"control_type": "link", "text": text, "url": url}, opts, kwargs))

    def add_pin_code(self, control_id: str, digits: int = 4, on_change: Callable[..., Any] | None = None, opts: dict[str, Any] | None = None, **kwargs: Any) -> SimpleControlRef:
        ref = self._register_control(self._merge_opts({"control_type": "pin_code", "id": control_id, "digits": digits, "value": ""}, opts, kwargs))
        if on_change:
            self.on_change(ref.control_id, on_change)
        return ref

    def add_breadcrumbs(self, control_id: str, items: list[str], on_click: Callable[..., Any] | None = None, opts: dict[str, Any] | None = None, **kwargs: Any) -> SimpleControlRef:
        ref = self._register_control(self._merge_opts({"control_type": "breadcrumbs", "id": control_id, "items": list(items)}, opts, kwargs))
        if on_click:
            self.on_click(ref.control_id, on_click)
        return ref

    def add_pagination(self, control_id: str, total_pages: int = 5, current_page: int = 1, on_change: Callable[..., Any] | None = None, opts: dict[str, Any] | None = None, **kwargs: Any) -> SimpleControlRef:
        ref = self._register_control(self._merge_opts({"control_type": "pagination", "id": control_id, "total_pages": total_pages, "current_page": current_page, "value": current_page}, opts, kwargs))
        if on_change:
            self.on_change(ref.control_id, on_change)
        return ref

    def add_table(
        self,
        headers_or_id: list[str] | str,
        rows_or_headers: list[Any],
        on_select_or_rows: Any = None,
        on_select: Callable[..., Any] | None = None,
        opts: dict[str, Any] | None = None,
        **kwargs: Any,
    ) -> SimpleControlRef:
        cid: str | None = None
        if isinstance(headers_or_id, str):
            cid = headers_or_id
            headers = list(rows_or_headers)
            rows = list(on_select_or_rows or [])
            cb = on_select
        else:
            headers = list(headers_or_id)
            rows = list(rows_or_headers)
            cb = on_select_or_rows if callable(on_select_or_rows) else on_select
        spec = self._merge_opts({"control_type": "table", "headers": headers, "rows": rows}, opts, kwargs)
        if cid:
            spec["id"] = cid
        ref = self._register_control(spec)
        if cb:
            self.on_click(ref.control_id, cb)
        return ref

    add_grid_table = add_table

    def add_tree_view(self, nodes: list[Any], on_select: Callable[..., Any] | None = None, opts: dict[str, Any] | None = None, **kwargs: Any) -> SimpleControlRef:
        ref = self._register_control(self._merge_opts({"control_type": "tree_view", "nodes": list(nodes)}, opts, kwargs))
        if on_select:
            self.on_click(ref.control_id, on_select)
        return ref

    def add_property_grid(self, control_id: str, properties: dict[str, Any], opts: dict[str, Any] | None = None, **kwargs: Any) -> SimpleControlRef:
        return self._register_control(self._merge_opts({"control_type": "property_grid", "id": control_id, "properties": dict(properties)}, opts, kwargs))

    def add_console(self, control_id: str, height: int = 160, lines: list[str] | None = None, opts: dict[str, Any] | None = None, **kwargs: Any) -> SimpleControlRef:
        return self._register_control(self._merge_opts({"control_type": "console", "id": control_id, "height": height, "lines": list(lines or [])}, opts, kwargs))

    def add_terminal_view(self, lines: list[str] | None = None, width: int | None = None, height: int = 160, opts: dict[str, Any] | None = None, **kwargs: Any) -> SimpleControlRef:
        base: dict[str, Any] = {"control_type": "terminal_view", "lines": list(lines or []), "height": height}
        if width is not None:
            base["width"] = width
        return self._register_control(self._merge_opts(base, opts, kwargs))

    def add_log_viewer(self, control_id: str, entries: list[Any] | None = None, height: int = 180, opts: dict[str, Any] | None = None, **kwargs: Any) -> SimpleControlRef:
        return self._register_control(self._merge_opts({"control_type": "log_viewer", "id": control_id, "lines": list(entries or []), "height": height}, opts, kwargs))

    def add_code_view(self, code: str, language: str = "python", opts: dict[str, Any] | None = None, **kwargs: Any) -> SimpleControlRef:
        return self._register_control(self._merge_opts({"control_type": "code_view", "code": code, "language": language}, opts, kwargs))

    add_code_snippet = add_code_view

    def add_code_editor(self, code: str, language: str = "python", width: int | None = None, height: int = 180, opts: dict[str, Any] | None = None, **kwargs: Any) -> SimpleControlRef:
        base: dict[str, Any] = {"control_type": "code_editor", "value": code, "code": code, "language": language, "height": height}
        if width is not None:
            base["width"] = width
        return self._register_control(self._merge_opts(base, opts, kwargs))

    def add_code_studio(self, title: str, code: str, language: str = "python", opts: dict[str, Any] | None = None, **kwargs: Any) -> SimpleControlRef:
        return self._register_control(self._merge_opts({"control_type": "code_studio", "title": title, "code": code, "language": language}, opts, kwargs))

    def add_diff_view(self, original: str, modified: str, opts: dict[str, Any] | None = None, **kwargs: Any) -> SimpleControlRef:
        return self._register_control(self._merge_opts({"control_type": "diff_view", "original": original, "modified": modified}, opts, kwargs))

    def add_json_tree(self, data: Any, opts: dict[str, Any] | None = None, **kwargs: Any) -> SimpleControlRef:
        return self._register_control(self._merge_opts({"control_type": "json_tree", "data": data}, opts, kwargs))

    def add_markdown_view(self, control_id: str, markdown_text: str = "", opts: dict[str, Any] | None = None, **kwargs: Any) -> SimpleControlRef:
        return self._register_control(self._merge_opts({"control_type": "markdown_view", "id": control_id, "text": markdown_text}, opts, kwargs))

    def add_html_view(self, html_or_id: str, html_body: str | None = None, opts: dict[str, Any] | None = None, **kwargs: Any) -> SimpleControlRef:
        if html_body is not None:
            spec = self._merge_opts({"control_type": "html_view", "id": html_or_id, "text": html_body}, opts, kwargs)
        else:
            spec = self._merge_opts({"control_type": "html_view", "text": html_or_id}, opts, kwargs)
        return self._register_control(spec)

    def add_image(self, src: str, width: int = 160, height: int = 120, opts: dict[str, Any] | None = None, **kwargs: Any) -> SimpleControlRef:
        return self._register_control(self._merge_opts({"control_type": "image", "src": src, "width": width, "height": height}, opts, kwargs))

    def add_chart(self, control_id: str, chart_type: str = "line", height: int = 160, series: list[dict[str, Any]] | None = None, labels: list[str] | None = None, opts: dict[str, Any] | None = None, **kwargs: Any) -> SimpleControlRef:
        return self._register_control(self._merge_opts({"control_type": "chart", "id": control_id, "chart_type": chart_type, "height": height, "series": series, "labels": labels}, opts, kwargs))

    def add_sparkline(self, control_id: str, values: list[float], height: int = 34, opts: dict[str, Any] | None = None, **kwargs: Any) -> SimpleControlRef:
        return self._register_control(self._merge_opts({"control_type": "sparkline", "id": control_id, "values": list(values), "height": height}, opts, kwargs))

    def add_circular_progress(self, control_id: str, value: float = 0, title: str = "Progress", subtitle: str = "", opts: dict[str, Any] | None = None, **kwargs: Any) -> SimpleControlRef:
        return self._register_control(self._merge_opts({"control_type": "circular_progress", "id": control_id, "value": value, "title": title, "subtitle": subtitle}, opts, kwargs))

    def add_donut_chart(self, control_id: str, title: str, percent: float = 50, subtitle: str = "", opts: dict[str, Any] | None = None, **kwargs: Any) -> SimpleControlRef:
        return self._register_control(self._merge_opts({"control_type": "donut_chart", "id": control_id, "title": title, "value": percent, "subtitle": subtitle}, opts, kwargs))

    def add_gauge(self, control_id: str, title: str, value: float = 50, opts: dict[str, Any] | None = None, **kwargs: Any) -> SimpleControlRef:
        return self._register_control(self._merge_opts({"control_type": "gauge", "id": control_id, "title": title, "value": value}, opts, kwargs))

    def add_stat_grid(self, stats: list[dict[str, Any]], opts: dict[str, Any] | None = None, **kwargs: Any) -> SimpleControlRef:
        return self._register_control(self._merge_opts({"control_type": "stat_grid", "stats": list(stats)}, opts, kwargs))

    def add_score_card(self, title: str, score: Any, subtitle: str = "", grade: str = "", opts: dict[str, Any] | None = None, **kwargs: Any) -> SimpleControlRef:
        return self._register_control(self._merge_opts({"control_type": "score_card", "title": title, "score": score, "subtitle": subtitle, "grade": grade}, opts, kwargs))

    def add_activity_feed(self, control_id: str, height: int = 160, items: list[dict[str, str]] | None = None, opts: dict[str, Any] | None = None, **kwargs: Any) -> SimpleControlRef:
        return self._register_control(self._merge_opts({"control_type": "activity_feed", "id": control_id, "height": height, "items": list(items or [])}, opts, kwargs))

    def add_list_group(self, items: list[Any], on_select: Callable[..., Any] | None = None, opts: dict[str, Any] | None = None, **kwargs: Any) -> SimpleControlRef:
        ref = self._register_control(self._merge_opts({"control_type": "list_group", "items": list(items)}, opts, kwargs))
        if on_select:
            self.on_click(ref.control_id, on_select)
        return ref

    def add_nav_rail(self, items: list[Any], on_select: Callable[..., Any] | None = None, opts: dict[str, Any] | None = None, **kwargs: Any) -> SimpleControlRef:
        ref = self._register_control(self._merge_opts({"control_type": "nav_rail", "items": list(items)}, opts, kwargs))
        if on_select:
            self.on_click(ref.control_id, on_select)
        return ref

    def add_disclosure(self, title: str, content: str, expanded: bool = False, opts: dict[str, Any] | None = None, **kwargs: Any) -> SimpleControlRef:
        return self._register_control(self._merge_opts({"control_type": "disclosure", "title": title, "content": content, "expanded": expanded}, opts, kwargs))

    add_collapsible_section = add_disclosure

    def add_tabs(self, tab_names: list[str], selected_index: int = 0, panels: list[str] | None = None, opts: dict[str, Any] | None = None, **kwargs: Any) -> SimpleControlRef:
        return self._register_control(self._merge_opts({"control_type": "tabs", "tab_names": list(tab_names), "selected_index": selected_index, "panels": list(panels or [])}, opts, kwargs))

    def add_chat_thread(self, control_id: str, messages: list[dict[str, str]] | None = None, opts: dict[str, Any] | None = None, **kwargs: Any) -> SimpleControlRef:
        return self._register_control(self._merge_opts({"control_type": "chat_thread", "id": control_id, "messages": list(messages or [])}, opts, kwargs))

    add_chat_view = add_chat_thread

    def add_prompt_composer(self, control_id: str, placeholder: str = "Type a prompt...", on_send: Callable[..., Any] | None = None, opts: dict[str, Any] | None = None, **kwargs: Any) -> SimpleControlRef:
        ref = self._register_control(self._merge_opts({"control_type": "prompt_composer", "id": control_id, "placeholder": placeholder}, opts, kwargs))
        if on_send:
            self.on_click(ref.control_id, on_send)
        return ref

    def add_kanban_board(self, columns: list[dict[str, Any]], on_click: Callable[..., Any] | None = None, opts: dict[str, Any] | None = None, **kwargs: Any) -> SimpleControlRef:
        ref = self._register_control(self._merge_opts({"control_type": "kanban_board", "columns": list(columns)}, opts, kwargs))
        if on_click:
            self.on_click(ref.control_id, on_click)
        return ref

    def add_qr_code(self, control_id: str, text: str, size: int = 140, opts: dict[str, Any] | None = None, **kwargs: Any) -> SimpleControlRef:
        svg = encode_qr_svg(text, pixel_size=size)
        return self._register_control(self._merge_opts({"control_type": "qr_code", "id": control_id, "text": text, "svg": svg}, opts, kwargs))

    def add_menu_bar(self, control_id: str, menus: list[dict[str, Any]], on_click: Callable[..., Any] | None = None) -> SimpleControlRef:
        ref = self._register_control({"control_type": "menu_bar", "id": control_id, "menus": list(menus), "dock": "top"})
        if on_click:
            self.on_click(control_id, on_click)
        return ref

    def add_toolbar(self, control_id: str, items: list[str], on_click: Callable[..., Any] | None = None) -> SimpleControlRef:
        ref = self._register_control({"control_type": "toolbar", "id": control_id, "items": list(items), "dock": "top"})
        if on_click:
            self.on_click(control_id, on_click)
        return ref

    add_tool_bar = add_toolbar

    def add_status_bar(self, text: str = "Ready", control_id: str = "status_bar") -> SimpleControlRef:
        return self._register_control({"control_type": "status_bar", "id": control_id, "text": text, "dock": "bottom"})

    def set_status_bar_text(self, text: str) -> SimpleWindow:
        if self.has_control("status_bar"):
            self.set_text("status_bar", text)
        return self

    def set_status(self, text: str) -> SimpleWindow:
        if self.has_control("lblStatus"):
            self.set_text("lblStatus", text)
        elif self.has_control("lbl_status"):
            self.set_text("lbl_status", text)
        if self.has_control("status_bar"):
            self.set_text("status_bar", text)
        return self

    # Compound Labeled Form Fields
    def add_form_field(self, label: str, control_id: str, initial_val: str = "", placeholder: str = "") -> SimpleControlRef:
        return self._register_control({"control_type": "form_field", "id": control_id, "label": label, "value": initial_val, "placeholder": placeholder})

    def add_form_password(self, label: str, control_id: str, initial_val: str = "") -> SimpleControlRef:
        return self._register_control({"control_type": "form_password", "id": control_id, "label": label, "value": initial_val})

    def add_form_textarea(self, label: str, control_id: str, initial_val: str = "") -> SimpleControlRef:
        return self._register_control({"control_type": "form_textarea", "id": control_id, "label": label, "value": initial_val})

    def add_form_dropdown(self, label: str, control_id: str, options: list[str], selected: str = "") -> SimpleControlRef:
        val = selected or (options[0] if options else "")
        return self._register_control({"control_type": "form_dropdown", "id": control_id, "label": label, "options": list(options), "value": val})

    def add_form_slider(self, label: str, control_id: str, value: float = 50, min_val: float = 0, max_val: float = 100) -> SimpleControlRef:
        return self._register_control({"control_type": "form_slider", "id": control_id, "label": label, "value": value, "min_value": min_val, "max_value": max_val})

    def add_form_number(self, label: str, control_id: str, value: float = 0) -> SimpleControlRef:
        return self._register_control({"control_type": "form_number", "id": control_id, "label": label, "value": value})

    def add_form_date_picker(self, label: str, control_id: str, initial_date: str = "") -> SimpleControlRef:
        return self._register_control({"control_type": "form_date_picker", "id": control_id, "label": label, "value": initial_date})

    def add_form_progress(self, label: str, control_id: str, value: float = 0, max_val: float = 100) -> SimpleControlRef:
        return self._register_control({"control_type": "form_progress", "id": control_id, "label": label, "value": value, "max_value": max_val})

    def add_form_switch(self, label: str, control_id: str, switch_label: str = "", checked: bool = False) -> SimpleControlRef:
        return self._register_control({"control_type": "form_switch", "id": control_id, "label": label, "switch_label": switch_label, "checked": bool(checked), "value": bool(checked)})

    def add_form_link(self, label: str, control_id: str, text: str, url: str) -> SimpleControlRef:
        return self._register_control({"control_type": "form_link", "id": control_id, "label": label, "text": text, "url": url})

    # Nameless shorthand helpers (Bun / VLang parity)
    def donut(self, title: str, percent: float = 50, subtitle: str = "") -> SimpleControlRef:
        return self.add_donut_chart(self._next_id("donut"), title, percent, subtitle)

    def score_card(self, title: str, score: Any, subtitle: str = "", grade: str = "") -> SimpleControlRef:
        return self.add_score_card(title, score, subtitle, grade)

    def search_field(self, placeholder: str = "Search...", on_change: Callable[..., Any] | None = None) -> SimpleControlRef:
        return self.add_search_input(placeholder, on_change)

    def code_box(self, code: str, language: str = "python") -> SimpleControlRef:
        return self.add_code_view(code, language)

    def banner(self, message: str, style: str = "info") -> SimpleControlRef:
        return self.add_banner(message, style)

    def stat_card(self, label: str, value: Any) -> SimpleControlRef:
        return self.add_score_card(label, value)

    def stat_grid(self, stats: list[dict[str, Any]]) -> SimpleControlRef:
        return self.add_stat_grid(stats)

    def radial_gauge(self, title: str, value: float = 50) -> SimpleControlRef:
        return self.add_gauge(self._next_id("gauge"), title, value)

    def nav_rail(self, items: list[Any], on_select: Callable[..., Any] | None = None) -> SimpleControlRef:
        return self.add_nav_rail(items, on_select)

    def floating_toolbar(self, tools: list[Any], on_select: Callable[..., Any] | None = None) -> SimpleControlRef:
        return self.add_floating_toolbar(tools, on_select)

    def password(self, placeholder: str = "••••••••") -> SimpleControlRef:
        return self.add_password_input(placeholder)

    # DX Helpers
    def auto_form(self, schema: dict[str, dict[str, Any]], on_submit: Callable[..., Any] | None = None, submit_label: str = "Submit", card_title: str | None = None) -> dict[str, SimpleControlRef]:
        return build_auto_form(self, schema, on_submit=on_submit, submit_label=submit_label, card_title=card_title)

    build_auto_form = auto_form

    def enable_undo_redo(self, max_history: int = 50) -> UndoRedoController:
        return enable_undo_redo(self, max_history=max_history)

    def add_shortcut_help_modal(self, button_text: str = "⌨️ Shortcuts") -> SimpleControlRef:
        return add_shortcut_help_modal(self, button_text=button_text)

    def add_health_pill(self, control_id: str, check_fn: Callable[[], bool | tuple[bool, str]], interval_ms: int = 5000) -> SimpleControlRef:
        return add_health_pill(self, control_id, check_fn, interval_ms=interval_ms)

    # ------------------------------------------------------------------
    # Form Values, Typed Accessors & Dynamic Updates
    # ------------------------------------------------------------------
    def get_value(self, control_id: str) -> Any:
        if control_id in self.form_values_store:
            return self.form_values_store[control_id]
        spec = self.find_control(control_id)
        if spec:
            if "value" in spec:
                return spec["value"]
            if "checked" in spec:
                return bool(spec["checked"])
            return spec.get("text", "")
        return None

    def set_value(self, control_id: str, value: Any) -> SimpleWindow:
        self.form_values_store[control_id] = value
        spec = self.find_control(control_id)
        if spec:
            spec["value"] = value
            if "checked" in spec or spec.get("control_type") in ("checkbox", "switch", "form_switch"):
                spec["checked"] = bool(value)
        self._push_dom_update(control_id, {"value": value})
        if control_id in self._control_to_state:
            skey = self._control_to_state[control_id]
            if self.state_store.get(skey) != value:
                self.set_state(skey, value)
        return self

    def get_text(self, control_id: str) -> str:
        spec = self.find_control(control_id)
        if control_id in self.form_values_store and (not spec or spec.get("control_type") not in ("label", "heading", "badge", "status_bar")):
            val = self.form_values_store[control_id]
            return "" if val is None else str(val)
        if spec:
            val = spec.get("text") if spec.get("text") is not None else spec.get("value", "")
            return "" if val is None else str(val)
        return ""

    def set_text(self, control_id: str, text: str) -> SimpleWindow:
        s = str(text)
        spec = self.find_control(control_id)
        if spec:
            spec["text"] = s
            if "value" in spec or spec.get("control_type") in ("text_input", "textarea", "search_input", "form_field", "form_textarea", "dropdown", "form_dropdown"):
                spec["value"] = s
                self.form_values_store[control_id] = s
        else:
            self.form_values_store[control_id] = s
        self._push_dom_update(control_id, {"text": s})
        return self

    def set_html(self, control_id: str, html_str: str) -> SimpleWindow:
        spec = self.find_control(control_id)
        if spec:
            spec["text"] = str(html_str)
        self._push_dom_update(control_id, {"html": str(html_str)})
        return self

    def get_bool(self, control_id: str) -> bool:
        v = self.get_value(control_id)
        if isinstance(v, str):
            return v.strip().lower() in ("1", "true", "yes", "on")
        return bool(v)

    def set_bool(self, control_id: str, flag: bool) -> SimpleWindow:
        return self.set_value(control_id, bool(flag))

    def get_int(self, control_id: str, default: int = 0) -> int:
        try:
            return int(float(self.get_value(control_id)))
        except (TypeError, ValueError):
            return default

    def set_int(self, control_id: str, val: int) -> SimpleWindow:
        return self.set_value(control_id, int(val))

    def get_float(self, control_id: str, default: float = 0.0) -> float:
        try:
            return float(self.get_value(control_id))
        except (TypeError, ValueError):
            return default

    def set_float(self, control_id: str, val: float) -> SimpleWindow:
        return self.set_value(control_id, float(val))

    def increment(self, control_id: str, delta: int | float = 1) -> int | float:
        cur = self.get_float(control_id, 0)
        spec = self.find_control(control_id) or {}
        nxt = cur + delta
        if spec.get("min_value") is not None:
            nxt = max(float(spec["min_value"]), nxt)
        if spec.get("max_value") is not None:
            nxt = min(float(spec["max_value"]), nxt)
        if isinstance(delta, int) and float(nxt).is_integer():
            nxt_out: int | float = int(nxt)
        else:
            nxt_out = nxt
        self.set_value(control_id, nxt_out)
        return nxt_out

    def toggle_checked(self, control_id: str) -> bool:
        nxt = not self.get_bool(control_id)
        self.set_bool(control_id, nxt)
        return nxt

    def get_form_values(self) -> dict[str, Any]:
        out: dict[str, Any] = {}
        for c in self.controls:
            cid = str(c.get("id", ""))
            if not cid:
                continue
            if cid in self.form_values_store:
                out[cid] = self.form_values_store[cid]
            elif "value" in c:
                out[cid] = c["value"]
            elif "checked" in c:
                out[cid] = bool(c["checked"])
        return out

    def clear_form(self) -> SimpleWindow:
        for c in self.controls:
            cid = str(c.get("id", ""))
            ctype = str(c.get("control_type") or "").lower()
            if ctype in ("text_input", "password_input", "textarea", "search_input", "animated_input", "form_field", "form_password", "form_textarea"):
                self.set_value(cid, "")
            elif ctype in ("checkbox", "switch", "form_switch"):
                self.set_bool(cid, False)
        return self

    def enable_controls(self, ids: list[str]) -> SimpleWindow:
        for cid in ids:
            if spec := self.find_control(cid):
                spec["enabled"] = True
            self._push_dom_update(cid, {"disabled": False})
        return self

    def disable_controls(self, ids: list[str]) -> SimpleWindow:
        for cid in ids:
            if spec := self.find_control(cid):
                spec["enabled"] = False
            self._push_dom_update(cid, {"disabled": True})
        return self

    def show_controls(self, ids: list[str]) -> SimpleWindow:
        for cid in ids:
            if spec := self.find_control(cid):
                spec["visible"] = True
            self._push_dom_update(cid, {"hidden": False})
        return self

    def hide_controls(self, ids: list[str]) -> SimpleWindow:
        for cid in ids:
            if spec := self.find_control(cid):
                spec["visible"] = False
            self._push_dom_update(cid, {"hidden": True})
        return self

    def set_all(self, values: dict[str, Any]) -> SimpleWindow:
        for cid, val in values.items():
            self.set_value(cid, val)
        return self

    def get_all(self, ids: list[str]) -> dict[str, Any]:
        return {cid: self.get_value(cid) for cid in ids}

    def save_values_to_file(self, file_path: str | Path) -> Path:
        return save_state_to_file(file_path, self.get_form_values())

    def load_values_from_file(self, file_path: str | Path) -> dict[str, Any]:
        data = load_state_from_file(file_path, default={})
        if isinstance(data, dict):
            self.set_all(data)
        return data if isinstance(data, dict) else {}

    # Dynamic ListBox / Dropdown / Table / Feed / Chat helpers
    def add_list_item(self, control_id: str, item: str) -> SimpleWindow:
        spec = self.find_control(control_id)
        if spec:
            opts = list(spec.get("options") or [])
            opts.append(item)
            spec["options"] = opts
            self._push_dom_update(control_id, {"options": opts})
        return self

    def get_list_selected_text(self, control_id: str) -> str:
        val = self.get_value(control_id)
        if isinstance(val, list):
            return str(val[0]) if val else ""
        return str(val or "")

    def remove_selected_list_item(self, control_id: str) -> SimpleWindow:
        spec = self.find_control(control_id)
        if spec:
            sel = self.get_list_selected_text(control_id)
            opts = [x for x in (spec.get("options") or []) if str(x) != sel]
            spec["options"] = opts
            nxt = opts[0] if opts else ""
            self.form_values_store[control_id] = nxt
            spec["value"] = nxt
            self._push_dom_update(control_id, {"options": opts, "value": nxt})
        return self

    def clear_list_items(self, control_id: str) -> SimpleWindow:
        spec = self.find_control(control_id)
        if spec:
            spec["options"] = []
            spec["value"] = ""
            self.form_values_store[control_id] = ""
            self._push_dom_update(control_id, {"options": [], "value": ""})
        return self

    def set_table_rows(self, control_id: str, rows: list[list[Any]]) -> SimpleWindow:
        spec = self.find_control(control_id)
        if spec:
            spec["rows"] = list(rows)
            spec["_all_rows"] = list(rows)
        self._push_dom_update(control_id, {"tableRows": list(rows)})
        return self

    def append_table_row(self, control_id: str, row: list[Any]) -> SimpleWindow:
        spec = self.find_control(control_id)
        if spec:
            rows = list(spec.get("rows") or [])
            rows.append(list(row))
            spec["rows"] = rows
            spec["_all_rows"] = list(rows)
            self._push_dom_update(control_id, {"tableRows": rows})
        return self

    def get_selected_rows(self, control_id: str) -> list[Any]:
        val = self.get_value(control_id)
        if isinstance(val, list):
            return val
        return [val] if val not in (None, "") else []

    def add_activity_feed_item(self, control_id: str, time_str: str, message: str) -> SimpleWindow:
        item = {"time": str(time_str), "message": str(message)}
        spec = self.find_control(control_id)
        if spec:
            items = list(spec.get("items") or [])
            items.insert(0, item)
            if len(items) > 1000:
                items = items[:1000]
            spec["items"] = items
        self._push_dom_update(control_id, {"activityItem": item})
        return self

    def append_chat_message(self, control_id: str, role: str, content: str, msg_id: str | None = None) -> str:
        mid = msg_id or uuid.uuid4().hex[:10]
        msg = {"id": mid, "role": role, "content": content}
        spec = self.find_control(control_id)
        if spec:
            msgs = spec.setdefault("messages", [])
            msgs.append(msg)
            if len(msgs) > 1000:
                del msgs[:-1000]
        self._push_dom_update(control_id, {"chatMessage": msg})
        return mid

    def append_stream_chunk(self, control_id: str, msg_id: str, chunk: str) -> SimpleWindow:
        spec = self.find_control(control_id)
        if spec:
            for m in spec.get("messages", []):
                if m.get("id") == msg_id:
                    m["content"] = f"{m.get('content', '')}{chunk}"
                    break
        self._push_dom_update(control_id, {"streamChunk": {"id": msg_id, "chunk": chunk}})
        return self

    def finish_chat_stream(self, control_id: str, msg_id: str) -> SimpleWindow:
        return self

    def append_log_entry(self, control_id: str, level: str, message: str) -> SimpleWindow:
        line = f"[{level}] {message}"
        spec = self.find_control(control_id)
        if spec:
            lines = list(spec.get("lines") or [])
            lines.append(line)
            if len(lines) > 2000:
                lines = lines[-2000:]
            spec["lines"] = lines
            self._push_dom_update(control_id, {"text": "\n".join(lines)})
        return self

    # ------------------------------------------------------------------
    # Reactive State Store & Two-Way Binding
    # ------------------------------------------------------------------
    def set_state(self, key: str, value: Any) -> SimpleWindow:
        with self._state_lock:
            self.state_store[key] = value
            bound = self._state_bindings.get(key)
            cids = list(bound) if isinstance(bound, list) else ([bound] if bound else [])
            listeners = list(self._state_listeners.get(key, []))
        for cid in cids:
            if self.get_value(cid) != value:
                self.set_value(cid, value)
        for cb in listeners:
            invoke_callback(cb, self, value)
        return self

    def get_state(self, key: str) -> Any:
        return self.state_store.get(key)

    def get_state_or(self, key: str, default: Any) -> Any:
        return self.state_store.get(key, default)

    def set_state_int(self, key: str, value: int) -> SimpleWindow:
        return self.set_state(key, int(value))

    def get_state_int(self, key: str) -> int:
        return self.get_state_int_or(key, 0)

    def get_state_int_or(self, key: str, default: int = 0) -> int:
        try:
            return int(self.state_store[key]) if key in self.state_store else default
        except (TypeError, ValueError):
            return default

    def set_state_bool(self, key: str, value: bool) -> SimpleWindow:
        return self.set_state(key, bool(value))

    def get_state_bool(self, key: str) -> bool:
        return self.get_state_bool_or(key, False)

    def get_state_bool_or(self, key: str, default: bool = False) -> bool:
        if key not in self.state_store:
            return default
        v = self.state_store[key]
        if isinstance(v, str):
            return v.strip().lower() in ("1", "true", "yes", "on")
        return bool(v)

    def set_state_float(self, key: str, value: float) -> SimpleWindow:
        return self.set_state(key, float(value))

    def get_state_float(self, key: str) -> float:
        return self.get_state_float_or(key, 0.0)

    def get_state_float_or(self, key: str, default: float = 0.0) -> float:
        try:
            return float(self.state_store[key]) if key in self.state_store else default
        except (TypeError, ValueError):
            return default

    def has_state(self, key: str) -> bool:
        return key in self.state_store

    def remove_state(self, key: str) -> SimpleWindow:
        self.state_store.pop(key, None)
        return self

    def clear_state(self) -> SimpleWindow:
        self.state_store.clear()
        return self

    def toggle_state_bool(self, key: str) -> bool:
        nxt = not self.get_state_bool(key)
        self.set_state_bool(key, nxt)
        return nxt

    def increment_state_int(self, key: str, delta: int = 1) -> int:
        nxt = self.get_state_int(key) + int(delta)
        self.set_state_int(key, nxt)
        return nxt

    def on_state_change(self, key: str, callback: Callable[..., Any]) -> SimpleWindow:
        self._state_listeners.setdefault(key, []).append(callback)
        return self

    def bind_state(self, control_id: str, state_key: str) -> SimpleWindow:
        with self._state_lock:
            existing = self._state_bindings.get(state_key)
            if isinstance(existing, list):
                if control_id not in existing:
                    existing.append(control_id)
            elif existing and existing != control_id:
                self._state_bindings[state_key] = [existing, control_id]
            else:
                self._state_bindings[state_key] = [control_id]
            self._control_to_state[control_id] = state_key
        if state_key in self.state_store:
            self.set_value(control_id, self.state_store[state_key])
        else:
            cur = self.get_value(control_id)
            if cur is not None:
                self.state_store[state_key] = cur
        return self

    bind_control = bind_state
    bind_value = bind_state

    # ------------------------------------------------------------------
    # App & Form State Persistence
    # ------------------------------------------------------------------
    def enable_auto_save(self) -> SimpleWindow:
        self.auto_save_state = True
        return self

    def disable_auto_save(self) -> SimpleWindow:
        self.auto_save_state = False
        return self

    def save_app_state(self, app_id: str | None = None) -> Path:
        aid = app_id or self.get_app_id()
        target = get_app_state_dir(aid) / "state.json"
        return save_state_to_file(target, self.state_store)

    def save_app_state_or(self, app_id: str | None = None) -> bool:
        try:
            self.save_app_state(app_id)
            return True
        except Exception:
            return False

    def has_saved_app_state(self, app_id: str | None = None) -> bool:
        aid = app_id or self.get_app_id()
        return (get_app_state_dir(aid) / "state.json").exists()

    def load_app_state(self, app_id: str | None = None) -> dict[str, Any]:
        aid = app_id or self.get_app_id()
        data = load_state_from_file(get_app_state_dir(aid) / "state.json", default={})
        if isinstance(data, dict):
            for k, v in data.items():
                self.set_state(k, v)
            return data
        return {}

    def clear_app_state(self, app_id: str | None = None) -> SimpleWindow:
        aid = app_id or self.get_app_id()
        p = get_app_state_dir(aid) / "state.json"
        if p.exists():
            p.unlink()
        return self

    def save_app_form_state(self, app_id: str | None = None) -> Path:
        aid = app_id or self.get_app_id()
        target = get_app_state_dir(aid) / "form_state.json"
        persisted_values: dict[str, Any] = {}
        all_vals = self.get_form_values()
        for cid, val in all_vals.items():
            spec = self.find_control(cid)
            if spec and should_persist_control(spec):
                persisted_values[cid] = val
        persisted_state: dict[str, Any] = {}
        for sk, sval in self.state_store.items():
            sk_low = str(sk).lower()
            if any(h in sk_low for h in _SENSITIVE_HINTS) or any(h in sk_low for h in _LOG_HINTS):
                continue
            bound = self._state_bindings.get(sk)
            cids = list(bound) if isinstance(bound, list) else ([bound] if bound else [])
            if any((spec := self.find_control(cid)) is not None and not should_persist_control(spec) for cid in cids):
                continue
            persisted_state[sk] = sval
        payload = {
            "width": self.width,
            "height": self.height,
            "theme": self.theme,
            "state": persisted_state,
            "values": persisted_values,
        }
        return save_state_to_file(target, payload)

    def save_app_form_state_or(self, app_id: str | None = None) -> bool:
        try:
            self.save_app_form_state(app_id)
            return True
        except Exception:
            return False

    def restore_app_form_state(self, app_id: str | None = None) -> bool:
        aid = app_id or self.get_app_id()
        target = get_app_state_dir(aid) / "form_state.json"
        if not target.exists():
            return False
        data = load_state_from_file(target, default={})
        if not isinstance(data, dict):
            return False
        if isinstance(data.get("width"), int) and data["width"] >= 200:
            self.width = data["width"]
        if isinstance(data.get("height"), int) and data["height"] >= 150:
            self.height = data["height"]
        if isinstance(data.get("theme"), str) and data["theme"]:
            self.theme = get_theme(data["theme"])["key"]
        if isinstance(data.get("state"), dict):
            for k, v in data["state"].items():
                self.set_state(k, v)
        if isinstance(data.get("values"), dict):
            for cid, val in data["values"].items():
                spec = self.find_control(cid)
                if spec and should_persist_control(spec):
                    self.set_value(cid, val)
        return True

    def clear_app_form_state(self, app_id: str | None = None) -> SimpleWindow:
        aid = app_id or self.get_app_id()
        p = get_app_state_dir(aid) / "form_state.json"
        if p.exists():
            p.unlink()
        return self

    # ------------------------------------------------------------------
    # Event Registration & IPC Dispatch
    # ------------------------------------------------------------------
    def _register_event(self, control_id: str, event_type: str, handler: Callable[..., Any]) -> SimpleWindow:
        self._event_handlers[f"{control_id}:{event_type.lower()}"] = handler
        return self

    def on_click(self, control_id: str, handler: Callable[..., Any]) -> SimpleWindow:
        return self._register_event(control_id, "onclick", handler)

    bind_click = on_click

    def on_double_click(self, control_id: str, handler: Callable[..., Any]) -> SimpleWindow:
        return self._register_event(control_id, "ondoubleclick", handler)

    on_dbl_click = on_double_click
    bind_dbl_click = on_double_click

    def on_right_click(self, control_id: str, handler: Callable[..., Any]) -> SimpleWindow:
        return self._register_event(control_id, "onrightclick", handler)

    bind_right_click = on_right_click

    def on_change(self, control_id: str, handler: Callable[..., Any]) -> SimpleWindow:
        return self._register_event(control_id, "onchange", handler)

    bind_change = on_change

    def on_enter(self, control_id: str, handler: Callable[..., Any]) -> SimpleWindow:
        return self._register_event(control_id, "onenter", handler)

    bind_enter = on_enter

    def on_hover(self, control_id: str, handler: Callable[..., Any]) -> SimpleWindow:
        return self._register_event(control_id, "onhover", handler)

    def on_hover_exit(self, control_id: str, handler: Callable[..., Any]) -> SimpleWindow:
        return self._register_event(control_id, "onhoverexit", handler)

    def on_selection_change(self, control_id: str, handler: Callable[..., Any]) -> SimpleWindow:
        return self._register_event(control_id, "onselectionchange", handler)

    def on_shortcut(self, chord: str, handler: Callable[..., Any]) -> SimpleWindow:
        norm = chord.strip().lower().replace("cmd+", "meta+")
        self._event_handlers[f"shortcut_{norm}"] = handler
        return self

    bind_shortcut = on_shortcut

    def set_global_context_menu(self, items: list[str]) -> SimpleWindow:
        self._global_context_menu_items = list(items)
        return self

    def on_global_context_menu(self, callback: Callable[..., Any]) -> SimpleWindow:
        self._global_context_menu_cb = callback
        return self

    def on_lifecycle(self, event_name: str, handler: Callable[..., Any]) -> SimpleWindow:
        self._lifecycle_handlers.setdefault(event_name, []).append(handler)
        return self

    def _dispatch_ipc(self, method: str, args: list[Any]) -> Any:
        if method == "handleControlEventIPC":
            cid = str(args[0]) if len(args) > 0 else ""
            ev = str(args[1]).lower() if len(args) > 1 else "click"
            val = args[2] if len(args) > 2 else None
            ev_norm = ev if ev.startswith("on") else f"on{ev}"
            if ev_norm == "ondblclick":
                ev_norm = "ondoubleclick"

            if ev_norm == "onchange" and cid:
                self.form_values_store[cid] = val
                spec = self.find_control(cid)
                if spec:
                    spec["value"] = val
                    if "checked" in spec or spec.get("control_type") in ("checkbox", "switch", "form_switch"):
                        spec["checked"] = bool(val)
                if cid in self._control_to_state:
                    self.set_state(self._control_to_state[cid], val)
                if self._undo_controller is not None:
                    self._undo_controller.capture()

            cb = self._event_handlers.get(f"{cid}:{ev_norm}")
            if cb is not None:
                res = invoke_callback(cb, self, val)
                if isinstance(res, (SimpleWindow, SimpleControlRef)):
                    return None
                return res
            return None

        if method == "handleDialogResultIPC":
            req_id = str(args[0]) if len(args) > 0 else ""
            payload = args[1] if len(args) > 1 else {}
            self.dialogs.resolve_ipc(req_id, payload)
            return {"ok": True}

        if method == "handleShortcutIPC":
            chord = str(args[0]).lower() if args else ""
            cb = self._event_handlers.get(f"shortcut_{chord}")
            if cb:
                invoke_callback(cb, self, chord)
            return {"ok": True}

        if method == "handleGlobalContextMenuIPC":
            action = str(args[0]) if args else ""
            if self._global_context_menu_cb:
                invoke_callback(self._global_context_menu_cb, self, action)
            return {"ok": True}

        if method == "openUrl":
            url = str(args[0]) if args else ""
            return {"ok": open_url(url)}

        if method == "quitApp" or method == "closeWindow" or method == "handleWindowCloseIPC":
            self.close()
            return {"ok": True}

        return None

    # ------------------------------------------------------------------
    # Timers, Async & Busy State
    # ------------------------------------------------------------------
    def add_timer(self, interval_ms: int, callback: Callable[..., Any], id: str | None = None) -> str:  # noqa: A002
        tid = id or self._next_id("timer")
        self.remove_timer(tid)
        stop_ev = threading.Event()
        self._timers[tid] = stop_ev
        sec = max(0.05, float(interval_ms) / 1000.0)

        def _loop() -> None:
            while not stop_ev.wait(sec):
                if not self.is_window_running:
                    continue
                try:
                    invoke_callback(callback, self, tid)
                except Exception:
                    pass

        threading.Thread(target=_loop, daemon=True).start()
        return tid

    def remove_timer(self, timer_id: str) -> SimpleWindow:
        ev = self._timers.pop(timer_id, None)
        if ev is not None:
            ev.set()
        return self

    def delay(self, ms: int, callback: Callable[..., Any]) -> threading.Timer:
        t = threading.Timer(max(0.0, float(ms) / 1000.0), lambda: invoke_callback(callback, self, None))
        t.daemon = True
        t.start()
        return t

    def sleep(self, ms: int) -> None:
        time.sleep(max(0.0, float(ms) / 1000.0))

    def with_busy_state(
        self,
        control_ids: list[str],
        busy_message: str,
        fn: Callable[..., Any],
    ) -> None:
        prev_status = self.get_text("lblStatus") if self.has_control("lblStatus") else ""
        self.disable_controls(control_ids)
        self.set_status(busy_message)
        done_lock = threading.Lock()
        done_called = False

        def _done(final_msg: str | None = None) -> None:
            nonlocal done_called
            with done_lock:
                if done_called:
                    return
                done_called = True
            self.enable_controls(control_ids)
            self.set_status(final_msg if final_msg is not None else prev_status)

        accepts_done = False
        try:
            sig = inspect.signature(fn)
            params = [
                p
                for p in sig.parameters.values()
                if p.kind in (inspect.Parameter.POSITIONAL_ONLY, inspect.Parameter.POSITIONAL_OR_KEYWORD)
            ]
            has_varargs = any(p.kind == inspect.Parameter.VAR_POSITIONAL for p in sig.parameters.values())
            accepts_done = has_varargs or len(params) >= 2
        except (ValueError, TypeError):
            accepts_done = True

        def _worker() -> None:
            try:
                res = invoke_callback(fn, self, _done)
                if not accepts_done or (res is not None and not callable(res)):
                    _done(None)
            except Exception as exc:
                _done(f"Error: {exc}")

        threading.Thread(target=_worker, daemon=True).start()

    # ------------------------------------------------------------------
    # Dialog & Clipboard Delegation
    # ------------------------------------------------------------------
    def fire(self, *args: Any, **kwargs: Any) -> DialogResult:
        return self.dialogs.fire(*args, **kwargs)

    def info(self, title: str, message: str = "", callback: Callable[..., Any] | None = None) -> DialogResult:
        return self.dialogs.info(title, message, callback=callback)

    def warn(self, title: str, message: str = "", callback: Callable[..., Any] | None = None) -> DialogResult:
        return self.dialogs.warn(title, message, callback=callback)

    def error(self, title: str, message: str = "", callback: Callable[..., Any] | None = None) -> DialogResult:
        return self.dialogs.error(title, message, callback=callback)

    def show_alert(self, message: str, title: str = "Notice", callback: Callable[..., Any] | None = None) -> DialogResult:
        return self.dialogs.show_alert(message, title=title, callback=callback)

    def ask(self, message: str, title: str = "Confirm", callback: Callable[[bool], Any] | None = None) -> bool:
        return self.dialogs.ask(message, title=title, callback=callback)

    confirm = ask

    def prompt(self, message: str, default: str = "", title: str = "Input", callback: Callable[[str | None], Any] | None = None) -> str | None:
        return self.dialogs.prompt(message, default=default, title=title, callback=callback)

    show_prompt = prompt

    def input_dialog(self, input_type: str = "text", title: str = "Enter Value", opts: dict[str, Any] | None = None, callback: Callable[[Any], Any] | None = None) -> Any:
        return self.dialogs.input_dialog(input_type, title, opts, callback=callback)

    def select_dialog(self, title: str, options: dict[str, str] | list[Any], callback: Callable[[Any], Any] | None = None) -> Any:
        return self.dialogs.select_dialog(title, options, callback=callback)

    def queue_dialogs(self, steps: list[dict[str, Any]], callback: Callable[[list[DialogResult]], Any] | None = None) -> list[DialogResult]:
        return self.dialogs.queue_dialogs(steps, callback=callback)

    def toast(self, title_or_opts: str | dict[str, Any], timer: int | str = 2600, icon: str | None = None) -> None:
        if isinstance(timer, str):
            if icon is None:
                icon = timer
            timer = 2600
        self.dialogs.toast(title_or_opts, timer=timer, icon=icon)

    def show_loading(self, title: str = "Loading...", text: str = "") -> None:
        self.dialogs.show_loading(title, text)

    def close_dialog(self) -> None:
        self.dialogs.close_dialog()

    def open_file(self, opts: dict[str, Any] | None = None, callback: Callable[[str | None], Any] | None = None) -> str | None:
        return self.dialogs.open_file(opts, callback=callback)

    def open_files(self, opts: dict[str, Any] | None = None, callback: Callable[[list[str]], Any] | None = None) -> list[str]:
        return self.dialogs.open_files(opts, callback=callback)

    def save_file(self, opts: dict[str, Any] | None = None, callback: Callable[[str | None], Any] | None = None) -> str | None:
        return self.dialogs.save_file(opts, callback=callback)

    def open_folder(self, opts: dict[str, Any] | None = None, callback: Callable[[str | None], Any] | None = None) -> str | None:
        return self.dialogs.open_folder(opts, callback=callback)

    def copy_to_clipboard(self, text: str) -> bool:
        return copy_to_clipboard(text)

    # ------------------------------------------------------------------
    # HTML Generation, Live JS Push, Native pywebview & Hosted Mode
    # ------------------------------------------------------------------
    def generate_html(self, hosted_mode: bool = False, host_token: str | None = None) -> str:
        return generate_window_html(self, hosted_mode=hosted_mode, host_token=host_token)

    def eval_js(self, code: str) -> Any:
        if self._hosted_session is not None:
            self._hosted_session.push_eval(code)
            return None
        if self._webview_window is not None and self.is_window_running:
            try:
                return self._webview_window.evaluate_js(code)
            except Exception:
                return None
        return None

    def _push_dom_update(self, control_id: str, patch: dict[str, Any]) -> None:
        if not self.is_window_running:
            return
        self.eval_js(
            f"window.SimpleGUI && window.SimpleGUI.updateControl({json.dumps(str(control_id))}, {json.dumps(patch, ensure_ascii=False)});"
        )

    def _attach_hosted_session(self, session: HostedSession) -> None:
        self._hosted_session = session
        self._is_hosted = True
        self.is_window_running = True

    def serve(self, host: str = "127.0.0.1", port: int = 0, open_browser: bool = False, block: bool = True) -> BrowserHostServer:
        self._closed_once = False
        if self.auto_save_state:
            self.restore_app_form_state()
        server = BrowserHostServer(self, host=host, port=port)
        server.start(open_browser=open_browser, block=block)
        return server

    def _handle_close(self) -> None:
        with self._close_lock:
            if self._closed_once:
                return
            self._closed_once = True
        self.dialogs.cancel_all_pending()
        self.is_window_running = False
        for tid in list(self._timers.keys()):
            self.remove_timer(tid)
        for w in getattr(self, "_watchers", []):
            try:
                w.stop()
            except Exception:
                pass
        sil = getattr(self, "_single_instance_lock", None)
        if sil is not None:
            try:
                sil.release()
            except Exception:
                pass
        if self.auto_save_state:
            self.save_app_form_state_or()
        for cb in self._lifecycle_handlers.get("close", []):
            try:
                invoke_callback(cb, self, None)
            except Exception:
                pass

    def close(self) -> None:
        self._handle_close()
        if self._webview_window is not None:
            try:
                self._webview_window.destroy()
            except Exception:
                pass

    quit = close

    def show(self) -> None:
        import os
        import sys

        backend = os.environ.get("SIMPLEGUI_BACKEND", "").strip().lower()
        if backend == "browser":
            self.serve(open_browser=True, block=True)
            return

        try:
            import webview  # type: ignore
        except ImportError:
            if backend == "webview":
                raise
            print(
                "[py_simplegui] 'pywebview' is not installed in this Python environment; "
                "falling back to local browser-hosted mode (install with `pip install pywebview` for native desktop windows).",
                file=sys.stderr,
            )
            self.serve(open_browser=True, block=True)
            return

        if self.auto_save_state:
            self.restore_app_form_state()

        theme = get_theme(self.theme)
        bg = self.background_color or theme.get("background_color", "#161618")
        html_doc = self.generate_html(hosted_mode=False)

        self._closed_once = False
        self._ui_thread_id = threading.get_ident()
        wv_kwargs: dict[str, Any] = {
            "title": self.title,
            "html": html_doc,
            "js_api": self._bridge,
            "width": self.width,
            "height": self.height,
            "on_top": self.always_on_top,
            "fullscreen": self.fullscreen,
            "background_color": bg,
        }
        if hasattr(self, "_resizable"):
            wv_kwargs["resizable"] = bool(getattr(self, "_resizable"))
        if hasattr(self, "_min_size"):
            wv_kwargs["min_size"] = tuple(getattr(self, "_min_size"))
        if hasattr(self, "_frameless"):
            wv_kwargs["frameless"] = bool(getattr(self, "_frameless"))
        if hasattr(self, "_x") and getattr(self, "_x") is not None:
            wv_kwargs["x"] = int(getattr(self, "_x"))
        if hasattr(self, "_y") and getattr(self, "_y") is not None:
            wv_kwargs["y"] = int(getattr(self, "_y"))
        wv_win = webview.create_window(**wv_kwargs)
        self._webview_window = wv_win
        self.is_window_running = True
        try:
            wv_win.events.closed += self._handle_close
        except Exception:
            pass
        try:
            webview.start(debug=self.debug)
        finally:
            self._handle_close()

    run = show
