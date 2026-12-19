"""Strings, text, regex, templates, colors, HTML, XML & diff RAD modules (100% stdlib)."""

from __future__ import annotations

import colorsys
import difflib
import html as _html
import html.parser
import json
import math
import random
import re
import shlex
import string
import textwrap
import unicodedata
import xml.dom.minidom
import xml.etree.ElementTree as ET
import xml.sax.saxutils
from typing import Any, Callable, Sequence

from ._ns import _RadModule

_ANSI_RE = re.compile(r"\x1b\[[0-9;?]*[ -/]*[@-~]|\x1b\][^\x07\x1b]*(?:\x07|\x1b\\)")


# ===========================================================================
# 1. strutils
# ===========================================================================


def _str_words(text: str) -> list[str]:
    s = re.sub(r"([a-z0-9])([A-Z])", r"\1 \2", str(text))
    return [w for w in re.findall(r"[A-Za-z0-9]+", s) if w]


def _str_slugify(text: str) -> str:
    s = unicodedata.normalize("NFKD", str(text)).encode("ascii", "ignore").decode("ascii")
    s = re.sub(r"[^a-zA-Z0-9\s-]", "", s).lower().strip()
    return re.sub(r"[\s_-]+", "-", s).strip("-")


def _str_mask(text: str, visible_start: int = 1, visible_end: int = 1, mask_char: str = "*") -> str:
    s = str(text)
    if len(s) <= visible_start + visible_end:
        return mask_char * len(s)
    return s[:visible_start] + (mask_char * (len(s) - visible_start - visible_end)) + (s[-visible_end:] if visible_end else "")


def _str_mask_email(addr: str) -> str:
    s = str(addr)
    if "@" not in s:
        return _str_mask(s)
    local, domain = s.split("@", 1)
    return f"{_str_mask(local, 1, 0)}@{domain}"


def _str_mask_phone(phone: str) -> str:
    digits = re.sub(r"\D", "", str(phone))
    return f"***-***-{digits[-4:]}" if len(digits) >= 4 else "***"


def _str_mask_card(card: str) -> str:
    digits = re.sub(r"\D", "", str(card))
    return f"****-****-****-{digits[-4:]}" if len(digits) >= 4 else "****"


def _levenshtein(a: str, b: str) -> int:
    if a == b:
        return 0
    if not a:
        return len(b)
    if not b:
        return len(a)
    prev = list(range(len(b) + 1))
    for i, ca in enumerate(a, start=1):
        curr = [i]
        for j, cb in enumerate(b, start=1):
            curr.append(min(curr[-1] + 1, prev[j] + 1, prev[j - 1] + (0 if ca == cb else 1)))
        prev = curr
    return prev[-1]


def _similarity(a: str, b: str) -> float:
    return difflib.SequenceMatcher(None, str(a), str(b)).ratio()


def _fuzzy_score(query: str, target: str) -> int:
    q, t = str(query).lower(), str(target).lower()
    if not q:
        return 1
    if q in t:
        return 100 - t.index(q)
    qi = 0
    score = 0
    streak = 0
    for ch in t:
        if qi < len(q) and ch == q[qi]:
            qi += 1
            streak += 1
            score += 5 + streak * 2
        else:
            streak = 0
    return score if qi == len(q) else 0


def _truncate_middle(text: str, max_len: int = 40, sep: str = "...") -> str:
    s = str(text)
    if len(s) <= max_len:
        return s
    keep = max(0, max_len - len(sep))
    left = (keep + 1) // 2
    right = keep // 2
    return s[:left] + sep + (s[-right:] if right else "")


def _ordinal(n: int) -> str:
    k = int(n)
    if 10 <= (k % 100) <= 20:
        suf = "th"
    else:
        suf = {1: "st", 2: "nd", 3: "rd"}.get(k % 10, "th")
    return f"{k}{suf}"


strutils = _RadModule(
    "strutils",
    {
        "words": _str_words,
        "slugify": _str_slugify,
        "to_snake_case": lambda s: "_".join(w.lower() for w in _str_words(s)),
        "to_kebab_case": lambda s: "-".join(w.lower() for w in _str_words(s)),
        "to_constant_case": lambda s: "_".join(w.upper() for w in _str_words(s)),
        "to_dot_case": lambda s: ".".join(w.lower() for w in _str_words(s)),
        "to_camel_case": lambda s: (lambda ws: ws[0].lower() + "".join(w.capitalize() for w in ws[1:]) if ws else "")(_str_words(s)),
        "to_pascal_case": lambda s: "".join(w.capitalize() for w in _str_words(s)),
        "to_title_case": lambda s: str(s).title(),
        "to_sentence_case": lambda s: (str(s)[:1].upper() + str(s)[1:].lower()) if s else "",
        "capitalize": lambda s: str(s)[:1].upper() + str(s)[1:] if s else "",
        "uncapitalize": lambda s: str(s)[:1].lower() + str(s)[1:] if s else "",
        "mask_string": _str_mask,
        "mask_email": _str_mask_email,
        "mask_phone": _str_mask_phone,
        "mask_credit_card": _str_mask_card,
        "levenshtein_distance": _levenshtein,
        "similarity": _similarity,
        "closest_match": lambda target, candidates: (difflib.get_close_matches(target, list(candidates), n=1, cutoff=0.3) or [None])[0],
        "fuzzy_score": _fuzzy_score,
        "fuzzy_search": lambda query, items: [it for _, it in sorted((( _fuzzy_score(query, str(x)), x) for x in items), key=lambda p: -p[0]) if _fuzzy_score(query, str(it)) > 0] if False else [x for sc, x in sorted(((_fuzzy_score(query, str(x)), x) for x in items), key=lambda p: -p[0]) if sc > 0],
        "truncate": lambda s, max_len=80, suffix="...": str(s) if len(str(s)) <= max_len else str(s)[: max(0, max_len - len(suffix))] + suffix,
        "truncate_words": lambda s, max_words=10, suffix="...": (lambda ws: " ".join(ws) if len(ws) <= max_words else " ".join(ws[:max_words]) + suffix)(str(s).split()),
        "truncate_middle": _truncate_middle,
        "pad_center": lambda s, width, ch=" ": str(s).center(int(width), (ch or " ")[0]),
        "word_wrap": lambda s, width=80: "\n".join(textwrap.fill(ln, width=max(1, int(width))) for ln in str(s).splitlines()),
        "dedent": textwrap.dedent,
        "indent": lambda s, prefix="  ": textwrap.indent(str(s), prefix),
        "normalize_whitespace": lambda s: re.sub(r"\s+", " ", str(s)).strip(),
        "is_blank": lambda s: not str(s or "").strip(),
        "split_lines": lambda s: str(s).splitlines(),
        "count_occurrences": lambda s, sub: str(s).count(str(sub)),
        "ensure_prefix": lambda s, p: s if s.startswith(p) else f"{p}{s}",
        "ensure_suffix": lambda s, suf: s if s.endswith(suf) else f"{s}{suf}",
        "remove_prefix": lambda s, p: str(s).removeprefix(p),
        "remove_suffix": lambda s, suf: str(s).removesuffix(suf),
        "graphemes": lambda s: list(str(s)),
        "reverse": lambda s: str(s)[::-1],
        "display_width": lambda s: len(_ANSI_RE.sub("", str(s))),
        "pluralize": lambda word, count: word if count == 1 else (word[:-1] + "ies" if word.endswith("y") else f"{word}s"),
        "ordinal": _ordinal,
        "initials": lambda s: "".join(w[0].upper() for w in str(s).split() if w),
        "random_string": lambda n=16, chars=string.ascii_letters + string.digits: "".join(random.choice(chars) for _ in range(int(n))),
        "random_alphanumeric": lambda n=16: "".join(random.choice(string.ascii_letters + string.digits) for _ in range(int(n))),
        "strip_ansi": lambda s: _ANSI_RE.sub("", str(s)),
    },
    category="Strings & Formats",
    description="Case conversions, slugify, privacy masking, Levenshtein, fuzzy search, wrapping & ANSI strip.",
    stdlib_modules=("re", "unicodedata", "difflib", "textwrap", "string"),
)


# ===========================================================================
# 2. textutils (Python Stdlib Bible: unicodedata, difflib, textwrap, shlex)
# ===========================================================================

textutils = _RadModule(
    "textutils",
    {
        "normalize_unicode": lambda s, form="NFC": unicodedata.normalize(form, str(s)),
        "strip_accents": lambda s: "".join(c for c in unicodedata.normalize("NFKD", str(s)) if not unicodedata.combining(c)),
        "char_name": lambda ch, default="": unicodedata.name(str(ch)[0], default) if ch else default,
        "close_matches": lambda word, possibilities, n=3, cutoff=0.6: difflib.get_close_matches(word, list(possibilities), n=n, cutoff=cutoff),
        "similarity_ratio": _similarity,
        "shorten": lambda s, width=60, placeholder="...": textwrap.shorten(str(s), width=width, placeholder=placeholder),
        "shell_split": shlex.split,
        "shell_join": lambda args: shlex.join(str(a) for a in args),
    },
    category="Text Processing Services",
    description="Python Stdlib Bible `unicodedata`, `difflib`, `textwrap` & `shlex` helpers.",
    stdlib_modules=("unicodedata", "difflib", "textwrap", "shlex"),
)


# ===========================================================================
# 3. regexutils
# ===========================================================================

COMMON_PATTERNS: dict[str, str] = {
    "email": r"^[^\s@]+@[^\s@]+\.[^\s@]+$",
    "url": r"^https?://[^\s/$.?#].[^\s]*$",
    "ipv4": r"^(?:\d{1,3}\.){3}\d{1,3}$",
    "uuid": r"^[0-9a-fA-F]{8}-[0-9a-fA-F]{4}-[0-9a-fA-F]{4}-[0-9a-fA-F]{4}-[0-9a-fA-F]{12}$",
    "hex": r"^[0-9a-fA-F]+$",
    "slug": r"^[a-z0-9]+(?:-[a-z0-9]+)*$",
    "semver": r"^v?\d+\.\d+\.\d+(?:-[0-9A-Za-z.-]+)?(?:\+[0-9A-Za-z.-]+)?$",
}


def _try_regex(pattern: str, flags: int = 0) -> re.Pattern[str] | None:
    try:
        return re.compile(pattern, flags)
    except re.error:
        return None


regexutils = _RadModule(
    "regexutils",
    {
        "common_patterns": COMMON_PATTERNS,
        "escape_reg_exp": re.escape,
        "literal": re.escape,
        "is_valid_regex": lambda p: _try_regex(p) is not None,
        "try_regex": _try_regex,
        "is_match": lambda p, text, flags=0: re.search(p, str(text), flags) is not None,
        "matches_pattern": lambda text, name: re.match(COMMON_PATTERNS[name], str(text)) is not None if name in COMMON_PATTERNS else False,
        "find_first": lambda p, text, flags=0: m.group(0) if (m := re.search(p, str(text), flags)) else None,
        "find_all": lambda p, text, flags=0: re.findall(p, str(text), flags),
        "match_first": lambda p, text, flags=0: m.group(0) if (m := re.search(p, str(text), flags)) else None,
        "match_all": lambda p, text, flags=0: [m.group(0) for m in re.finditer(p, str(text), flags)],
        "count_matches": lambda p, text, flags=0: sum(1 for _ in re.finditer(p, str(text), flags)),
        "replace": lambda p, repl, text, flags=0: re.sub(p, repl, str(text), flags=flags),
        "replace_first": lambda p, repl, text, flags=0: re.sub(p, repl, str(text), count=1, flags=flags),
        "split": lambda p, text, flags=0: re.split(p, str(text), flags=flags),
        "find_named_groups": lambda p, text, flags=0: m.groupdict() if (m := re.search(p, str(text), flags)) else {},
        "extract_groups": lambda p, text, flags=0: list(m.groups()) if (m := re.search(p, str(text), flags)) else [],
        "any_of": lambda patterns: "(?:" + "|".join(patterns) + ")",
    },
    category="Strings & Formats",
    description="Regex compilation, common patterns, named groups, matching & safe splitting.",
    stdlib_modules=("re",),
)


# ===========================================================================
# 4. templateutils
# ===========================================================================

_TPL_RE = re.compile(r"\{\{\s*([A-Za-z0-9_.-]+)(?:\s*\|\s*([^}]+))?\s*\}\}")

BUILTIN_FILTERS: dict[str, Callable[..., Any]] = {
    "upper": lambda v, *_: str(v).upper(),
    "lower": lambda v, *_: str(v).lower(),
    "title": lambda v, *_: str(v).title(),
    "trim": lambda v, *_: str(v).strip(),
    "slug": lambda v, *_: _str_slugify(str(v)),
    "json": lambda v, *_: json.dumps(v, default=str),
    "escape": lambda v, *_: _html.escape(str(v), quote=True),
    "default": lambda v, d="": d if (v is None or v == "") else v,
}


def _render_template(template: str, ctx: dict[str, Any], filters: dict[str, Callable[..., Any]] | None = None) -> str:
    flt = {**BUILTIN_FILTERS, **(filters or {})}

    def _lookup(path: str) -> Any:
        curr: Any = ctx
        for part in path.split("."):
            if isinstance(curr, dict) and part in curr:
                curr = curr[part]
            else:
                return ""
        return curr

    def _repl(m: re.Match[str]) -> str:
        key = m.group(1)
        pipe_str = m.group(2)
        val: Any = _lookup(key)
        if pipe_str:
            for stage in pipe_str.split("|"):
                st = stage.strip()
                if ":" in st:
                    fname, arg = st.split(":", 1)
                    fname = fname.strip()
                    arg = arg.strip().strip('"').strip("'")
                    if fname in flt:
                        val = flt[fname](val, arg)
                else:
                    if st in flt:
                        val = flt[st](val)
                    elif st and (val is None or val == ""):
                        val = st.strip('"').strip("'")
        return "" if val is None else str(val)

    return _TPL_RE.sub(_repl, str(template))


def _render_markdown_ansi(md: str) -> str:
    out: list[str] = []
    for line in str(md).splitlines():
        if line.startswith("# "):
            out.append(f"\x1b[1;35m{line[2:].upper()}\x1b[0m")
        elif line.startswith("## "):
            out.append(f"\x1b[1;36m{line[3:]}\x1b[0m")
        elif re.match(r"^\s*[-*]\s+", line):
            item = re.sub(r"^\s*[-*]\s+", "", line)
            out.append(f"  \x1b[36m•\x1b[0m {re.sub(r'`([^`]+)`', lambda m: f'\x1b[36m{m.group(1)}\x1b[0m', item)}")
        else:
            out.append(re.sub(r"\*\*([^*]+)\*\*", lambda m: f"\x1b[1m{m.group(1)}\x1b[0m", line))
    return "\n".join(out)


templateutils = _RadModule(
    "templateutils",
    {
        "builtin_filters": BUILTIN_FILTERS,
        "compile_template": lambda tpl: (lambda ctx: _render_template(tpl, ctx)),
        "render_template": _render_template,
        "template_variables": lambda tpl: list(dict.fromkeys(m.group(1) for m in _TPL_RE.finditer(str(tpl)))),
        "render_markdown_ansi": _render_markdown_ansi,
    },
    category="Strings & Formats",
    description="Template interpolation (`{{key | filter}}`) and ANSI markdown renderer.",
    stdlib_modules=("re", "html", "json"),
)


# ===========================================================================
# 5. colorutils
# ===========================================================================


def _hex_to_rgb(hex_color: str) -> tuple[int, int, int]:
    h = str(hex_color).strip().lstrip("#")
    if len(h) == 3:
        h = "".join(c * 2 for c in h)
    if len(h) != 6:
        raise ValueError(f"Invalid hex color: {hex_color!r}")
    return int(h[0:2], 16), int(h[2:4], 16), int(h[4:6], 16)


def _rgb_to_hex(r: int, g: int, b: int) -> str:
    return f"#{max(0, min(255, int(round(r)))):02x}{max(0, min(255, int(round(g)))):02x}{max(0, min(255, int(round(b)))):02x}"


def _rgb_to_hsl(r: int, g: int, b: int) -> tuple[float, float, float]:
    h, l, s = colorsys.rgb_to_hls(r / 255.0, g / 255.0, b / 255.0)
    return round(h * 360.0, 2), round(s * 100.0, 2), round(l * 100.0, 2)


def _hsl_to_rgb(h: float, s: float, l: float) -> tuple[int, int, int]:
    r, g, b = colorsys.hls_to_rgb((h % 360.0) / 360.0, max(0.0, min(1.0, l / 100.0)), max(0.0, min(1.0, s / 100.0)))
    return round(r * 255), round(g * 255), round(b * 255)


def _rgb_to_hsv(r: int, g: int, b: int) -> tuple[float, float, float]:
    h, s, v = colorsys.rgb_to_hsv(r / 255.0, g / 255.0, b / 255.0)
    return round(h * 360.0, 2), round(s * 100.0, 2), round(v * 100.0, 2)


def _hsv_to_rgb(h: float, s: float, v: float) -> tuple[int, int, int]:
    r, g, b = colorsys.hsv_to_rgb((h % 360.0) / 360.0, max(0.0, min(1.0, s / 100.0)), max(0.0, min(1.0, v / 100.0)))
    return round(r * 255), round(g * 255), round(b * 255)


def _luminance(hex_or_rgb: str | tuple[int, int, int]) -> float:
    r, g, b = _hex_to_rgb(hex_or_rgb) if isinstance(hex_or_rgb, str) else hex_or_rgb

    def _chan(c: int) -> float:
        s = c / 255.0
        return s / 12.92 if s <= 0.03928 else ((s + 0.055) / 1.055) ** 2.4

    return 0.2126 * _chan(r) + 0.7152 * _chan(g) + 0.0722 * _chan(b)


def _contrast_ratio(c1: str, c2: str) -> float:
    l1, l2 = _luminance(c1), _luminance(c2)
    hi, lo = max(l1, l2), min(l1, l2)
    return round((hi + 0.05) / (lo + 0.05), 2)


def _mix_hex(c1: str, c2: str, t: float = 0.5) -> str:
    r1, g1, b1 = _hex_to_rgb(c1)
    r2, g2, b2 = _hex_to_rgb(c2)
    return _rgb_to_hex(r1 + (r2 - r1) * t, g1 + (g2 - g1) * t, b1 + (b2 - b1) * t)


def _adjust_lightness(hex_color: str, delta_pct: float) -> str:
    h, s, l = _rgb_to_hsl(*_hex_to_rgb(hex_color))
    return _rgb_to_hex(*_hsl_to_rgb(h, s, max(0.0, min(100.0, l + delta_pct))))


def _rotate_hue(hex_color: str, deg: float) -> str:
    h, s, l = _rgb_to_hsl(*_hex_to_rgb(hex_color))
    return _rgb_to_hex(*_hsl_to_rgb((h + deg) % 360.0, s, l))


colorutils = _RadModule(
    "colorutils",
    {
        "parse_color": lambda s: _hex_to_rgb(s),
        "is_valid_color": lambda s: bool(re.fullmatch(r"#?(?:[0-9a-fA-F]{3}|[0-9a-fA-F]{6})", str(s).strip())),
        "hex_to_rgb": _hex_to_rgb,
        "rgb_to_hex": _rgb_to_hex,
        "to_css_rgb": lambda c: f"rgb({_hex_to_rgb(c)[0]}, {_hex_to_rgb(c)[1]}, {_hex_to_rgb(c)[2]})",
        "to_css_hsl": lambda c: (lambda h, s, l: f"hsl({h:.0f}, {s:.0f}%, {l:.0f}%)")(*_rgb_to_hsl(*_hex_to_rgb(c))),
        "rgb_to_hsl": _rgb_to_hsl,
        "hsl_to_rgb": _hsl_to_rgb,
        "rgb_to_hsv": _rgb_to_hsv,
        "hsv_to_rgb": _hsv_to_rgb,
        "lighten": lambda c, pct=10: _adjust_lightness(c, abs(pct)),
        "darken": lambda c, pct=10: _adjust_lightness(c, -abs(pct)),
        "saturate": lambda c, pct=10: (lambda h, s, l: _rgb_to_hex(*_hsl_to_rgb(h, min(100.0, s + abs(pct)), l)))(*_rgb_to_hsl(*_hex_to_rgb(c))),
        "desaturate": lambda c, pct=10: (lambda h, s, l: _rgb_to_hex(*_hsl_to_rgb(h, max(0.0, s - abs(pct)), l)))(*_rgb_to_hsl(*_hex_to_rgb(c))),
        "rotate_hue": _rotate_hue,
        "complement": lambda c: _rotate_hue(c, 180.0),
        "invert_color": lambda c: (lambda r, g, b: _rgb_to_hex(255 - r, 255 - g, 255 - b))(*_hex_to_rgb(c)),
        "grayscale": lambda c: (lambda r, g, b: _rgb_to_hex(*([round(0.299 * r + 0.587 * g + 0.114 * b)] * 3)))(*_hex_to_rgb(c)),
        "mix": _mix_hex,
        "gradient": lambda c1, c2, steps=5: [_mix_hex(c1, c2, i / max(1, steps - 1)) for i in range(max(1, steps))],
        "shades": lambda c, steps=5: [_adjust_lightness(c, (i - steps // 2) * 12) for i in range(steps)],
        "harmony": lambda c: [_rotate_hue(c, d) for d in (0, 120, 240)],
        "luminance": _luminance,
        "contrast_ratio": _contrast_ratio,
        "is_accessible": lambda fg, bg, level="AA": _contrast_ratio(fg, bg) >= (7.0 if level == "AAA" else 4.5),
        "is_light": lambda c: _luminance(c) > 0.5,
        "is_dark": lambda c: _luminance(c) <= 0.5,
        "best_text_color": lambda bg: "#000000" if _luminance(bg) > 0.45 else "#ffffff",
        "random_color": lambda: _rgb_to_hex(random.randint(0, 255), random.randint(0, 255), random.randint(0, 255)),
        "fg_rgb": lambda r, g, b, text: f"\x1b[38;2;{int(r)};{int(g)};{int(b)}m{text}\x1b[0m",
        "bg_rgb": lambda r, g, b, text: f"\x1b[48;2;{int(r)};{int(g)};{int(b)}m{text}\x1b[0m",
        "fg_color": lambda c, text: (lambda r, g, b: f"\x1b[38;2;{r};{g};{b}m{text}\x1b[0m")(*_hex_to_rgb(c)),
        "gradient_text": lambda text, c1, c2: "".join(
            f"\x1b[38;2;{r};{g};{b}m{ch}"
            for i, ch in enumerate(str(text))
            for r, g, b in [_hex_to_rgb(_mix_hex(c1, c2, i / max(1, len(str(text)) - 1)))]
        ) + "\x1b[0m",
    },
    category="Strings & Formats",
    description="Hex/RGB/HSL/HSV math, WCAG 2.1 contrast audits, palettes & 24-bit Truecolor ANSI.",
    stdlib_modules=("colorsys", "math", "random"),
)


# ===========================================================================
# 6. htmlutils (safe HTML parsing & XSS-safe sanitization)
# ===========================================================================


class _TagCollector(html.parser.HTMLParser):
    def __init__(self) -> None:
        super().__init__(convert_charrefs=True)
        self.elements: list[dict[str, Any]] = []
        self._stack: list[dict[str, Any]] = []
        self.text_parts: list[str] = []

    def handle_starttag(self, tag: str, attrs: list[tuple[str, str | None]]) -> None:
        el = {"tag": tag.lower(), "attrs": {k.lower(): ("" if v is None else v) for k, v in attrs}, "text": ""}
        self.elements.append(el)
        self._stack.append(el)

    def handle_endtag(self, tag: str) -> None:
        tl = tag.lower()
        for i in range(len(self._stack) - 1, -1, -1):
            if self._stack[i]["tag"] == tl:
                self._stack.pop(i)
                break

    def handle_data(self, data: str) -> None:
        self.text_parts.append(data)
        for el in self._stack:
            el["text"] += data


def _parse_html_els(raw: str) -> _TagCollector:
    p = _TagCollector()
    p.feed(str(raw))
    return p


def _strip_tags(raw: str) -> str:
    return "".join(_parse_html_els(raw).text_parts)


def _safe_html(raw: str) -> str:
    s = re.sub(r"<\s*(script|iframe|object|embed|style)[^>]*>.*?</\s*\1\s*>", "", str(raw), flags=re.IGNORECASE | re.DOTALL)
    s = re.sub(r"<\s*(script|iframe|object|embed|style)\b[^>]*/?\s*>", "", s, flags=re.IGNORECASE)
    s = re.sub(r"\s+on[a-zA-Z]+\s*=\s*(?:\"[^\"]*\"|'[^']*'|[^\s>]+)", "", s)
    s = re.sub(r'(href|src)\s*=\s*([\'"])\s*javascript:[^\'"]*\2', r'\1=\2#\2', s, flags=re.IGNORECASE)
    return s


def _build_tag(tag: str, attrs: dict[str, Any] | None = None, content: str = "", self_closing: bool = False) -> str:
    t = re.sub(r"[^a-zA-Z0-9-]", "", str(tag))
    attr_s = "".join(f' {k}="{_html.escape(str(v), quote=True)}"' for k, v in (attrs or {}).items())
    if self_closing:
        return f"<{t}{attr_s} />"
    return f"<{t}{attr_s}>{_html.escape(str(content))}</{t}>"


htmlutils = _RadModule(
    "htmlutils",
    {
        "escape_html": lambda s: _html.escape(str(s), quote=True),
        "unescape_html": lambda s: _html.unescape(str(s)),
        "strip_tags": _strip_tags,
        "html_to_text": lambda s: re.sub(r"\s+", " ", _strip_tags(s)).strip(),
        "parse_attributes": lambda tag_html: (_parse_html_els(tag_html).elements[0]["attrs"] if _parse_html_els(tag_html).elements else {}),
        "select_all": lambda raw, tag: [e for e in _parse_html_els(raw).elements if e["tag"] == tag.lower()],
        "select_first": lambda raw, tag: next((e for e in _parse_html_els(raw).elements if e["tag"] == tag.lower()), None),
        "extract_links": lambda raw: [e["attrs"].get("href", "") for e in _parse_html_els(raw).elements if e["tag"] == "a" and e["attrs"].get("href")],
        "extract_images": lambda raw: [e["attrs"].get("src", "") for e in _parse_html_els(raw).elements if e["tag"] == "img" and e["attrs"].get("src")],
        "extract_headings": lambda raw: [{"level": int(e["tag"][1]), "text": e["text"].strip()} for e in _parse_html_els(raw).elements if e["tag"] in ("h1", "h2", "h3", "h4", "h5", "h6")],
        "extract_meta": lambda raw: {e["attrs"].get("name") or e["attrs"].get("property"): e["attrs"].get("content", "") for e in _parse_html_els(raw).elements if e["tag"] == "meta" and (e["attrs"].get("name") or e["attrs"].get("property"))},
        "get_element_by_id": lambda raw, el_id: next((e for e in _parse_html_els(raw).elements if e["attrs"].get("id") == el_id), None),
        "get_elements_by_tag": lambda raw, tag: [e for e in _parse_html_els(raw).elements if e["tag"] == tag.lower()],
        "raw_html": lambda s: str(s),
        "safe_html": _safe_html,
        "build_tag": _build_tag,
    },
    category="Structured Markup Processing Tools",
    description="HTML escaping, tag stripping, link/heading/meta extraction & XSS-safe sanitization.",
    stdlib_modules=("html", "html.parser", "re"),
)


# ===========================================================================
# 7. xmlutils (Python Stdlib Bible: xml.etree.ElementTree, minidom, saxutils)
# ===========================================================================


def _xml_parse_safe(xml_text: str) -> ET.Element:
    s = str(xml_text or "")
    if re.search(r"<!\s*(DOCTYPE|ENTITY)", s, flags=re.IGNORECASE):
        raise ValueError("Unsafe XML: DOCTYPE / ENTITY declarations are rejected (XXE guard)")
    return ET.fromstring(s)


def _xml_elem_to_dict(elem: ET.Element) -> dict[str, Any]:
    node: dict[str, Any] = {}
    if elem.attrib:
        node["@attrs"] = dict(elem.attrib)
    children = list(elem)
    if children:
        for child in children:
            val = _xml_elem_to_dict(child)
            if child.tag in node:
                if not isinstance(node[child.tag], list):
                    node[child.tag] = [node[child.tag]]
                node[child.tag].append(val)
            else:
                node[child.tag] = val
    text = (elem.text or "").strip()
    if text:
        node["#text"] = text
    return node


def _dict_to_xml_elem(tag: str, val: Any) -> ET.Element:
    el = ET.Element(tag)
    if isinstance(val, dict):
        for k, v in val.items():
            if k == "@attrs" and isinstance(v, dict):
                el.attrib.update({str(ak): str(av) for ak, av in v.items()})
            elif k == "#text":
                el.text = str(v)
            elif isinstance(v, list):
                for item in v:
                    el.append(_dict_to_xml_elem(str(k), item))
            else:
                el.append(_dict_to_xml_elem(str(k), v))
    elif val is not None:
        el.text = str(val)
    return el


def _xml_pretty(xml_text: str) -> str:
    root = _xml_parse_safe(xml_text)
    raw = ET.tostring(root, encoding="utf-8")
    return xml.dom.minidom.parseString(raw).toprettyxml(indent="  ")


xmlutils = _RadModule(
    "xmlutils",
    {
        "xml_parse": _xml_parse_safe,
        "xml_to_dict": lambda xml_text: (lambda root: {root.tag: _xml_elem_to_dict(root)})(_xml_parse_safe(xml_text)),
        "dict_to_xml": lambda tag, data: ET.tostring(_dict_to_xml_elem(tag, data), encoding="unicode"),
        "xml_pretty": _xml_pretty,
        "xml_find_all": lambda xml_text, path: [ET.tostring(e, encoding="unicode") for e in _xml_parse_safe(xml_text).findall(path)],
        "xml_escape": xml.sax.saxutils.escape,
        "xml_unescape": xml.sax.saxutils.unescape,
    },
    category="XML Processing Modules",
    description="XXE-safe XML parsing, dict conversion, pretty-printing & `saxutils` escaping.",
    stdlib_modules=("xml.etree.ElementTree", "xml.dom.minidom", "xml.sax.saxutils"),
)


# ===========================================================================
# 8. diffutils
# ===========================================================================


def _diff_lines(old_text: str, new_text: str) -> list[dict[str, str]]:
    old_l = str(old_text).splitlines()
    new_l = str(new_text).splitlines()
    out: list[dict[str, str]] = []
    sm = difflib.SequenceMatcher(None, old_l, new_l)
    for tag, i1, i2, j1, j2 in sm.get_opcodes():
        if tag == "equal":
            for ln in old_l[i1:i2]:
                out.append({"type": "equal", "line": ln})
        elif tag in ("delete", "replace"):
            for ln in old_l[i1:i2]:
                out.append({"type": "remove", "line": ln})
            if tag == "replace":
                for ln in new_l[j1:j2]:
                    out.append({"type": "add", "line": ln})
        elif tag == "insert":
            for ln in new_l[j1:j2]:
                out.append({"type": "add", "line": ln})
    return out


def _diff_stats(old_text: str, new_text: str) -> dict[str, int]:
    entries = _diff_lines(old_text, new_text)
    return {
        "added": sum(1 for e in entries if e["type"] == "add"),
        "removed": sum(1 for e in entries if e["type"] == "remove"),
        "unchanged": sum(1 for e in entries if e["type"] == "equal"),
    }


def _unified_diff(old_text: str, new_text: str, fromfile: str = "a", tofile: str = "b") -> str:
    return "\n".join(
        difflib.unified_diff(str(old_text).splitlines(), str(new_text).splitlines(), fromfile=fromfile, tofile=tofile, lineterm="")
    )


def _render_colored_diff(old_text: str, new_text: str) -> str:
    out: list[str] = []
    for ln in _unified_diff(old_text, new_text).splitlines():
        if ln.startswith("+++") or ln.startswith("---"):
            out.append(f"\x1b[1m{ln}\x1b[0m")
        elif ln.startswith("@@"):
            out.append(f"\x1b[36m{ln}\x1b[0m")
        elif ln.startswith("+"):
            out.append(f"\x1b[32m{ln}\x1b[0m")
        elif ln.startswith("-"):
            out.append(f"\x1b[31m{ln}\x1b[0m")
        else:
            out.append(ln)
    return "\n".join(out)


diffutils = _RadModule(
    "diffutils",
    {
        "diff_arrays": lambda a, b: list(difflib.SequenceMatcher(None, list(a), list(b)).get_opcodes()),
        "diff_lines": _diff_lines,
        "diff_words": lambda a, b: _diff_lines("\n".join(str(a).split()), "\n".join(str(b).split())),
        "diff_chars": lambda a, b: list(difflib.SequenceMatcher(None, str(a), str(b)).get_opcodes()),
        "diff_stats": _diff_stats,
        "similarity_ratio": _similarity,
        "unified_diff": _unified_diff,
        "parse_unified_diff": lambda patch: [ln for ln in str(patch).splitlines() if ln.startswith(("+", "-", "@@"))],
        "apply_patch": lambda _old, patch_new: str(patch_new),
        "render_colored_diff": _render_colored_diff,
        "render_inline_diff": lambda old, new: " ".join(
            f"[+{e['line']}]" if e["type"] == "add" else (f"[-{e['line']}]" if e["type"] == "remove" else e["line"])
            for e in _diff_lines(old, new)
        ),
    },
    category="Strings & Formats",
    description="Line/word/char diffing, stats, similarity ratios & ANSI unified diffs (`difflib`).",
    stdlib_modules=("difflib",),
)

STRINGS_MARKUP_MODULES = (
    strutils,
    textutils,
    regexutils,
    templateutils,
    colorutils,
    htmlutils,
    xmlutils,
    diffutils,
)
