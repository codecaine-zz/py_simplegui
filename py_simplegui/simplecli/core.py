"""Core `SimpleCLI` application builder, flag parser, and terminal UI widgets."""

from __future__ import annotations

import json
import os
import re
import shutil
import sys
import time
from typing import Any, Callable, Sequence

from .ansi import Ansi
from .pipeline import Pipeline
from .types import AlertKind, FlagOption, LogLevel, TaskStatus, TreeNode

_TRUE_RE = re.compile(r"^(true|1|yes|on)$", re.IGNORECASE)
_JSON_TOKEN_RE = re.compile(
    r'("(?:\\u[a-zA-Z0-9]{4}|\\[^u]|[^\\"])*"(?:\s*:)?|\b(?:true|false|null)\b|-?\d+(?:\.\d*)?(?:[eE][+-]?\d+)?)'
)


def _sanitize_cli_token(raw: object) -> str:
    s = Ansi.stripAnsi(raw)
    return re.sub(r"[\x00-\x1f\x7f-\x9f]", "", s)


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
            cost = 0 if ca == cb else 1
            curr.append(min(curr[-1] + 1, prev[j] + 1, prev[j - 1] + cost))
        prev = curr
    return prev[-1]


class SimpleCLI:
    """Zero-dependency CLI framework with typed flags, tables, charts, and pipelines."""

    def __init__(self, app_name: str = "SimpleCLI Application", version: str = "1.0.0") -> None:
        self.app_name: str = app_name
        self.appName: str = app_name
        self.version: str = version
        self.author: str = ""
        self.description: str = ""
        self.debug_mode: bool = False
        self.no_color: bool = bool(os.environ.get("NO_COLOR"))
        self.silent_mode: bool = False
        self.log_level: LogLevel = LogLevel.INFO

        self._flags_def: dict[str, FlagOption] = {}
        self._flags_val: dict[str, Any] = {}
        self._subcommands: dict[str, "SimpleCLI"] = {}
        self._action_handler: Callable[[dict[str, Any], list[str]], Any] | None = None
        self._pos_args: list[str] = []
        self._subcommand_dispatch: tuple[str, list[str]] | None = None
        self._bench_start: float = time.perf_counter()

    # ------------------------------------------------------------------
    # Factories
    # ------------------------------------------------------------------

    @staticmethod
    def new(app_name: str) -> "SimpleCLI":
        return SimpleCLI(app_name)

    @staticmethod
    def newApp(app_name: str, version: str = "1.0.0") -> "SimpleCLI":
        return SimpleCLI(app_name, version)

    new_app = newApp

    @staticmethod
    def createApp(app_name: str, version: str = "1.0.0") -> "SimpleCLI":
        return SimpleCLI(app_name, version)

    create_app = createApp

    @staticmethod
    def initApp() -> "SimpleCLI":
        script = sys.argv[0] if sys.argv else "app"
        base = os.path.basename(script)
        stem = os.path.splitext(base)[0] or "SimpleCLI"
        return SimpleCLI(stem)

    init_app = initApp

    # ------------------------------------------------------------------
    # Fluent configuration
    # ------------------------------------------------------------------

    def setVersion(self, ver: str) -> "SimpleCLI":
        self.version = ver
        return self

    set_version = setVersion

    def setAuthor(self, author: str) -> "SimpleCLI":
        self.author = author
        return self

    set_author = setAuthor

    def setDescription(self, desc: str) -> "SimpleCLI":
        self.description = desc
        return self

    set_description = setDescription

    def setDebug(self, debug: bool) -> "SimpleCLI":
        self.debug_mode = bool(debug)
        if self.debug_mode:
            self.log_level = LogLevel.DEBUG
        return self

    set_debug = setDebug

    def setNoColor(self, no_color: bool) -> "SimpleCLI":
        self.no_color = bool(no_color)
        return self

    set_no_color = setNoColor

    def setSilent(self, silent: bool) -> "SimpleCLI":
        self.silent_mode = bool(silent)
        if self.silent_mode:
            self.log_level = LogLevel.SILENT
        return self

    set_silent = setSilent

    # ------------------------------------------------------------------
    # Flag registration
    # ------------------------------------------------------------------

    def addFlagString(
        self,
        name: str,
        short: str = "",
        default_val: str = "",
        desc: str = "",
        choices: list[str] | None = None,
    ) -> "SimpleCLI":
        self._flags_def[name] = FlagOption(name, short, "string", default_val, desc, choices)
        self._flags_val[name] = default_val
        return self

    add_flag_string = addFlagString

    def addFlagInt(
        self, name: str, short: str = "", default_val: int = 0, desc: str = ""
    ) -> "SimpleCLI":
        self._flags_def[name] = FlagOption(name, short, "int", int(default_val), desc)
        self._flags_val[name] = int(default_val)
        return self

    add_flag_int = addFlagInt

    def addFlagFloat(
        self, name: str, short: str = "", default_val: float = 0.0, desc: str = ""
    ) -> "SimpleCLI":
        self._flags_def[name] = FlagOption(name, short, "float", float(default_val), desc)
        self._flags_val[name] = float(default_val)
        return self

    add_flag_float = addFlagFloat

    def addFlagBool(
        self, name: str, short: str = "", default_val: bool = False, desc: str = ""
    ) -> "SimpleCLI":
        self._flags_def[name] = FlagOption(name, short, "bool", bool(default_val), desc)
        self._flags_val[name] = bool(default_val)
        return self

    add_flag_bool = addFlagBool

    def addFlagArray(
        self,
        name: str,
        short: str = "",
        default_val: list[str] | None = None,
        desc: str = "",
    ) -> "SimpleCLI":
        init = list(default_val) if default_val is not None else []
        self._flags_def[name] = FlagOption(name, short, "array", init, desc)
        self._flags_val[name] = list(init)
        return self

    add_flag_array = addFlagArray

    def command(
        self,
        name: str,
        description_or_setup: str | Callable[["SimpleCLI"], Any] | None = None,
        maybe_setup: Callable[["SimpleCLI"], Any] | None = None,
    ) -> "SimpleCLI":
        desc = ""
        setup_fn = maybe_setup
        if isinstance(description_or_setup, str):
            desc = description_or_setup
        elif callable(description_or_setup):
            setup_fn = description_or_setup
        sub = SimpleCLI(name, self.version)
        sub.setDescription(desc).setNoColor(self.no_color)
        if setup_fn is not None:
            setup_fn(sub)
        self._subcommands[name] = sub
        return sub

    def action(self, fn: Callable[[dict[str, Any], list[str]], Any]) -> "SimpleCLI":
        self._action_handler = fn
        return self

    def getAllFlags(self) -> dict[str, Any]:
        return dict(self._flags_val)

    get_all_flags = getAllFlags

    def suggestMatch(self, raw_input: str, choices: Sequence[str], max_distance: int = 3) -> str | None:
        best: str | None = None
        min_dist = 10**9
        lower_in = raw_input.lower()
        for choice in choices:
            lc = choice.lower()
            stripped = re.sub(r"(_cli|-cli)$", "", lc)
            dist = min(_levenshtein(lower_in, lc), _levenshtein(lower_in, stripped))
            eff_max = max(max_distance, len(stripped) // 2)
            if dist < min_dist and dist <= eff_max:
                min_dist = dist
                best = choice
        return best

    suggest_match = suggestMatch

    # ------------------------------------------------------------------
    # Argument parsing
    # ------------------------------------------------------------------

    def parseCli(self, raw_args: Sequence[str] | None = None) -> bool:
        args = list(raw_args) if raw_args is not None else sys.argv[1:]
        return self.parseArgs(args)

    parse_cli = parseCli

    def parseArgs(self, raw_args: Sequence[str]) -> bool:
        args = list(raw_args)
        self._pos_args = []
        self._subcommand_dispatch = None

        short_to_name: dict[str, str] = {}
        for name, opt in self._flags_def.items():
            if opt.short:
                short_to_name[opt.short] = name
            self._flags_val[name] = list(opt.default_val) if isinstance(opt.default_val, list) else opt.default_val
        seen_array_flags: set[str] = set()

        dash_idx = args.index("--") if "--" in args else -1
        pre_dash = args[:dash_idx] if dash_idx >= 0 else args

        first_pos_idx = -1
        k = 0
        while k < len(pre_dash):
            tok = pre_dash[k] or ""
            if not tok:
                k += 1
                continue
            if tok.startswith("--"):
                if "=" not in tok:
                    fname = tok[2:]
                    fopt = self._flags_def.get(fname)
                    if fopt and fopt.kind != "bool":
                        k += 1
                k += 1
                continue
            if tok.startswith("-") and len(tok) > 1:
                if "=" not in tok:
                    sname = short_to_name.get(tok[1:])
                    fopt = self._flags_def.get(sname) if sname else None
                    if fopt and fopt.kind != "bool":
                        k += 1
                k += 1
                continue
            first_pos_idx = k
            break

        root_meta_scan = (
            pre_dash[:first_pos_idx]
            if self._subcommands and first_pos_idx >= 0 and pre_dash[first_pos_idx] in self._subcommands
            else pre_dash
        )

        if "--help" in root_meta_scan or ("h" not in short_to_name and "-h" in root_meta_scan):
            self.printHelp()
            return False

        if (
            ("--version" in root_meta_scan and "version" not in self._flags_def)
            or ("-V" in root_meta_scan and "V" not in short_to_name)
            or ("-v" in root_meta_scan and "v" not in short_to_name)
        ):
            print(f"{self.app_name} version {self.version}")
            return False

        i = 0
        while i < len(args):
            arg = args[i]
            if arg == "--":
                self._pos_args.extend(args[i + 1 :])
                break

            if not arg.startswith("-") and arg and self._subcommands and not self._pos_args:
                sub = self._subcommands.get(arg)
                if sub is not None:
                    rest = args[i + 1 :]
                    self._pos_args = [arg, *rest]
                    self._subcommand_dispatch = (arg, rest)
                    return True
                safe_cmd = _sanitize_cli_token(arg)
                suggestion = self.suggestMatch(safe_cmd, list(self._subcommands.keys()))
                msg = (
                    f'Unknown command "{safe_cmd}". Did you mean "{suggestion}"?'
                    if suggestion
                    else f'Unknown command "{safe_cmd}".'
                )
                print(Ansi.red(msg) if not self.no_color else msg, file=sys.stderr)
                return False

            if arg.startswith("--"):
                raw_body = arg[2:]
                inline_val: str | None = None
                if "=" in raw_body:
                    flag_name, inline_val = raw_body.split("=", 1)
                else:
                    flag_name = raw_body

                # Support --no-<boolflag>
                if flag_name.startswith("no-") and flag_name not in self._flags_def:
                    pos_name = flag_name[3:]
                    pos_opt = self._flags_def.get(pos_name)
                    if pos_opt and pos_opt.kind == "bool":
                        self._flags_val[pos_name] = False
                        i += 1
                        continue

                opt = self._flags_def.get(flag_name)
                if opt is not None:
                    if opt.kind == "bool":
                        val = bool(_TRUE_RE.match(inline_val)) if inline_val is not None else True
                        self._flags_val[flag_name] = val
                    else:
                        if inline_val is not None:
                            raw_val = inline_val
                        else:
                            i += 1
                            if i >= len(args):
                                err = f'Missing value for flag "--{_sanitize_cli_token(flag_name)}".'
                                print(Ansi.red(err) if not self.no_color else err, file=sys.stderr)
                                return False
                            raw_val = args[i]
                        if not self._set_typed_flag(flag_name, opt, raw_val, seen_array_flags):
                            return False
                else:
                    safe_flag = _sanitize_cli_token(flag_name)
                    suggestion = self.suggestMatch(safe_flag, list(self._flags_def.keys()))
                    if suggestion:
                        msg = f'Unknown flag "--{safe_flag}". Did you mean "--{suggestion}"?'
                        print(Ansi.yellow(msg) if not self.no_color else msg, file=sys.stderr)
                    self._pos_args.append(arg)
            elif arg.startswith("-") and len(arg) > 1:
                raw_short = arg[1:]
                inline_val = None
                if "=" in raw_short:
                    short_part, inline_val = raw_short.split("=", 1)
                else:
                    short_part = raw_short

                direct_name = short_to_name.get(short_part)
                direct_opt = self._flags_def.get(direct_name) if direct_name else None
                if direct_opt is not None and direct_name is not None:
                    if direct_opt.kind == "bool":
                        val = bool(_TRUE_RE.match(inline_val)) if inline_val is not None else True
                        self._flags_val[direct_name] = val
                    else:
                        if inline_val is not None:
                            raw_val = inline_val
                        else:
                            i += 1
                            if i >= len(args):
                                err = f'Missing value for flag "-{_sanitize_cli_token(short_part)}".'
                                print(Ansi.red(err) if not self.no_color else err, file=sys.stderr)
                                return False
                            raw_val = args[i]
                        if not self._set_typed_flag(direct_name, direct_opt, raw_val, seen_array_flags):
                            return False
                elif len(short_part) > 1 and not short_part[0].isdigit():
                    chars = list(short_part)
                    valid_cluster = True
                    for c_idx, ch in enumerate(chars):
                        mapped = short_to_name.get(ch)
                        c_opt = self._flags_def.get(mapped) if mapped else None
                        if c_opt is None or (c_idx < len(chars) - 1 and c_opt.kind != "bool"):
                            valid_cluster = False
                            break
                    if valid_cluster:
                        for c_idx, ch in enumerate(chars):
                            mapped = short_to_name[ch]
                            c_opt = self._flags_def[mapped]
                            if c_opt.kind == "bool":
                                val = (
                                    bool(_TRUE_RE.match(inline_val))
                                    if (c_idx == len(chars) - 1 and inline_val is not None)
                                    else True
                                )
                                self._flags_val[mapped] = val
                            else:
                                if inline_val is not None:
                                    raw_val = inline_val
                                else:
                                    i += 1
                                    if i >= len(args):
                                        err = f'Missing value for flag "-{_sanitize_cli_token(ch)}".'
                                        print(Ansi.red(err) if not self.no_color else err, file=sys.stderr)
                                        return False
                                    raw_val = args[i]
                                if not self._set_typed_flag(mapped, c_opt, raw_val, seen_array_flags):
                                    return False
                    else:
                        self._pos_args.append(arg)
                else:
                    self._pos_args.append(arg)
            else:
                self._pos_args.append(arg)

            i += 1

        return True

    parse_args = parseArgs

    def _set_typed_flag(
        self,
        flag_name: str,
        opt: FlagOption,
        val: str,
        seen_array_flags: set[str],
    ) -> bool:
        if opt.choices and val not in opt.choices:
            err = (
                f'Invalid value "{_sanitize_cli_token(val)}" for "--{_sanitize_cli_token(flag_name)}". '
                f'Allowed: {", ".join(opt.choices)}'
            )
            print(Ansi.red(err) if not self.no_color else err, file=sys.stderr)
            return False
        if opt.kind == "int":
            try:
                if not val.strip():
                    raise ValueError("empty")
                num = float(val)
                if not num.is_integer():
                    raise ValueError("not int")
                self._flags_val[flag_name] = int(num)
            except ValueError:
                err = f'Invalid integer "{_sanitize_cli_token(val)}" for "--{_sanitize_cli_token(flag_name)}".'
                print(Ansi.red(err) if not self.no_color else err, file=sys.stderr)
                return False
        elif opt.kind == "float":
            try:
                if not val.strip():
                    raise ValueError("empty")
                num = float(val)
                if num != num or num in (float("inf"), float("-inf")):
                    raise ValueError("non-finite")
                self._flags_val[flag_name] = num
            except ValueError:
                err = f'Invalid number "{_sanitize_cli_token(val)}" for "--{_sanitize_cli_token(flag_name)}".'
                print(Ansi.red(err) if not self.no_color else err, file=sys.stderr)
                return False
        elif opt.kind == "array":
            if flag_name not in seen_array_flags:
                seen_array_flags.add(flag_name)
                self._flags_val[flag_name] = [val]
            else:
                self._flags_val[flag_name] = [*list(self._flags_val.get(flag_name, [])), val]
        else:
            self._flags_val[flag_name] = val
        return True

    def getFlagString(self, name: str) -> str:
        val = self._flags_val.get(name, "")
        return "" if val is None else str(val)

    get_flag_string = getFlagString

    def getFlagInt(self, name: str) -> int:
        val = self._flags_val.get(name, 0)
        return int(val) if val is not None else 0

    get_flag_int = getFlagInt

    def getFlagFloat(self, name: str) -> float:
        val = self._flags_val.get(name, 0.0)
        return float(val) if val is not None else 0.0

    get_flag_float = getFlagFloat

    def getFlagBool(self, name: str) -> bool:
        return bool(self._flags_val.get(name, False))

    get_flag_bool = getFlagBool

    def getFlagArray(self, name: str) -> list[str]:
        val = self._flags_val.get(name)
        return list(val) if isinstance(val, list) else []

    get_flag_array = getFlagArray

    def getPositionalArgs(self) -> list[str]:
        return list(self._pos_args)

    get_positional_args = getPositionalArgs

    def printHelp(self) -> None:
        print(f"\n{self.bold(self.app_name)} {self.cyan(f'v{self.version}')}")
        if self.description:
            print(f"{self.dim(self.description)}\n")
        if self.author:
            print(f"Author: {self.dim(self.author)}")
        if self._subcommands:
            print(self.bold("Commands:"))
            for cname, sub in self._subcommands.items():
                print(f"  {self.cyan(cname.ljust(18))} {self.dim(sub.description)}")
            print("")
        print(self.bold("Options:"))
        if self._flags_def:
            for opt in self._flags_def.values():
                short_str = f"-{opt.short}, " if opt.short else "    "
                flag_col = f"  {short_str}--{opt.name}"
                if opt.kind != "bool":
                    flag_col += f" <{opt.kind}>"
                default_info = (
                    f" (default: {json.dumps(opt.default_val)})"
                    if opt.default_val not in ("", False, None, [])
                    else ""
                )
                print(f"{flag_col.ljust(30)} {opt.desc}{self.dim(default_info)}")
        print(f"  {'-h, --help'.ljust(28)} Show this help message")
        print(f"  {'-V, --version'.ljust(28)} Show version number\n")

    print_help = printHelp

    # ------------------------------------------------------------------
    # Styling & Print helpers
    # ------------------------------------------------------------------

    def _style(self, text: object, fn: Callable[[object], str]) -> str:
        s = str(text)
        return s if self.no_color else fn(s)

    def bold(self, text: object) -> str:
        return self._style(text, Ansi.bold)

    def dim(self, text: object) -> str:
        return self._style(text, Ansi.dim)

    def red(self, text: object) -> str:
        return self._style(text, Ansi.red)

    def green(self, text: object) -> str:
        return self._style(text, Ansi.green)

    def yellow(self, text: object) -> str:
        return self._style(text, Ansi.yellow)

    def cyan(self, text: object) -> str:
        return self._style(text, Ansi.cyan)

    def magenta(self, text: object) -> str:
        return self._style(text, Ansi.magenta)

    def println(self, msg: object = "") -> None:
        if not self.silent_mode:
            print(msg)

    def info(self, msg: object) -> None:
        if not self.silent_mode and self.log_level <= LogLevel.INFO:
            prefix = "[INFO]" if self.no_color else Ansi.cyan("ℹ")
            print(f"{prefix} {msg}")

    def success(self, msg: object) -> None:
        if not self.silent_mode and self.log_level <= LogLevel.INFO:
            prefix = "[OK]" if self.no_color else Ansi.green("✓")
            print(f"{prefix} {msg}")

    def warn(self, msg: object) -> None:
        if not self.silent_mode and self.log_level <= LogLevel.WARN:
            prefix = "[WARN]" if self.no_color else Ansi.yellow("⚠")
            print(f"{prefix} {msg}")

    def error(self, msg: object) -> None:
        if self.log_level <= LogLevel.ERROR:
            prefix = "[ERR]" if self.no_color else Ansi.red("✖")
            print(f"{prefix} {msg}", file=sys.stderr)

    # ------------------------------------------------------------------
    # Rich UI widgets
    # ------------------------------------------------------------------

    def step(self, num: int, title: str) -> None:
        badge = f"[Step {num}]" if self.no_color else Ansi.bgCyan(Ansi.black(f" STEP {num} "))
        self.println(f"\n{badge} {self.bold(title)}")

    def divider(self, char: str = "─", width: int = 60) -> None:
        cols = min(width, shutil.get_terminal_size((80, 24)).columns)
        self.println(self.dim(char * cols))

    def banner(self, title: str, subtitle: str = "") -> None:
        cols = shutil.get_terminal_size((80, 24)).columns
        term_width = min(68, max(32, cols - 4))
        top = "┌" + ("─" * term_width) + "┐"
        bot = "└" + ("─" * term_width) + "┘"
        self.println(self.cyan(top))
        title_vis = f"  {title}"
        pad = max(0, term_width - len(title_vis))
        self.println(f"{self.cyan('│')}  {self.bold(title)}{' ' * pad}{self.cyan('│')}")
        if subtitle:
            sub_vis = f"  {subtitle}"
            sub_pad = max(0, term_width - len(sub_vis))
            self.println(f"{self.cyan('│')}  {self.dim(subtitle)}{' ' * sub_pad}{self.cyan('│')}")
        self.println(self.cyan(bot))

    def panel(self, title: str, content: str) -> None:
        cols = shutil.get_terminal_size((80, 24)).columns
        term_width = min(64, max(32, cols - 4))
        dashes = max(0, term_width - Ansi.stringWidth(title) - 4)
        top = f"┌─ {self.bold(title)} {'─' * dashes}┐"
        bot = f"└{'─' * term_width}┘"
        self.println(f"\n{self.cyan(top)}")
        for line in str(content).splitlines() or [""]:
            self.println(f"{self.cyan('│')} {line}")
        self.println(f"{self.cyan(bot)}\n")

    def card(self, title: str, content: str) -> None:
        self.panel(title, content)

    def printKv(self, data: dict[str, Any]) -> None:
        if not data:
            return
        max_len = max(Ansi.stringWidth(k) for k in data.keys())
        for k, val in data.items():
            padded = str(k).ljust(max_len)
            val_str = json.dumps(val) if isinstance(val, (dict, list)) else str(val)
            self.println(f"  {self.dim(padded)} : {self.bold(val_str)}")

    print_kv = printKv

    def table(self, headers: Sequence[str], rows: Sequence[Sequence[Any]]) -> None:
        if not headers and not rows:
            return
        col_count = max([len(headers), *(len(r) for r in rows)] or [0])
        col_widths = [0] * col_count
        hdr_widths = [0] * col_count
        for c in range(col_count):
            w = Ansi.stringWidth(headers[c]) if c < len(headers) else 0
            hdr_widths[c] = w
            col_widths[c] = w

        str_rows: list[list[str]] = []
        cell_widths: list[list[int]] = []
        for row in rows:
            s_row: list[str] = []
            w_row: list[int] = []
            for c in range(col_count):
                text = str(row[c]) if c < len(row) and row[c] is not None else ""
                w = Ansi.stringWidth(text)
                s_row.append(text)
                w_row.append(w)
                if w > col_widths[c]:
                    col_widths[c] = w
            str_rows.append(s_row)
            cell_widths.append(w_row)

        col_widths = [w + 2 for w in col_widths]

        def _build_row(cells: Sequence[str], widths: Sequence[int], is_hdr: bool = False) -> str:
            parts = ["│"]
            for c in range(col_count):
                text = cells[c] if c < len(cells) else ""
                pad_len = col_widths[c] - (widths[c] if c < len(widths) else 0)
                content = self.bold(text) if is_hdr else text
                parts.append(f" {content}{' ' * max(0, pad_len - 1)}│")
            return "".join(parts)

        top = "┌" + "┬".join("─" * w for w in col_widths) + "┐"
        mid = "├" + "┼".join("─" * w for w in col_widths) + "┤"
        bot = "└" + "┴".join("─" * w for w in col_widths) + "┘"

        self.println(self.cyan(top))
        if headers:
            self.println(_build_row(list(headers), hdr_widths, True))
            self.println(self.cyan(mid))
        for s_row, w_row in zip(str_rows, cell_widths):
            self.println(_build_row(s_row, w_row, False))
        self.println(self.cyan(bot))

    def progressBar(self, current: float, total: float, label: str = "", width: int = 30) -> None:
        if self.silent_mode:
            return
        ratio = max(0.0, min(1.0, current / total if total > 0 else 0.0))
        filled = round(ratio * width)
        empty = width - filled
        pct = f"{ratio * 100:.1f}"
        bar = (
            f"[{'#' * filled}{'-' * empty}]"
            if self.no_color
            else f"[{Ansi.green('█' * filled)}{Ansi.dim('░' * empty)}]"
        )
        lbl = f"{self.bold(label)}: " if label else ""
        sys.stdout.write(f"\r{lbl}{bar} {pct}% ({current}/{total})")
        if current >= total:
            sys.stdout.write("\n")
        sys.stdout.flush()

    progress_bar = progressBar

    def sparkline(self, values: Sequence[float]) -> str:
        if not values:
            return ""
        glyphs = [" ", "▂", "▃", "▄", "▅", "▆", "▇", "█"]
        lo = min(values)
        hi = max(values)
        rng = hi - lo
        out: list[str] = []
        for v in values:
            if rng == 0:
                out.append(glyphs[3])
            else:
                norm = max(0.0, min(1.0, (v - lo) / rng))
                idx = min(len(glyphs) - 1, int(norm * len(glyphs)))
                out.append(glyphs[idx])
        return "".join(out)

    def barChart(self, title: str, data: dict[str, float], max_bar_width: int = 30) -> None:
        self.println(f"\n{self.bold(title)}")
        if not data:
            return
        max_val = max(max(data.values()), 1)
        max_key_len = max(Ansi.stringWidth(k) for k in data.keys())
        for k, val in data.items():
            ratio = max(0.0, min(1.0, val / max_val))
            bar_len = round(ratio * max_bar_width)
            bar = self.cyan("█" * bar_len)
            self.println(f"  {self.dim(str(k).ljust(max_key_len))} │ {bar} {self.bold(val)}")
        self.println("")

    bar_chart = barChart

    def gauge(self, label: str, value: float, max_val: float, unit: str = "") -> None:
        ratio = max(0.0, min(1.0, value / max_val if max_val > 0 else 0.0))
        width = 20
        filled = round(ratio * width)
        empty = width - filled
        pct = f"{ratio * 100:.1f}"
        kind = AlertKind.SUCCESS
        text = "OK"
        if ratio >= 0.9:
            kind = AlertKind.CAUTION
            text = "CRITICAL"
        elif ratio >= 0.75:
            kind = AlertKind.WARNING
            text = "WARN"
        badge_str = self.badge("STATUS", text, kind)
        bar = (
            f"[{'#' * filled}{'-' * empty}]"
            if self.no_color
            else f"[{Ansi.cyan('█' * filled)}{Ansi.dim('░' * empty)}]"
        )
        unit_str = f" {unit}" if unit else ""
        self.println(f"  {self.bold(label)}: {bar} {value}/{max_val}{unit_str} ({pct}%) {badge_str}")

    def tree(self, root: TreeNode, prefix: str = "", is_last: bool = True) -> None:
        if not prefix:
            self.println(self.bold(self.cyan(root.label)))
        else:
            branch = "└── " if is_last else "├── "
            self.println(f"{self.dim(prefix + branch)}{root.label}")
        next_prefix = prefix + ("    " if is_last else "│   ")
        for idx, child in enumerate(root.children):
            self.tree(child, next_prefix, idx == len(root.children) - 1)

    def badge(self, prefix: str, text: str, kind: AlertKind = AlertKind.INFO) -> str:
        if self.no_color:
            return f"[{prefix}: {text}]"
        style = Ansi.BG_CYAN + Ansi.BLACK
        if kind == AlertKind.SUCCESS:
            style = Ansi.BG_GREEN + Ansi.BLACK
        elif kind == AlertKind.WARNING:
            style = Ansi.BG_YELLOW + Ansi.BLACK
        elif kind == AlertKind.CAUTION:
            style = Ansi.BG_RED + Ansi.WHITE
        elif kind == AlertKind.TIP:
            style = Ansi.BG_MAGENTA + Ansi.WHITE
        return f"{Ansi.style(f' {prefix} ', Ansi.BG_GRAY + Ansi.WHITE)}{Ansi.style(f' {text} ', style)}"

    def alert(self, kind: AlertKind | str, title: str, message: str) -> None:
        k = AlertKind(kind) if isinstance(kind, str) else kind
        tag = "[NOTE]"
        color_fn = self.cyan
        if k == AlertKind.SUCCESS:
            tag = "[SUCCESS]"
            color_fn = self.green
        elif k == AlertKind.WARNING:
            tag = "[WARNING]"
            color_fn = self.yellow
        elif k == AlertKind.CAUTION:
            tag = "[CAUTION]"
            color_fn = self.red
        elif k == AlertKind.TIP:
            tag = "[TIP]"
            color_fn = self.magenta
        badge = tag if self.no_color else color_fn(self.bold(f" {tag} "))
        self.println(f"\n{badge} {self.bold(title)}")
        self.println(f"  {self.dim(message)}\n")

    def taskItem(self, name: str, status: TaskStatus | str, duration_ms: float = 0) -> None:
        st = TaskStatus(status) if isinstance(status, str) else status
        icon = "○"
        status_text = ""
        if st == TaskStatus.DONE:
            icon = self.green("✓")
            status_text = self.dim(f"({int(duration_ms)} ms)") if duration_ms > 0 else ""
        elif st == TaskStatus.RUNNING:
            icon = self.cyan("⏳")
            status_text = self.dim("...")
        elif st == TaskStatus.FAILED:
            icon = self.red("✖")
            dur = self.dim(f"({int(duration_ms)} ms)") if duration_ms > 0 else ""
            status_text = f"{self.red('[FAILED]')} {dur}".strip()
        elif st == TaskStatus.SKIPPED:
            icon = self.dim("↷")
            status_text = self.dim("[SKIPPED]")
        self.println(f"  {icon} {name} {status_text}".rstrip())

    task_item = taskItem

    def tableToCsv(self, headers: Sequence[str], rows: Sequence[Sequence[Any]]) -> str:
        def _esc(val: Any) -> str:
            s = "" if val is None else str(val)
            if "," in s or '"' in s or "\n" in s:
                return '"' + s.replace('"', '""') + '"'
            return s

        lines = [",".join(_esc(h) for h in headers)]
        for r in rows:
            lines.append(",".join(_esc(c) for c in r))
        return "\n".join(lines)

    table_to_csv = tableToCsv

    def tableToMarkdown(self, headers: Sequence[str], rows: Sequence[Sequence[Any]]) -> str:
        col_count = max([len(headers), *(len(r) for r in rows)] or [0])
        lines = [
            "| " + " | ".join(str(h or "") for h in headers) + " |",
            "| " + " | ".join(["---"] * col_count) + " |",
        ]
        for r in rows:
            lines.append("| " + " | ".join("" if c is None else str(c) for c in r) + " |")
        return "\n".join(lines)

    table_to_markdown = tableToMarkdown

    def tableToJson(self, headers: Sequence[str], rows: Sequence[Sequence[Any]]) -> str:
        objs = []
        for row in rows:
            obj: dict[str, Any] = {}
            for idx, h in enumerate(headers):
                obj[h] = row[idx] if idx < len(row) else None
            objs.append(obj)
        return json.dumps(objs, indent=2)

    table_to_json = tableToJson

    def jsonHighlight(self, json_str: str) -> str:
        if self.no_color:
            return json_str

        def _repl(m: re.Match[str]) -> str:
            tok = m.group(0)
            if tok.startswith('"'):
                if tok.rstrip().endswith(":"):
                    return Ansi.cyan(tok)
                return Ansi.green(tok)
            if tok in ("true", "false"):
                return Ansi.yellow(tok)
            if tok == "null":
                return Ansi.dim(tok)
            return Ansi.magenta(tok)

        return _JSON_TOKEN_RE.sub(_repl, json_str)

    json_highlight = jsonHighlight

    def newPipeline(self, title: str) -> Pipeline:
        return Pipeline(title, no_color=self.no_color)

    new_pipeline = newPipeline

    def resetTimer(self) -> None:
        self._bench_start = time.perf_counter()

    reset_timer = resetTimer

    def elapsedMs(self) -> float:
        return round((time.perf_counter() - self._bench_start) * 1000.0, 2)

    elapsed_ms = elapsedMs

    # ------------------------------------------------------------------
    # Interactive Prompts (safe non-TTY / EOF fallback)
    # ------------------------------------------------------------------

    def prompt(self, question: str, default_val: str = "") -> str:
        if not sys.stdin.isatty():
            return default_val
        suffix = f" [{default_val}]" if default_val else ""
        try:
            ans = input(f"{self.cyan('?')} {question}{suffix}: ").strip()
            return ans if ans else default_val
        except (EOFError, KeyboardInterrupt):
            return default_val

    def confirm(self, question: str, default_yes: bool = False) -> bool:
        if not sys.stdin.isatty():
            return default_yes
        hint = "Y/n" if default_yes else "y/N"
        try:
            ans = input(f"{self.cyan('?')} {question} ({hint}): ").strip().lower()
            if not ans:
                return default_yes
            return ans in ("y", "yes", "1", "true")
        except (EOFError, KeyboardInterrupt):
            return default_yes

    def select(self, title: str, options: Sequence[str], default_index: int = 0) -> int:
        if not options:
            return -1
        if not sys.stdin.isatty():
            return min(max(0, default_index), len(options) - 1)
        self.println(f"\n{self.bold(title)}")
        for idx, opt in enumerate(options, start=1):
            marker = "*" if (idx - 1) == default_index else " "
            self.println(f"  {marker} [{idx}] {opt}")
        try:
            raw = input(f"{self.cyan('?')} Select number [{default_index + 1}]: ").strip()
            if not raw:
                return min(max(0, default_index), len(options) - 1)
            picked = int(raw) - 1
            if 0 <= picked < len(options):
                return picked
        except (ValueError, EOFError, KeyboardInterrupt):
            pass
        return min(max(0, default_index), len(options) - 1)

    def fuzzySelect(self, title: str, options: Sequence[str]) -> str | None:
        if not options:
            return None
        if not sys.stdin.isatty():
            return options[0]
        idx = self.select(title, options, 0)
        return options[idx] if 0 <= idx < len(options) else None

    fuzzy_select = fuzzySelect

    # ------------------------------------------------------------------
    # Smart Output
    # ------------------------------------------------------------------

    def output(
        self,
        data: Any,
        options: dict[str, Any] | None = None,
        *,
        format: str | None = None,
        title: str | None = None,
    ) -> None:
        fmt = format or (options.get("format") if options else None)
        ttl = title or (options.get("title") if options else None)
        is_json = self.getFlagBool("json") or fmt == "json"
        is_piped = not sys.stdout.isatty()
        if is_json or (is_piped and fmt not in ("text", "markdown")):
            print(json.dumps(data, indent=2, default=str))
            return
        if ttl:
            self.println(f"\n{self.bold(self.cyan(ttl))}")
        if isinstance(data, list):
            if not data:
                self.println(self.dim("(empty dataset)"))
                return
            if isinstance(data[0], dict):
                headers = list(data[0].keys())
                rows = [[item.get(h, "") if isinstance(item, dict) else "" for h in headers] for item in data]
                self.table(headers, rows)
            else:
                for item in data:
                    self.println(f"  • {item}")
        elif isinstance(data, dict):
            self.printKv(data)
        else:
            self.println(str(data))
