"""DX Helpers (auto_form, undo/redo, shortcut help modal, health pill) and pure-Python RAD utilities."""

from __future__ import annotations

import copy
import datetime as _dt
import html as _html
import json
import threading
from typing import Any, Callable

from .controls import SimpleControlRef, invoke_callback

CRON_PRESETS: dict[str, str] = {
    "every_minute": "* * * * *",
    "hourly": "0 * * * *",
    "daily_midnight": "0 0 * * *",
    "weekdays_9am": "0 9 * * 1-5",
    "weekly_sunday": "0 0 * * 0",
    "monthly_first": "0 0 1 * *",
}

UNIT_PRESETS: dict[str, dict[str, float]] = {
    "length": {"m": 1.0, "km": 1000.0, "cm": 0.01, "mm": 0.001, "mi": 1609.344, "ft": 0.3048, "in": 0.0254},
    "mass": {"kg": 1.0, "g": 0.001, "mg": 1e-6, "lb": 0.45359237, "oz": 0.028349523125},
    "data": {"B": 1.0, "KB": 1024.0, "MB": 1024.0**2, "GB": 1024.0**3, "TB": 1024.0**4},
    "time": {"s": 1.0, "ms": 0.001, "min": 60.0, "h": 3600.0, "d": 86400.0},
}

AUTOFORM_PRESETS: dict[str, dict[str, Any]] = {
    "user_profile": {
        "full_name": {"type": "text", "label": "Full Name", "default": "Alex Mercer"},
        "email": {"type": "text", "label": "Email", "default": "alex@example.com"},
        "role": {"type": "select", "label": "Role", "options": ["Developer", "Designer", "Admin"], "default": "Developer"},
        "notifications": {"type": "bool", "label": "Email Alerts", "default": True},
    },
    "server_config": {
        "host": {"type": "text", "label": "Host", "default": "127.0.0.1"},
        "port": {"type": "number", "label": "Port", "default": 8080, "min": 1, "max": 65535},
        "tls": {"type": "bool", "label": "Enable TLS", "default": True},
    },
}

NODE_GRAPH_PRESETS: dict[str, dict[str, Any]] = {
    "etl_pipeline": {
        "nodes": [
            {"id": "src", "label": "SQLite Source", "status": "success"},
            {"id": "xfm", "label": "Transform & Validate", "status": "running"},
            {"id": "dst", "label": "Parquet Export", "status": "idle"},
        ],
        "edges": [{"from": "src", "to": "xfm"}, {"from": "xfm", "to": "dst"}],
    }
}


def convert_unit_value(value: float, from_unit: str, to_unit: str, category: str | None = None) -> float:
    """Convert numeric `value` between compatible units in `UNIT_PRESETS`."""
    categories = [UNIT_PRESETS[category]] if category and category in UNIT_PRESETS else list(UNIT_PRESETS.values())
    for table in categories:
        if from_unit in table and to_unit in table:
            base = float(value) * table[from_unit]
            return base / table[to_unit]
    raise ValueError(f"Incompatible or unknown units: {from_unit!r} -> {to_unit!r}")


def _eval_rule(row: dict[str, Any], rule: dict[str, Any]) -> bool:
    field = str(rule.get("field", ""))
    op = str(rule.get("op", "eq")).lower()
    target = rule.get("value")
    actual = row.get(field)
    if op in ("eq", "=", "=="):
        return actual == target
    if op in ("ne", "!=", "<>"):
        return actual != target
    if op in ("gt", ">"):
        return actual is not None and target is not None and actual > target
    if op in ("gte", ">="):
        return actual is not None and target is not None and actual >= target
    if op in ("lt", "<"):
        return actual is not None and target is not None and actual < target
    if op in ("lte", "<="):
        return actual is not None and target is not None and actual <= target
    if op == "contains":
        return str(target or "").lower() in str(actual or "").lower()
    if op == "in":
        return actual in (target or [])
    return False


def compile_query_predicate(query: dict[str, Any]) -> Callable[[dict[str, Any]], bool]:
    """Compile a declarative filter group `{combinator: 'and'|'or', rules: [...]}` into a Python predicate."""
    combinator = str(query.get("combinator", "and")).lower()
    rules = query.get("rules") or []

    def _pred(row: dict[str, Any]) -> bool:
        if not rules:
            return True
        results = [
            compile_query_predicate(r)(row) if "rules" in r else _eval_rule(row, r)
            for r in rules
        ]
        return any(results) if combinator == "or" else all(results)

    return _pred


def compile_query_sql(query: dict[str, Any], dialect: str = "sqlite", _params: list[Any] | None = None) -> dict[str, Any]:
    """Compile a query group into parameterized SQL `{sql, params}`."""
    combinator = "OR" if str(query.get("combinator", "and")).lower() == "or" else "AND"
    rules = query.get("rules") or []
    params: list[Any] = _params if _params is not None else []
    clauses: list[str] = []

    def _placeholder(idx: int) -> str:
        if dialect.lower() in ("postgres", "postgresql"):
            return f"${idx}"
        return "?"

    for r in rules:
        if "rules" in r:
            sub = compile_query_sql(r, dialect=dialect, _params=params)
            if sub["sql"]:
                clauses.append(f"({sub['sql']})")
            continue
        field = "".join(ch for ch in str(r.get("field", "col")) if ch.isalnum() or ch == "_") or "col"
        op = str(r.get("op", "eq")).lower()
        val = r.get("value")
        if op == "in" and isinstance(val, (list, tuple)) and val:
            phs = []
            for item in val:
                params.append(item)
                phs.append(_placeholder(len(params)))
            clauses.append(f"{field} IN ({', '.join(phs)})")
            continue
        p_idx = len(params) + 1
        ph = _placeholder(p_idx)
        if op in ("eq", "=", "=="):
            clauses.append(f"{field} = {ph}")
            params.append(val)
        elif op in ("ne", "!=", "<>"):
            clauses.append(f"{field} != {ph}")
            params.append(val)
        elif op in ("gt", ">"):
            clauses.append(f"{field} > {ph}")
            params.append(val)
        elif op in ("gte", ">="):
            clauses.append(f"{field} >= {ph}")
            params.append(val)
        elif op in ("lt", "<"):
            clauses.append(f"{field} < {ph}")
            params.append(val)
        elif op in ("lte", "<="):
            clauses.append(f"{field} <= {ph}")
            params.append(val)
        elif op == "contains":
            clauses.append(f"{field} LIKE {ph}")
            params.append(f"%{val}%")

    return {"sql": f" {combinator} ".join(clauses), "params": params}


def describe_cron(expr: str) -> str:
    """Return a readable English description for a standard 5-field cron expression."""
    clean = " ".join(str(expr or "").strip().split())
    if clean == "* * * * *":
        return "Every minute"
    if clean == "0 * * * *":
        return "Every hour at minute 0"
    if clean == "0 0 * * *":
        return "Every day at 00:00"
    if clean == "0 9 * * 1-5":
        return "Weekdays at 09:00"
    if clean == "0 0 * * 0":
        return "Every Sunday at 00:00"
    if clean == "0 0 1 * *":
        return "Monthly on day 1 at 00:00"
    parts = clean.split(" ")
    if len(parts) != 5:
        return f"Custom schedule ({clean})"
    minute, hour, dom, month, dow = parts
    if minute.startswith("*/") and hour == "*" and dom == "*" and month == "*" and dow == "*":
        return f"Every {minute[2:]} minutes"
    return f"At minute {minute}, hour {hour}, day {dom}, month {month}, weekday {dow}"


def _cron_field_matches(field_expr: str, value: int, min_v: int, max_v: int) -> bool:
    for part in field_expr.split(","):
        part = part.strip()
        if not part:
            continue
        if part == "*":
            return True
        if "/" in part:
            base, step_s = part.split("/", 1)
            step = max(1, int(step_s))
            if base == "*":
                start, end = min_v, max_v
            elif "-" in base:
                lo_s, hi_s = base.split("-", 1)
                start, end = int(lo_s), int(hi_s)
            else:
                start, end = int(base), max_v
            if start <= value <= end and (value - start) % step == 0:
                return True
        elif "-" in part:
            lo, hi = (int(x) for x in part.split("-", 1))
            if lo <= value <= hi:
                return True
        elif int(part) == value:
            return True
    return False


def get_next_cron_runs(expr: str, count: int = 5, start_from: _dt.datetime | None = None) -> list[str]:
    """Compute the next `count` ISO timestamps matching a 5-field cron expression."""
    parts = " ".join(str(expr or "").strip().split()).split(" ")
    if len(parts) != 5:
        raise ValueError(f"Expected 5-field cron expression, got {expr!r}")
    m_f, h_f, dom_f, mon_f, dow_f = parts
    cur = (start_from or _dt.datetime.now()).replace(second=0, microsecond=0) + _dt.timedelta(minutes=1)
    out: list[str] = []
    limit_dt = cur + _dt.timedelta(days=366 * 4)
    try:
        while len(out) < count and cur < limit_dt:
            if not _cron_field_matches(mon_f, cur.month, 1, 12):
                # Jump to first day of next month
                nxt_mon = cur.month + 1
                nxt_year = cur.year + (1 if nxt_mon > 12 else 0)
                nxt_mon = 1 if nxt_mon > 12 else nxt_mon
                cur = cur.replace(year=nxt_year, month=nxt_mon, day=1, hour=0, minute=0)
                continue
            py_dow = (cur.weekday() + 1) % 7  # 0 = Sunday
            if not (_cron_field_matches(dom_f, cur.day, 1, 31) and _cron_field_matches(dow_f, py_dow, 0, 6)):
                cur = (cur + _dt.timedelta(days=1)).replace(hour=0, minute=0)
                continue
            if not _cron_field_matches(h_f, cur.hour, 0, 23):
                cur = (cur + _dt.timedelta(hours=1)).replace(minute=0)
                continue
            if _cron_field_matches(m_f, cur.minute, 0, 59):
                out.append(cur.isoformat(timespec="minutes"))
            cur += _dt.timedelta(minutes=1)
    except ValueError as exc:
        raise ValueError(f"Invalid cron expression {expr!r}: {exc}") from exc
    return out


def encode_qr_matrix(text: str, size: int = 21) -> list[list[int]]:
    """Generate a deterministic finder-patterned 2D QR-style binary matrix for `text`."""
    n = max(21, int(size))
    grid = [[0] * n for _ in range(n)]

    def _finder(r0: int, c0: int) -> None:
        for r in range(7):
            for c in range(7):
                on = r in (0, 6) or c in (0, 6) or (2 <= r <= 4 and 2 <= c <= 4)
                grid[r0 + r][c0 + c] = 1 if on else 0

    _finder(0, 0)
    _finder(0, n - 7)
    _finder(n - 7, 0)
    data = str(text or "").encode("utf-8") or b"py_simplegui"
    acc = 0x811C9DC5
    for b in data:
        acc = ((acc ^ b) * 0x01000193) & 0xFFFFFFFF
    bit_idx = 0
    for r in range(n):
        for c in range(n):
            in_tl = r < 8 and c < 8
            in_tr = r < 8 and c >= n - 8
            in_bl = r >= n - 8 and c < 8
            if in_tl or in_tr or in_bl:
                continue
            if r == 6 or c == 6:
                grid[r][c] = 1 if (r + c) % 2 == 0 else 0
                continue
            byte_val = data[bit_idx % len(data)]
            mask = ((acc >> (bit_idx % 24)) ^ byte_val ^ (r * 3 + c * 5)) & 1
            grid[r][c] = mask
            bit_idx += 1
    return grid


def encode_qr_svg(text: str, pixel_size: int = 140) -> str:
    """Render an inline SVG QR-style matrix for `text`."""
    px = max(16, int(pixel_size))
    mat = encode_qr_matrix(text)
    n = len(mat)
    rects = []
    for r, row in enumerate(mat):
        for c, bit in enumerate(row):
            if bit:
                rects.append(f'<rect x="{c}" y="{r}" width="1" height="1" fill="currentColor"/>')
    return (
        f'<svg xmlns="http://www.w3.org/2000/svg" width="{px}" height="{px}" '
        f'viewBox="-2 -2 {n + 4} {n + 4}" role="img" aria-label="QR code for {_html.escape(text, quote=True)}" '
        f'style="background:#ffffff;color:#0f172a;border-radius:8px;">{"".join(rects)}</svg>'
    )


def build_auto_form(
    win: Any,
    schema: dict[str, dict[str, Any]],
    on_submit: Callable[[Any, dict[str, Any]], Any] | None = None,
    submit_label: str = "Submit",
    card_title: str | None = None,
) -> dict[str, SimpleControlRef]:
    """Generate a full labeled form and submit/reset actions from a declarative schema dict."""
    refs: dict[str, SimpleControlRef] = {}
    if card_title:
        win.begin_card(card_title)
    for key, cfg in schema.items():
        ftype = str(cfg.get("type", "text")).lower()
        label = str(cfg.get("label") or key.replace("_", " ").title())
        default = cfg.get("default", "")
        if ftype in ("bool", "boolean", "switch"):
            ref = win.add_form_switch(f"{label}:", key, cfg.get("switch_label", "Enabled"), bool(default))
        elif ftype in ("select", "dropdown"):
            ref = win.add_form_dropdown(f"{label}:", key, cfg.get("options", []), default)
        elif ftype in ("number", "int", "float"):
            ref = win.add_form_number(f"{label}:", key, default or 0)
        elif ftype == "textarea":
            ref = win.add_form_textarea(f"{label}:", key, str(default))
        elif ftype == "password":
            ref = win.add_form_password(f"{label}:", key, str(default))
        elif ftype == "slider":
            slider_val = default if (default is not None and default != "") else 50
            ref = win.add_form_slider(f"{label}:", key, slider_val, cfg.get("min", 0), cfg.get("max", 100))
        else:
            ref = win.add_form_field(f"{label}:", key, str(default))
        refs[key] = ref

    if on_submit is not None:
        win.begin_row()
        refs["_submit"] = win.add_button(
            submit_label,
            lambda w: invoke_callback(on_submit, w, {k: w.get_value(k) for k in schema.keys()}),
        )
        win.end_row()
    if card_title:
        win.end_card()
    return refs


class UndoRedoController:
    """Snapshot-based undo/redo controller attached via `win.enable_undo_redo()`."""

    def __init__(self, win: Any, max_history: int = 50) -> None:
        self._win = win
        self._max = max(5, int(max_history))
        self._undo_stack: list[dict[str, Any]] = [copy.deepcopy(win.get_form_values())]
        self._redo_stack: list[dict[str, Any]] = []
        self._replaying = False

    def capture(self) -> None:
        if self._replaying:
            return
        snap = copy.deepcopy(self._win.get_form_values())
        if self._undo_stack and self._undo_stack[-1] == snap:
            return
        self._undo_stack.append(snap)
        if len(self._undo_stack) > self._max:
            self._undo_stack.pop(0)
        self._redo_stack.clear()

    def can_undo(self) -> bool:
        return len(self._undo_stack) > 1

    def can_redo(self) -> bool:
        return len(self._redo_stack) > 0

    def undo(self) -> bool:
        if not self.can_undo():
            return False
        cur = self._undo_stack.pop()
        self._redo_stack.append(cur)
        prev = self._undo_stack[-1]
        self._replaying = True
        try:
            self._win.set_all(prev)
        finally:
            self._replaying = False
        return True

    def redo(self) -> bool:
        if not self.can_redo():
            return False
        nxt = self._redo_stack.pop()
        self._undo_stack.append(nxt)
        self._replaying = True
        try:
            self._win.set_all(nxt)
        finally:
            self._replaying = False
        return True


def enable_undo_redo(win: Any, max_history: int = 50) -> UndoRedoController:
    ctrl = UndoRedoController(win, max_history=max_history)
    win._undo_controller = ctrl
    win.on_shortcut("ctrl+z", lambda w: ctrl.undo())
    win.on_shortcut("meta+z", lambda w: ctrl.undo())
    win.on_shortcut("ctrl+shift+z", lambda w: ctrl.redo())
    win.on_shortcut("meta+shift+z", lambda w: ctrl.redo())
    return ctrl


def add_shortcut_help_modal(win: Any, button_text: str = "⌨️ Shortcuts") -> SimpleControlRef:
    def _open_help(w: Any) -> None:
        shortcuts = [
            k[len("shortcut_"):]
            for k in w._event_handlers.keys()
            if k.startswith("shortcut_")
        ]
        rows = "".join(
            f"<li><code>{_html.escape(s)}</code></li>"
            for s in (shortcuts or ["ctrl+z (Undo)", "ctrl+shift+z (Redo)"])
        )
        w.fire({"title": "Keyboard Shortcuts", "html": f"<ul>{rows}</ul>", "icon": "info"})

    return win.add_button(button_text, _open_help)


def add_health_pill(
    win: Any,
    control_id: str,
    check_fn: Callable[[], bool | tuple[bool, str]],
    interval_ms: int = 5000,
) -> SimpleControlRef:
    ref = win.add_badge("● Checking...", "info").id(control_id)

    def _tick(w: Any) -> None:
        try:
            res = check_fn()
            ok, msg = res if isinstance(res, tuple) else (bool(res), "Healthy" if res else "Offline")
            w.set_text(control_id, f"● {msg}")
        except Exception as exc:
            w.set_text(control_id, f"● Error: {exc}")

    _tick(win)
    win.add_timer(interval_ms, _tick, id=f"{control_id}_timer")
    return ref


attach_undo_redo = enable_undo_redo
attach_shortcut_help_modal = add_shortcut_help_modal
attach_health_pill = add_health_pill
