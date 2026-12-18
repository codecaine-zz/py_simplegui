"""File Manager window bounds validation, planning, atomic persistence, and API ops.

Strictly ported from `bun_rad_studio/src/features/filemanager/fmWindow.ts`.
"""
from __future__ import annotations

import json
import os
import secrets
from pathlib import Path
from typing import Any, Literal, Optional

from .fm_paths import FmError

WINDOW_FILE = "file_manager_window.json"
WINDOW_MODES: tuple[str, ...] = ("fill", "remember", "fullscreen")
WindowMode = Literal["fill", "remember", "fullscreen"]

MIN_WINDOW_WIDTH = 640
MIN_WINDOW_HEIGHT = 420
MAX_WINDOW_SIZE = 16384
MAX_WINDOW_COORD = 100000
DEFAULT_WINDOW_SIZE = {"width": 1280, "height": 820}
MIN_VISIBLE_WIDTH = 120
MIN_VISIBLE_HEIGHT = 60


def _clamp_int(val: Any, lo: int, hi: int) -> Optional[int]:
    if isinstance(val, bool) or not isinstance(val, (int, float)):
        return None
    if not (val == val and abs(val) != float("inf")):
        return None
    return int(round(min(hi, max(lo, float(val)))))


def sanitize_window_state(raw: Any) -> Optional[dict[str, Any]]:
    if not isinstance(raw, dict):
        return None
    x = _clamp_int(raw.get("x"), -MAX_WINDOW_COORD, MAX_WINDOW_COORD)
    y = _clamp_int(raw.get("y"), -MAX_WINDOW_COORD, MAX_WINDOW_COORD)
    width = _clamp_int(raw.get("width"), MIN_WINDOW_WIDTH, MAX_WINDOW_SIZE)
    height = _clamp_int(raw.get("height"), MIN_WINDOW_HEIGHT, MAX_WINDOW_SIZE)
    if x is None or y is None or width is None or height is None:
        return None
    raw_dpr = raw.get("dpr")
    if not isinstance(raw_dpr, bool) and isinstance(raw_dpr, (int, float)) and raw_dpr == raw_dpr:
        dpr = round(min(8.0, max(0.5, float(raw_dpr))) * 100) / 100
    else:
        dpr = 1.0
    sw = _clamp_int(raw.get("screenWidth"), 0, MAX_WINDOW_SIZE)
    sh = _clamp_int(raw.get("screenHeight"), 0, MAX_WINDOW_SIZE)
    return {
        "x": x,
        "y": y,
        "width": width,
        "height": height,
        "maximized": raw.get("maximized") is True,
        "fullscreen": raw.get("fullscreen") is True,
        "screenWidth": sw if sw is not None else 0,
        "screenHeight": sh if sh is not None else 0,
        "dpr": dpr,
    }


def sanitize_window_prefs(raw: Any) -> dict[str, Any]:
    r = raw if isinstance(raw, dict) else {}
    mode = r.get("mode") if r.get("mode") in WINDOW_MODES else "fill"
    out: dict[str, Any] = {
        "mode": mode,
        "state": sanitize_window_state(r.get("state")),
    }
    if r.get("alwaysOnTop") is True:
        out["alwaysOnTop"] = True
    return out


def is_window_mode(v: Any) -> bool:
    return isinstance(v, str) and v in WINDOW_MODES


def window_data_dir(home: Optional[str] = None, data_dir: Optional[str] = None) -> str:
    if data_dir:
        return os.path.abspath(data_dir)
    h = os.path.abspath(home or str(Path.home()))
    return os.path.join(h, ".bun_rad_studio")


def window_file(data_dir: str) -> str:
    return os.path.join(data_dir, WINDOW_FILE)


def read_window_prefs(data_dir: str) -> dict[str, Any]:
    try:
        raw = json.loads(Path(window_file(data_dir)).read_text("utf-8"))
        return sanitize_window_prefs(raw)
    except Exception:
        return {"mode": "fill", "state": None}


def write_window_prefs(data_dir: str, prefs: dict[str, Any]) -> dict[str, Any]:
    clean = sanitize_window_prefs(prefs)
    os.makedirs(data_dir, exist_ok=True)
    target = window_file(data_dir)
    tmp = f"{target}.{os.getpid()}.{secrets.token_hex(4)}.tmp"
    try:
        fd = os.open(tmp, os.O_WRONLY | os.O_CREAT | os.O_EXCL, 0o600)
        try:
            os.write(fd, json.dumps({"version": 1, **clean}, indent=2).encode("utf-8"))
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
    return clean


def reset_window_prefs(data_dir: str) -> dict[str, Any]:
    try:
        os.unlink(window_file(data_dir))
    except FileNotFoundError:
        pass
    return {"mode": "fill", "state": None}


def merge_normal_bounds(prev: Optional[dict[str, Any]], nxt: dict[str, Any]) -> dict[str, Any]:
    if prev and (nxt.get("maximized") or nxt.get("fullscreen")):
        return {
            **nxt,
            "x": prev["x"],
            "y": prev["y"],
            "width": prev["width"],
            "height": prev["height"],
        }
    return nxt


def reduce_report(prefs: dict[str, Any], raw: Any) -> dict[str, Any]:
    nothing = {"prefs": prefs, "save": False, "modeSwitched": False}
    state = sanitize_window_state(raw)
    if not state:
        return nothing
    if prefs.get("mode") == "fill" and state["maximized"] and not state["fullscreen"]:
        return nothing
    if prefs.get("mode") == "fullscreen" and state["fullscreen"]:
        return nothing
    merged = merge_normal_bounds(prefs.get("state"), state)
    mode_switched = prefs.get("mode") != "remember"
    if not mode_switched and prefs.get("state") == merged:
        return nothing
    return {
        "prefs": {**prefs, "mode": "remember", "state": merged},
        "save": True,
        "modeSwitched": mode_switched,
    }


def _intersection(a: dict[str, int], b: dict[str, int]) -> Optional[dict[str, int]]:
    x = max(a["x"], b["x"])
    y = max(a["y"], b["y"])
    right = min(a["x"] + a["width"], b["x"] + b["width"])
    bottom = min(a["y"] + a["height"], b["y"] + b["height"])
    if right > x and bottom > y:
        return {"x": x, "y": y, "width": right - x, "height": bottom - y}
    return None


def _centered_in(work: dict[str, int], width: int, height: int) -> dict[str, int]:
    w = min(width, work["width"])
    h = min(height, work["height"])
    return {
        "x": work["x"] + (work["width"] - w) // 2,
        "y": work["y"] + (work["height"] - h) // 2,
        "width": w,
        "height": h,
    }


def _usable_screens(screens: list[dict[str, Any]]) -> list[dict[str, Any]]:
    def _ok(r: Any) -> bool:
        if not isinstance(r, dict):
            return False
        for k in ("x", "y", "width", "height"):
            v = r.get(k)
            if isinstance(v, bool) or not isinstance(v, (int, float)) or v != v:
                return False
        return r["width"] >= 1 and r["height"] >= 1

    return [s for s in (screens or []) if _ok(s) and _ok(s.get("work"))]


def plan_window(
    prefs: dict[str, Any],
    screens: list[dict[str, Any]],
    defaults: Optional[dict[str, int]] = None,
) -> dict[str, Any]:
    defs = defaults or DEFAULT_WINDOW_SIZE
    dw = _clamp_int(defs.get("width"), MIN_WINDOW_WIDTH, MAX_WINDOW_SIZE) or DEFAULT_WINDOW_SIZE["width"]
    dh = _clamp_int(defs.get("height"), MIN_WINDOW_HEIGHT, MAX_WINDOW_SIZE) or DEFAULT_WINDOW_SIZE["height"]
    usable = _usable_screens(screens)
    primary = usable[0] if usable else None
    state = prefs.get("state") if prefs.get("mode") == "remember" else None

    if not state:
        mode = "fullscreen" if prefs.get("mode") == "fullscreen" else "maximize"
        if not primary:
            return {"mode": mode, "x": None, "y": None, "width": dw, "height": dh, "work": None, "reason": "no-screens"}
        r = _centered_in(primary["work"], dw, dh)
        return {"mode": mode, **r, "work": primary["work"], "reason": "default"}

    mode = "fullscreen" if state["fullscreen"] else ("maximize" if state["maximized"] else "normal")
    if not primary:
        return {
            "mode": mode,
            "x": None,
            "y": None,
            "width": state["width"],
            "height": state["height"],
            "work": None,
            "reason": "no-screens",
        }

    rect = {"x": state["x"], "y": state["y"], "width": state["width"], "height": state["height"]}
    best = None
    best_area = 0
    for s in usable:
        inter = _intersection(rect, s["work"]) or _intersection(rect, s)
        area = (
            inter["width"] * inter["height"]
            if inter
            and inter["width"] >= min(MIN_VISIBLE_WIDTH, rect["width"])
            and inter["height"] >= min(MIN_VISIBLE_HEIGHT, rect["height"])
            else 0
        )
        if area > best_area:
            best = s
            best_area = area

    if not best:
        r = _centered_in(primary["work"], state["width"], state["height"])
        return {"mode": mode, **r, "work": primary["work"], "reason": "offscreen"}

    work = best["work"]
    width = min(rect["width"], work["width"])
    height = min(rect["height"], work["height"])
    x = max(work["x"], min(work["x"] + work["width"] - width, rect["x"]))
    y = max(work["y"], min(work["y"] + work["height"] - height, rect["y"]))
    moved = x != rect["x"] or y != rect["y"] or width != rect["width"] or height != rect["height"]
    return {
        "mode": mode,
        "x": x,
        "y": y,
        "width": width,
        "height": height,
        "work": work,
        "reason": "adjusted" if moved else "saved",
    }


def _describe(prefs: dict[str, Any]) -> dict[str, Any]:
    return {**prefs, "saved": prefs.get("state") is not None}


def _op_window_get(ctx, _b: dict[str, Any]) -> dict[str, Any]:
    return _describe(read_window_prefs(ctx.data_dir))


def _op_window_set(ctx, b: dict[str, Any]) -> dict[str, Any]:
    has_mode = "mode" in b and b["mode"] is not None
    has_state = b.get("state") is not None
    if not has_mode and not has_state:
        raise FmError("BAD_REQUEST", "Choose how the window should open.")
    if has_mode and not is_window_mode(b["mode"]):
        raise FmError("BAD_REQUEST", "That isn't one of the window choices.")
    current = read_window_prefs(ctx.data_dir)
    state = current.get("state")
    if has_state:
        state = sanitize_window_state(b["state"])
        if not state:
            raise FmError("BAD_REQUEST", "That window size and position isn't valid.")
    mode = b["mode"] if has_mode else current["mode"]
    return _describe(write_window_prefs(ctx.data_dir, {**current, "mode": mode, "state": state}))


def _op_window_reset(ctx, _b: dict[str, Any]) -> dict[str, Any]:
    return _describe(reset_window_prefs(ctx.data_dir))


WINDOW_OPERATIONS = {
    "window/get": _op_window_get,
    "window/set": _op_window_set,
    "window/reset": _op_window_reset,
}
