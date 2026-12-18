"""Pure-Python jq-style JSON query evaluator for `json_cli`, `jq_cli`, and `devtools_cli`."""

from __future__ import annotations

import csv
import io
import json
import re
from typing import Any


def _split_pipes(expr: str) -> list[str]:
    parts: list[str] = []
    cur: list[str] = []
    in_str: str | None = None
    depth = 0
    i = 0
    while i < len(expr):
        ch = expr[i]
        if in_str:
            cur.append(ch)
            if ch == "\\" and i + 1 < len(expr):
                i += 1
                cur.append(expr[i])
            elif ch == in_str:
                in_str = None
        else:
            if ch in ('"', "'"):
                in_str = ch
                cur.append(ch)
            elif ch in "([{":
                depth += 1
                cur.append(ch)
            elif ch in ")]}":
                depth = max(0, depth - 1)
                cur.append(ch)
            elif ch == "|" and depth == 0:
                parts.append("".join(cur).strip())
                cur = []
            else:
                cur.append(ch)
        i += 1
    tail = "".join(cur).strip()
    if tail:
        parts.append(tail)
    return parts


def _eval_path(val: Any, stage: str) -> Any:
    if stage == ".":
        return val
    cur = val
    rest = stage[1:] if stage.startswith(".") else stage
    if not rest:
        return cur
    tokens = re.findall(r'\[\s*([^\]]*)\s*\]|\.?([A-Za-z0-9_$-]+)|\.?"([^"]+)"', rest)
    for bracket, ident, quoted in tokens:
        if bracket != "" or (bracket == "" and ident == "" and quoted == ""):
            b = bracket.strip()
            if b == "":
                if isinstance(cur, list):
                    return cur
                if isinstance(cur, dict):
                    return list(cur.values())
                return []
            if ":" in b:
                s_start, s_end = b.split(":", 1)
                start = int(s_start) if s_start.strip() else None
                end = int(s_end) if s_end.strip() else None
                if isinstance(cur, (list, str)):
                    cur = cur[start:end]
                else:
                    return None
            else:
                key_or_idx = b.strip()
                if (key_or_idx.startswith('"') and key_or_idx.endswith('"')) or (
                    key_or_idx.startswith("'") and key_or_idx.endswith("'")
                ):
                    key = key_or_idx[1:-1]
                    cur = cur.get(key) if isinstance(cur, dict) else None
                else:
                    idx = int(key_or_idx)
                    if isinstance(cur, (list, tuple, str)) and -len(cur) <= idx < len(cur):
                        cur = cur[idx]
                    else:
                        return None
        else:
            key = quoted or ident
            if isinstance(cur, dict):
                cur = cur.get(key)
            else:
                return None
    return cur


def _jq_type(val: Any) -> str:
    if val is None:
        return "null"
    if isinstance(val, bool):
        return "boolean"
    if isinstance(val, (int, float)):
        return "number"
    if isinstance(val, str):
        return "string"
    if isinstance(val, list):
        return "array"
    if isinstance(val, dict):
        return "object"
    return type(val).__name__


def _eval_predicate(item: Any, cond: str) -> bool:
    cond = cond.strip()
    for op in ("==", "!=", ">=", "<=", ">", "<"):
        if op in cond:
            lhs_s, rhs_s = [p.strip() for p in cond.split(op, 1)]
            lhs = evaluate_json_query(item, lhs_s) if lhs_s.startswith(".") else _parse_literal(lhs_s)
            rhs = evaluate_json_query(item, rhs_s) if rhs_s.startswith(".") else _parse_literal(rhs_s)
            if op == "==":
                return lhs == rhs
            if op == "!=":
                return lhs != rhs
            try:
                if op == ">=":
                    return lhs >= rhs
                if op == "<=":
                    return lhs <= rhs
                if op == ">":
                    return lhs > rhs
                if op == "<":
                    return lhs < rhs
            except TypeError:
                return False
    val = evaluate_json_query(item, cond) if cond.startswith(".") else _parse_literal(cond)
    return bool(val)


def _parse_literal(s: str) -> Any:
    s = s.strip()
    if s in ("null", "None"):
        return None
    if s == "true":
        return True
    if s == "false":
        return False
    if (s.startswith('"') and s.endswith('"')) or (s.startswith("'") and s.endswith("'")):
        return s[1:-1]
    try:
        return int(s)
    except ValueError:
        try:
            return float(s)
        except ValueError:
            return s


def _eval_stage(val: Any, stage: str, depth: int = 0) -> Any:
    if depth > 32:
        raise ValueError("JSON query recursion depth limit exceeded")
    st = stage.strip()
    if not st or st == ".":
        return val
    if st == "keys":
        if isinstance(val, dict):
            return sorted(val.keys())
        if isinstance(val, list):
            return list(range(len(val)))
        return []
    if st == "keys_unsorted":
        return list(val.keys()) if isinstance(val, dict) else []
    if st == "values":
        return list(val.values()) if isinstance(val, dict) else val
    if st == "length":
        return len(val) if isinstance(val, (dict, list, str)) else 0
    if st == "type":
        return _jq_type(val)
    if st == "sort":
        return sorted(val) if isinstance(val, list) else val
    if st == "reverse":
        return list(reversed(val)) if isinstance(val, list) else (val[::-1] if isinstance(val, str) else val)
    if st == "unique":
        if not isinstance(val, list):
            return val
        out: list[Any] = []
        for item in val:
            if item not in out:
                out.append(item)
        return out
    if st == "first":
        return val[0] if isinstance(val, list) and val else None
    if st == "last":
        return val[-1] if isinstance(val, list) and val else None
    if st == "@json":
        return json.dumps(val)
    if st in ("@csv", "@tsv"):
        delim = "," if st == "@csv" else "\t"
        buf = io.StringIO()
        writer = csv.writer(buf, delimiter=delim, lineterminator="")
        if isinstance(val, list):
            writer.writerow(val)
        else:
            writer.writerow([val])
        return buf.getvalue()
    if st.startswith("map(") and st.endswith(")"):
        inner = st[4:-1].strip()
        if isinstance(val, list):
            return [evaluate_json_query(item, inner, _depth=depth + 1) for item in val]
        return val
    if st.startswith("select(") and st.endswith(")"):
        inner = st[7:-1].strip()
        if isinstance(val, list):
            return [item for item in val if _eval_predicate(item, inner)]
        return val if _eval_predicate(val, inner) else None
    if st.startswith("."):
        if "[]" in st:
            prefix, suffix = st.split("[]", 1)
            base = _eval_path(val, prefix or ".")
            if isinstance(base, list):
                if not suffix:
                    return base
                sub_q = suffix if suffix.startswith(".") else f".{suffix}"
                return [_eval_path(item, sub_q) for item in base]
            return []
        return _eval_path(val, st)
    return _parse_literal(st)


def evaluate_json_query(data: Any, query: str, *, _depth: int = 0) -> Any:
    if _depth > 32:
        raise ValueError("JSON query recursion depth limit exceeded")
    q = (query or ".").strip()
    if len(q) > 4096:
        raise ValueError("JSON query exceeds maximum length")
    if not q or q == ".":
        return data
    cur = data
    for stage in _split_pipes(q):
        cur = _eval_stage(cur, stage, depth=_depth + 1)
    return cur


evaluateBunJsonQuery = evaluate_json_query
