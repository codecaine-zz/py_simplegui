"""Interactive terminal prompts, menus, fuzzy selectors, form wizards, and file picker (100% stdlib)."""

from __future__ import annotations

import getpass
import os
import re
import sys
import urllib.parse
from pathlib import Path
from typing import Any, Callable, Sequence

from .ansi import Ansi
from .types import FilePickerOptions, FormField, FormFieldKind, PathMode

_EMAIL_RE = re.compile(r"^[^\s@]+@[^\s@]+\.[^\s@]+$")


def _fuzzy_score(query: str, target: str) -> int:
    q = query.strip().lower()
    t = target.lower()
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


class Prompts:
    """Static utility class providing terminal prompts, selectors, forms, and file picker."""

    @staticmethod
    def expandPath(file_path: str) -> str:
        raw = str(file_path or "")
        return str(Path(os.path.expanduser(raw)).resolve())

    expand_path = expandPath

    @staticmethod
    def readline(prompt_text: str = "", _input_fn: Callable[[str], str] | None = None) -> str:
        if _input_fn is not None:
            return str(_input_fn(prompt_text)).strip()
        if prompt_text:
            sys.stdout.write(prompt_text)
            sys.stdout.flush()
        try:
            line = sys.stdin.readline()
            if not line:
                return ""
            return line.rstrip("\r\n").strip()
        except (EOFError, KeyboardInterrupt):
            return ""

    @staticmethod
    def prompt(
        message: str,
        default_val: str = "",
        *,
        _input_fn: Callable[[str], str] | None = None,
    ) -> str:
        hint = f" {Ansi.dim(f'({default_val})')}" if default_val else ""
        label = f"{Ansi.cyan('?')} {Ansi.bold(message)}{hint}: "
        if _input_fn is None and not sys.stdin.isatty():
            raw = Prompts.readline("")
            return raw if raw else default_val
        answer = Prompts.readline(label, _input_fn=_input_fn)
        return answer if answer else default_val

    @staticmethod
    def promptPassword(
        message: str,
        mask_char: str = "*",
        *,
        _input_fn: Callable[[str], str] | None = None,
    ) -> str:
        del mask_char
        label = f"{Ansi.cyan('?')} {Ansi.bold(message)}: "
        if _input_fn is not None:
            return str(_input_fn(label)).rstrip("\r\n")
        if not sys.stdin.isatty():
            try:
                line = sys.stdin.readline()
                return line.rstrip("\r\n")
            except (EOFError, KeyboardInterrupt):
                return ""
        try:
            return getpass.getpass(label)
        except (EOFError, KeyboardInterrupt):
            return ""

    prompt_password = promptPassword

    @staticmethod
    def promptEmail(
        message: str,
        default_val: str = "",
        *,
        _input_fn: Callable[[str], str] | None = None,
    ) -> str:
        for _ in range(5):
            val = Prompts.prompt(message, default_val, _input_fn=_input_fn)
            if _EMAIL_RE.match(val):
                return val
            if _input_fn is None and not sys.stdin.isatty() and not val:
                return default_val
            print(Ansi.red(f'  ✖ Invalid email address format: "{val}". Please try again.'))
        return default_val

    prompt_email = promptEmail

    @staticmethod
    def promptUrl(
        message: str,
        default_val: str = "",
        *,
        _input_fn: Callable[[str], str] | None = None,
    ) -> str:
        for _ in range(5):
            val = Prompts.prompt(message, default_val, _input_fn=_input_fn)
            parsed = urllib.parse.urlparse(val)
            if parsed.scheme in ("http", "https") and parsed.netloc:
                return val
            if _input_fn is None and not sys.stdin.isatty() and not val:
                return default_val
            print(Ansi.red(f'  ✖ Invalid URL (expected http/https): "{val}". Please try again.'))
        return default_val

    prompt_url = promptUrl

    @staticmethod
    def promptNumber(
        message: str,
        min_val: float | None = None,
        max_val: float | None = None,
        default_val: float | None = None,
        *,
        _input_fn: Callable[[str], str] | None = None,
    ) -> float:
        def_str = "" if default_val is None else str(default_val)
        for _ in range(5):
            raw = Prompts.prompt(message, def_str, _input_fn=_input_fn)
            if not raw and default_val is not None:
                return float(default_val)
            try:
                num = float(raw)
            except ValueError:
                if _input_fn is None and not sys.stdin.isatty() and default_val is not None:
                    return float(default_val)
                print(Ansi.red(f'  ✖ Invalid number: "{raw}". Please try again.'))
                continue
            if min_val is not None and num < min_val:
                print(Ansi.red(f"  ✖ Value must be >= {min_val}."))
                continue
            if max_val is not None and num > max_val:
                print(Ansi.red(f"  ✖ Value must be <= {max_val}."))
                continue
            return num
        return float(default_val if default_val is not None else 0.0)

    prompt_number = promptNumber

    @staticmethod
    def confirm(
        message: str,
        default_yes: bool = False,
        *,
        _input_fn: Callable[[str], str] | None = None,
    ) -> bool:
        hint = "Y/n" if default_yes else "y/N"
        label = f"{Ansi.cyan('?')} {Ansi.bold(message)} ({hint}): "
        if _input_fn is None and not sys.stdin.isatty():
            raw = Prompts.readline("").lower()
        else:
            raw = Prompts.readline(label, _input_fn=_input_fn).lower()
        if not raw:
            return bool(default_yes)
        return raw in ("y", "yes", "1", "true", "on")

    @staticmethod
    def select(
        message: str,
        choices: Sequence[str],
        default_choice: int | str = 0,
        *,
        _input_fn: Callable[[str], str] | None = None,
    ) -> str:
        items = list(choices)
        if not items:
            return ""
        if isinstance(default_choice, str) and default_choice in items:
            def_idx = items.index(default_choice)
        else:
            def_idx = min(max(0, int(default_choice) if isinstance(default_choice, int) else 0), len(items) - 1)

        if _input_fn is None and not sys.stdin.isatty():
            raw = Prompts.readline("")
            if not raw:
                return items[def_idx]
        else:
            print(f"\n{Ansi.cyan('?')} {Ansi.bold(message)}")
            for i, ch in enumerate(items, start=1):
                mark = Ansi.cyan("❯") if (i - 1) == def_idx else " "
                print(f"  {mark} [{i}] {ch}")
            raw = Prompts.readline(f"  Select [1-{len(items)}] ({def_idx + 1}): ", _input_fn=_input_fn)
            if not raw:
                return items[def_idx]

        if raw in items:
            return raw
        try:
            idx = int(raw) - 1
            if 0 <= idx < len(items):
                return items[idx]
        except ValueError:
            pass
        return items[def_idx]

    @staticmethod
    def multiSelect(
        message: str,
        choices: Sequence[str],
        defaults: Sequence[int | str] | None = None,
        *,
        _input_fn: Callable[[str], str] | None = None,
    ) -> list[str]:
        items = list(choices)
        if not items:
            return []
        default_items: list[str] = []
        for d in defaults or []:
            if isinstance(d, int) and 0 <= d < len(items):
                default_items.append(items[d])
            elif isinstance(d, str) and d in items:
                default_items.append(d)

        if _input_fn is None and not sys.stdin.isatty():
            raw = Prompts.readline("")
            if not raw:
                return default_items
        else:
            print(f"\n{Ansi.cyan('?')} {Ansi.bold(message)} {Ansi.dim('(comma-separated indices, \"all\", or \"none\")')}")
            for i, ch in enumerate(items, start=1):
                checked = "◉" if ch in default_items else "◯"
                print(f"  {checked} [{i}] {ch}")
            raw = Prompts.readline("  Selection: ", _input_fn=_input_fn)
            if not raw:
                return default_items

        low = raw.strip().lower()
        if low == "all":
            return list(items)
        if low == "none":
            return []
        picked: list[str] = []
        for tok in raw.split(","):
            t = tok.strip()
            if not t:
                continue
            if t in items and t not in picked:
                picked.append(t)
                continue
            try:
                idx = int(t) - 1
                if 0 <= idx < len(items) and items[idx] not in picked:
                    picked.append(items[idx])
            except ValueError:
                pass
        return picked if picked else default_items

    multi_select = multiSelect

    @staticmethod
    def fuzzySelect(
        message: str,
        choices: Sequence[str],
        *,
        _input_fn: Callable[[str], str] | None = None,
    ) -> str:
        items = list(choices)
        if not items:
            return ""
        if _input_fn is None and not sys.stdin.isatty():
            query = Prompts.readline("")
            if not query:
                return items[0]
        else:
            query = Prompts.readline(f"{Ansi.cyan('?')} {Ansi.bold(message)} {Ansi.dim('(filter or index)')}: ", _input_fn=_input_fn)
            if not query:
                return items[0]
        try:
            idx = int(query) - 1
            if 0 <= idx < len(items):
                return items[idx]
        except ValueError:
            pass
        scored = sorted((( _fuzzy_score(query, it), i, it) for i, it in enumerate(items)), key=lambda x: (-x[0], x[1]))
        best_score, _, best_item = scored[0]
        return best_item if best_score > 0 else items[0]

    fuzzy_select = fuzzySelect

    @staticmethod
    def promptPath(
        message: str,
        mode: PathMode | str = PathMode.ANY,
        default_val: str = "",
        *,
        _input_fn: Callable[[str], str] | None = None,
    ) -> str:
        norm_mode = PathMode(mode) if isinstance(mode, str) and mode in {m.value for m in PathMode} else mode
        for _ in range(5):
            raw = Prompts.prompt(message, default_val, _input_fn=_input_fn)
            if not raw:
                if _input_fn is None and not sys.stdin.isatty():
                    return default_val
                print(Ansi.red("  ✖ Path cannot be empty."))
                continue
            resolved = Prompts.expandPath(raw)
            exists = os.path.exists(resolved)
            if norm_mode == PathMode.MUST_EXIST and not exists:
                print(Ansi.red(f"  ✖ Path does not exist: {resolved}"))
                continue
            if norm_mode == PathMode.MUST_NOT_EXIST and exists:
                print(Ansi.red(f"  ✖ Path already exists: {resolved}"))
                continue
            if norm_mode == PathMode.FILE_ONLY and not os.path.isfile(resolved):
                print(Ansi.red(f"  ✖ Expected an existing file: {resolved}"))
                continue
            if norm_mode == PathMode.DIR_ONLY and not os.path.isdir(resolved):
                print(Ansi.red(f"  ✖ Expected an existing directory: {resolved}"))
                continue
            return resolved
        return Prompts.expandPath(default_val) if default_val else ""

    prompt_path = promptPath

    @staticmethod
    def form(
        title: str,
        fields: Sequence[FormField | dict[str, Any]],
        *,
        _input_fn: Callable[[str], str] | None = None,
    ) -> dict[str, Any]:
        if sys.stdin.isatty() or _input_fn is not None:
            print(f"\n{Ansi.bold(Ansi.cyan(title))}")
        result: dict[str, Any] = {}
        for raw_f in fields:
            if isinstance(raw_f, dict):
                fld = FormField(
                    key=str(raw_f["key"]),
                    label=str(raw_f.get("label", raw_f["key"])),
                    kind=raw_f.get("kind", FormFieldKind.TEXT),
                    default_val=raw_f.get("default_val", raw_f.get("defaultVal", "")),
                    choices=raw_f.get("choices"),
                    required=bool(raw_f.get("required", False)),
                    validator=raw_f.get("validator"),
                )
            else:
                fld = raw_f

            kind_val = fld.kind.value if isinstance(fld.kind, FormFieldKind) else str(fld.kind).lower()
            if kind_val == "boolean":
                result[fld.key] = Prompts.confirm(fld.label, bool(fld.default_val), _input_fn=_input_fn)
            elif kind_val == "password":
                result[fld.key] = Prompts.promptPassword(fld.label, _input_fn=_input_fn)
            elif kind_val == "number":
                dv = float(fld.default_val) if fld.default_val not in ("", None) else 0.0
                result[fld.key] = Prompts.promptNumber(fld.label, default_val=dv, _input_fn=_input_fn)
            elif kind_val == "email":
                result[fld.key] = Prompts.promptEmail(fld.label, str(fld.default_val or ""), _input_fn=_input_fn)
            elif kind_val == "url":
                result[fld.key] = Prompts.promptUrl(fld.label, str(fld.default_val or ""), _input_fn=_input_fn)
            elif kind_val == "path":
                result[fld.key] = Prompts.promptPath(fld.label, default_val=str(fld.default_val or ""), _input_fn=_input_fn)
            elif kind_val == "select" and fld.choices:
                result[fld.key] = Prompts.select(fld.label, fld.choices, fld.default_val or 0, _input_fn=_input_fn)
            else:
                val = Prompts.prompt(fld.label, str(fld.default_val or ""), _input_fn=_input_fn)
                if fld.validator is not None:
                    check = fld.validator(val)
                    if check is not True:
                        msg = check if isinstance(check, str) else "Validation failed"
                        print(Ansi.red(f"  ✖ {fld.label}: {msg}"))
                result[fld.key] = val
        return result

    @staticmethod
    def filePicker(
        message: str = "Select a file",
        options: FilePickerOptions | dict[str, Any] | None = None,
        *,
        _input_fn: Callable[[str], str] | None = None,
    ) -> str:
        if isinstance(options, dict):
            opts = FilePickerOptions(
                start_dir=str(options.get("start_dir", options.get("startDir", "."))),
                extensions=options.get("extensions"),
                show_hidden=bool(options.get("show_hidden", options.get("showHidden", False))),
                select_directories=bool(options.get("select_directories", options.get("selectDirectories", False))),
            )
        elif options is not None:
            opts = options
        else:
            opts = FilePickerOptions()

        exts = {e.lower() if e.startswith(".") else f".{e.lower()}" for e in (opts.extensions or [])}
        curr = Path(Prompts.expandPath(opts.start_dir))
        if not curr.is_dir():
            curr = curr.parent if curr.parent.is_dir() else Path.cwd()

        for _ in range(20):
            entries: list[tuple[str, Path, bool]] = []
            if curr.parent != curr:
                entries.append(("..", curr.parent, True))
            try:
                children = sorted(curr.iterdir(), key=lambda p: (not p.is_dir(), p.name.lower()))
            except OSError:
                return ""
            for child in children:
                if not opts.show_hidden and child.name.startswith("."):
                    continue
                if child.is_dir():
                    entries.append((f"{child.name}/", child, True))
                else:
                    if opts.select_directories:
                        continue
                    if exts and child.suffix.lower() not in exts:
                        continue
                    entries.append((child.name, child, False))

            if _input_fn is None and not sys.stdin.isatty():
                raw = Prompts.readline("")
                if not raw:
                    if opts.select_directories:
                        return str(curr)
                    for _, p, is_dir in entries:
                        if not is_dir:
                            return str(p)
                    return str(curr)
            else:
                print(f"\n{Ansi.cyan('?')} {Ansi.bold(message)} {Ansi.dim(str(curr))}")
                for i, (label, _, _) in enumerate(entries, start=1):
                    print(f"  [{i}] {label}")
                hint = " (Enter for current dir)" if opts.select_directories else ""
                raw = Prompts.readline(f"  Select{hint}: ", _input_fn=_input_fn)
                if not raw:
                    return str(curr) if opts.select_directories else ""

            try:
                idx = int(raw) - 1
            except ValueError:
                candidate = (curr / raw).resolve()
                if candidate.exists():
                    return str(candidate)
                return ""
            if 0 <= idx < len(entries):
                _, target, is_dir = entries[idx]
                if is_dir and not (opts.select_directories and target != curr.parent):
                    curr = target
                    continue
                return str(target)
            return ""
        return str(curr)

    file_picker = filePicker
