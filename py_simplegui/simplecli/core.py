"""Core `SimpleCLI` application builder, flag parser, and terminal UI widgets."""

from __future__ import annotations

import asyncio
import difflib
import inspect
import json
import os
import re
import secrets
import shutil
import sys
import threading
import time
import traceback
import zipapp
from pathlib import Path
from typing import Any, Callable, Sequence

from .ansi import Ansi
from .client import BackendClient, createApiClient
from .config import ConfigStore
from .logger import Logger
from .pipeline import Pipeline
from .prompts import Prompts
from .redis_client import NamespacedRedis
from .sys_utils import Sys
from .types import AlertKind, FilePickerOptions, FlagOption, FormField, LogLevel, PathMode, TaskStatus, TreeNode


class _SpinnerHandle:
    """Animated terminal spinner on TTY, clean single-line status on non-TTY."""

    _FRAMES = ("⠋", "⠙", "⠹", "⠸", "⠼", "⠴", "⠦", "⠧", "⠇", "⠏")

    def __init__(self, text: str, no_color: bool = False) -> None:
        self.text = str(text)
        self.no_color = no_color
        self._stop_ev = threading.Event()
        self._thread: threading.Thread | None = None
        self._active = True
        if sys.stdout.isatty():
            self._thread = threading.Thread(target=self._run, daemon=True)
            self._thread.start()

    def _run(self) -> None:
        idx = 0
        while not self._stop_ev.is_set():
            frame = self._FRAMES[idx % len(self._FRAMES)]
            prefix = frame if self.no_color else Ansi.cyan(frame)
            sys.stdout.write(f"\r\x1b[2K{prefix} {self.text}")
            sys.stdout.flush()
            idx += 1
            time.sleep(0.08)

    def update(self, text: str) -> "_SpinnerHandle":
        self.text = str(text)
        return self

    def _finish(self, symbol: str, text: str | None = None) -> None:
        if not self._active:
            return
        self._active = False
        self._stop_ev.set()
        if self._thread is not None:
            self._thread.join(timeout=0.3)
        msg = self.text if text is None else str(text)
        if sys.stdout.isatty():
            sys.stdout.write(f"\r\x1b[2K{symbol} {msg}\n")
            sys.stdout.flush()
        else:
            print(f"{symbol} {msg}")

    def succeed(self, text: str | None = None) -> None:
        sym = "[OK]" if self.no_color else Ansi.green("✓")
        self._finish(sym, text)

    def fail(self, text: str | None = None) -> None:
        sym = "[FAILED]" if self.no_color else Ansi.red("✖")
        self._finish(sym, text)

    def stop(self) -> None:
        if not self._active:
            return
        self._active = False
        self._stop_ev.set()
        if self._thread is not None:
            self._thread.join(timeout=0.3)
        if sys.stdout.isatty():
            sys.stdout.write("\r\x1b[2K")
            sys.stdout.flush()

    def __enter__(self) -> "_SpinnerHandle":
        return self

    def __exit__(self, exc_type: Any, exc: Any, *_: Any) -> None:
        if exc_type is not None:
            self.fail(f"{self.text}: {exc}")
        else:
            self.succeed()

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
        self._state: dict[str, str] = {}
        self.logger: Logger = Logger(level=self.log_level, no_color=self.no_color)
        self._config_store: ConfigStore | None = None
        self._default_api_client: BackendClient | None = None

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
            self.logger.setLevel(LogLevel.DEBUG)
        return self

    set_debug = setDebug

    def setNoColor(self, no_color: bool) -> "SimpleCLI":
        self.no_color = bool(no_color)
        self.logger.setNoColor(self.no_color)
        return self

    set_no_color = setNoColor

    def setSilent(self, silent: bool) -> "SimpleCLI":
        self.silent_mode = bool(silent)
        if self.silent_mode:
            self.log_level = LogLevel.SILENT
            self.logger.setLevel(LogLevel.SILENT)
        return self

    set_silent = setSilent

    def setLogLevel(self, level: LogLevel | str) -> "SimpleCLI":
        self.logger.setLevel(level)
        self.log_level = self.logger.getLevel()
        return self

    set_log_level = setLogLevel

    def setLogFile(self, file_path: str | None) -> "SimpleCLI":
        self.logger.setLogFile(file_path)
        return self

    set_log_file = setLogFile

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

    def getSubcommands(self) -> dict[str, "SimpleCLI"]:
        return dict(self._subcommands)

    get_subcommands = getSubcommands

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

        # Built-in --completion <shell> and `completion <shell>` support
        if "--completion" in root_meta_scan and "completion" not in self._flags_def:
            idx_c = root_meta_scan.index("--completion")
            shell = root_meta_scan[idx_c + 1] if idx_c + 1 < len(root_meta_scan) else "zsh"
            print(self.generateCompletions(shell))
            return False
        for tok in root_meta_scan:
            if tok.startswith("--completion=") and "completion" not in self._flags_def:
                print(self.generateCompletions(tok.split("=", 1)[1] or "zsh"))
                return False
        if (
            args
            and args[0] == "completion"
            and "completion" not in self._subcommands
            and len(args) <= 2
        ):
            shell = args[1] if len(args) >= 2 else "zsh"
            print(self.generateCompletions(shell))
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

    # ------------------------------------------------------------------
    # Full Bun SimpleCLI Parity: Execution, Errors, Styling, Widgets,
    # Prompts, State, Config, Redis, HTTP Client, Docs, Completions, zipapp
    # ------------------------------------------------------------------

    def run(self, raw_args: Sequence[str] | None = None) -> bool:
        args = list(raw_args) if raw_args is not None else sys.argv[1:]
        if not self.parseArgs(args):
            return False
        if self._subcommand_dispatch is not None:
            sub_name, rest = self._subcommand_dispatch
            sub = self._subcommands.get(sub_name)
            if sub is not None:
                return sub.run(rest)
        if self._action_handler is not None:
            res = self._action_handler(self.getAllFlags(), self.getPositionalArgs())
            if inspect.isawaitable(res):
                asyncio.run(res)
        return True

    def formatError(self, err: BaseException | object) -> str:
        if isinstance(err, BaseException):
            head = f"{type(err).__name__}: {err}"
            if self.debug_mode:
                tb = "".join(traceback.format_exception(type(err), err, err.__traceback__)).rstrip()
                return self.red(tb) if not self.no_color else tb
            return self.red(f"✖ {head}") if not self.no_color else f"[ERROR] {head}"
        msg = str(err)
        return self.red(f"✖ {msg}") if not self.no_color else f"[ERROR] {msg}"

    format_error = formatError

    def handleErrors(self) -> "SimpleCLI":
        prev = sys.excepthook

        def _hook(exc_type: type[BaseException], exc_val: BaseException, exc_tb: Any) -> None:
            if issubclass(exc_type, KeyboardInterrupt):
                print("\nCancelled.", file=sys.stderr)
                return
            if self.debug_mode:
                prev(exc_type, exc_val, exc_tb)
                return
            print(self.formatError(exc_val), file=sys.stderr)

        sys.excepthook = _hook
        return self

    handle_errors = handleErrors

    def print(self, msg: object = "", end: str = "") -> None:
        sys.stdout.write(f"{msg}{end}")
        sys.stdout.flush()

    def italic(self, msg: object) -> str:
        return str(msg) if self.no_color else Ansi.italic(msg)

    def underline(self, msg: object) -> str:
        return str(msg) if self.no_color else Ansi.underline(msg)

    def inverse(self, msg: object) -> str:
        return str(msg) if self.no_color else Ansi.inverse(msg)

    def strike(self, msg: object) -> str:
        return str(msg) if self.no_color else Ansi.strike(msg)

    def black(self, msg: object) -> str:
        return str(msg) if self.no_color else Ansi.black(msg)

    def blue(self, msg: object) -> str:
        return str(msg) if self.no_color else Ansi.blue(msg)

    def white(self, msg: object) -> str:
        return str(msg) if self.no_color else Ansi.white(msg)

    def gray(self, msg: object) -> str:
        return str(msg) if self.no_color else Ansi.gray(msg)

    def brightRed(self, msg: object) -> str:
        return str(msg) if self.no_color else Ansi.brightRed(msg)

    bright_red = brightRed

    def brightGreen(self, msg: object) -> str:
        return str(msg) if self.no_color else Ansi.brightGreen(msg)

    bright_green = brightGreen

    def brightYellow(self, msg: object) -> str:
        return str(msg) if self.no_color else Ansi.brightYellow(msg)

    bright_yellow = brightYellow

    def brightBlue(self, msg: object) -> str:
        return str(msg) if self.no_color else Ansi.brightBlue(msg)

    bright_blue = brightBlue

    def brightMagenta(self, msg: object) -> str:
        return str(msg) if self.no_color else Ansi.brightMagenta(msg)

    bright_magenta = brightMagenta

    def brightCyan(self, msg: object) -> str:
        return str(msg) if self.no_color else Ansi.brightCyan(msg)

    bright_cyan = brightCyan

    def brightWhite(self, msg: object) -> str:
        return str(msg) if self.no_color else Ansi.brightWhite(msg)

    bright_white = brightWhite

    def rgb(self, r: int, g: int, b: int, msg: object) -> str:
        return str(msg) if self.no_color else Ansi.rgb(r, g, b, msg)

    def hex(self, hex_color: str, msg: object) -> str:
        return str(msg) if self.no_color else Ansi.hex(hex_color, msg)

    def hsl(self, h: float, s: float, l: float, msg: object) -> str:
        return str(msg) if self.no_color else Ansi.hsl(h, s, l, msg)

    def trace(self, msg: object, *args: Any) -> None:
        self.logger.trace(msg, *args)

    def debug(self, msg: object, *args: Any) -> None:
        self.logger.debug(msg, *args)

    def fatal(self, msg: object, *args: Any) -> None:
        self.logger.fatal(msg, *args)

    def elapsedSeconds(self) -> float:
        return round(time.perf_counter() - self._bench_start, 3)

    elapsed_seconds = elapsedSeconds

    def spinner(self, text: str = "Working...") -> _SpinnerHandle:
        return _SpinnerHandle(text, no_color=self.no_color)

    def diffText(self, old_text: str, new_text: str) -> str:
        old_lines = str(old_text).splitlines()
        new_lines = str(new_text).splitlines()
        diff_lines = list(difflib.unified_diff(old_lines, new_lines, fromfile="old", tofile="new", lineterm=""))
        out: list[str] = []
        for ln in diff_lines:
            if self.no_color:
                out.append(ln)
            elif ln.startswith("+++") or ln.startswith("---"):
                out.append(Ansi.bold(ln))
            elif ln.startswith("@@"):
                out.append(Ansi.cyan(ln))
            elif ln.startswith("+"):
                out.append(Ansi.green(ln))
            elif ln.startswith("-"):
                out.append(Ansi.red(ln))
            else:
                out.append(ln)
        return "\n".join(out)

    diff_text = diffText

    def diff(self, old_text: str, new_text: str) -> None:
        rendered = self.diffText(old_text, new_text)
        if rendered:
            self.println(rendered)

    def renderMarkdown(self, markdown_text: str) -> str:
        out: list[str] = []
        for raw in str(markdown_text).splitlines():
            line = raw
            if line.startswith("### "):
                out.append(self.bold(self.cyan(line[4:])))
            elif line.startswith("## "):
                out.append(self.bold(self.cyan(line[3:])))
            elif line.startswith("# "):
                out.append(self.bold(self.magenta(line[2:].upper())))
            elif re.match(r"^\s*[-*]\s+", line):
                item = re.sub(r"^\s*[-*]\s+", "", line)
                out.append(f"  {self.cyan('•')} {self._format_md_inline(item)}")
            elif line.startswith("> "):
                out.append(f"{self.dim('│')} {self.italic(self._format_md_inline(line[2:]))}")
            elif re.match(r"^-{3,}$", line.strip()):
                out.append(self.dim("─" * 50))
            else:
                out.append(self._format_md_inline(line))
        rendered = "\n".join(out)
        self.println(rendered)
        return rendered

    render_markdown = renderMarkdown

    def _format_md_inline(self, text: str) -> str:
        if self.no_color:
            return text
        t = re.sub(r"`([^`]+)`", lambda m: Ansi.cyan(m.group(1)), text)
        t = re.sub(r"\*\*([^*]+)\*\*", lambda m: Ansi.bold(m.group(1)), t)
        return t

    # Extended prompts (preserving `select() -> int` for existing cli_apps)
    def selectChoice(self, title: str, options: Sequence[str], default_choice: int | str = 0) -> str:
        return Prompts.select(title, options, default_choice)

    select_choice = selectChoice

    def promptPassword(self, message: str, mask_char: str = "*") -> str:
        return Prompts.promptPassword(message, mask_char=mask_char)

    prompt_password = promptPassword

    def promptEmail(self, message: str, default_val: str = "") -> str:
        return Prompts.promptEmail(message, default_val)

    prompt_email = promptEmail

    def promptUrl(self, message: str, default_val: str = "") -> str:
        return Prompts.promptUrl(message, default_val)

    prompt_url = promptUrl

    def promptNumber(
        self,
        message: str,
        min_val: float | None = None,
        max_val: float | None = None,
        default_val: float | None = None,
    ) -> float:
        return Prompts.promptNumber(message, min_val=min_val, max_val=max_val, default_val=default_val)

    prompt_number = promptNumber

    def multiSelect(
        self,
        message: str,
        choices: Sequence[str],
        defaults: Sequence[int | str] | None = None,
    ) -> list[str]:
        return Prompts.multiSelect(message, choices, defaults=defaults)

    multi_select = multiSelect

    def promptPath(self, message: str, mode: PathMode | str = PathMode.ANY, default_val: str = "") -> str:
        return Prompts.promptPath(message, mode=mode, default_val=default_val)

    prompt_path = promptPath

    def form(self, title: str, fields: Sequence[FormField | dict[str, Any]]) -> dict[str, Any]:
        return Prompts.form(title, fields)

    def filePicker(
        self,
        message: str = "Select a file",
        options: FilePickerOptions | dict[str, Any] | None = None,
    ) -> str:
        return Prompts.filePicker(message, options)

    file_picker = filePicker

    # State & ConfigStore
    @property
    def config(self) -> ConfigStore:
        if self._config_store is None:
            self._config_store = ConfigStore(self.app_name)
        return self._config_store

    def setState(self, key: str, value: Any) -> "SimpleCLI":
        self._state[str(key)] = str(value)
        return self

    set_state = setState

    def getState(self, key: str, default_val: str = "") -> str:
        return self._state.get(str(key), default_val)

    get_state = getState

    def getAllState(self) -> dict[str, str]:
        return dict(self._state)

    get_all_state = getAllState

    def getAppStateFile(self, filename: str = "state.json") -> str:
        slug = re.sub(r"[^a-zA-Z0-9_-]", "_", self.app_name).lower()
        xdg = os.environ.get("XDG_STATE_HOME") or str(Path.home() / ".local" / "state")
        return str((Path(xdg) / slug / filename).resolve())

    get_app_state_file = getAppStateFile

    def saveState(self, file_path: str | None = None) -> str:
        target = Path(Sys.expandTilde(file_path or self.getAppStateFile()))
        target.parent.mkdir(parents=True, exist_ok=True)
        try:
            os.chmod(target.parent, 0o700)
        except OSError:
            pass
        tmp = target.parent / f".{target.name}.{secrets.token_hex(6)}.tmp"
        fd = os.open(str(tmp), os.O_WRONLY | os.O_CREAT | os.O_TRUNC, 0o600)
        try:
            with os.fdopen(fd, "w", encoding="utf-8") as fh:
                fh.write(json.dumps(self._state, indent=2))
            os.replace(tmp, target)
            try:
                os.chmod(target, 0o600)
            except OSError:
                pass
        except Exception:
            try:
                tmp.unlink(missing_ok=True)
            except OSError:
                pass
            raise
        return str(target)

    save_state = saveState

    def loadState(self, file_path: str | None = None) -> dict[str, str]:
        target = Path(Sys.expandTilde(file_path or self.getAppStateFile()))
        if not target.exists():
            return dict(self._state)
        try:
            parsed = json.loads(target.read_text(encoding="utf-8"))
            if isinstance(parsed, dict):
                self._state = {str(k): str(v) for k, v in parsed.items()}
        except Exception:
            pass
        return dict(self._state)

    load_state = loadState

    # Redis & HTTP Client Integration
    def redis(self, namespace: str | None = None, **opts: Any) -> NamespacedRedis:
        ns = namespace or re.sub(r"[^a-zA-Z0-9_-]", "_", self.app_name).lower()
        return NamespacedRedis(namespace=ns, **opts)

    def api(self, base_url_or_options: str | dict[str, Any] = "", **kwargs: Any) -> BackendClient:
        if not base_url_or_options and not kwargs and self._default_api_client is not None:
            return self._default_api_client
        cli = createApiClient(base_url_or_options, **kwargs)
        if self._default_api_client is None:
            self._default_api_client = cli
        return cli

    client = api

    def httpGet(self, url: str, **opts: Any) -> Any:
        return self.api().get(url, **opts)

    http_get = httpGet

    def httpPost(self, url: str, body: Any = None, **opts: Any) -> Any:
        return self.api().post(url, body=body, **opts)

    http_post = httpPost

    def httpRequest(self, method: str, url: str, **opts: Any) -> Any:
        return self.api().request(method, url, **opts)

    http_request = httpRequest

    def httpGetJson(self, url: str, **opts: Any) -> Any:
        return self.api().getJson(url, **opts)

    http_get_json = httpGetJson

    def httpPostJson(self, url: str, body: Any = None, **opts: Any) -> Any:
        return self.api().postJson(url, body=body, **opts)

    http_post_json = httpPostJson

    def httpPutJson(self, url: str, body: Any = None, **opts: Any) -> Any:
        return self.api().putJson(url, body=body, **opts)

    http_put_json = httpPutJson

    def httpPatchJson(self, url: str, body: Any = None, **opts: Any) -> Any:
        return self.api().patchJson(url, body=body, **opts)

    http_patch_json = httpPatchJson

    def httpDeleteJson(self, url: str, body: Any = None, **opts: Any) -> Any:
        return self.api().deleteJson(url, body=body, **opts)

    http_delete_json = httpDeleteJson

    def downloadFile(self, url: str, dest_path: str, **opts: Any) -> str:
        return self.api().download(url, dest_path, **opts)

    download_file = downloadFile

    # Sys Convenience Delegates
    def which(self, bin_name: str) -> str | None:
        return Sys.which(bin_name)

    def hasBinary(self, bin_name: str) -> bool:
        return Sys.hasBinary(bin_name)

    has_binary = hasBinary

    def sleep(self, ms: float) -> None:
        Sys.sleep(ms)

    def readFile(self, file_path: str) -> str:
        return Sys.readText(file_path)

    read_file = readFile
    readFileSync = readFile
    read_file_sync = readFile

    def readJson(self, file_path: str, fallback: Any = None) -> Any:
        return Sys.readJson(file_path, fallback=fallback)

    read_json = readJson

    def writeFile(self, file_path: str, data: str | bytes | bytearray) -> str:
        return Sys.write(file_path, data)

    write_file = writeFile

    def writeJson(self, file_path: str, data: Any, indent: int = 2) -> str:
        return Sys.writeJson(file_path, data, indent=indent)

    write_json = writeJson

    def measure(self, fn: Callable[[], Any]) -> Any:
        return Sys.measure(fn)

    def measureAsync(self, fn: Callable[[], Any]) -> Any:
        return Sys.measureAsync(fn)

    measure_async = measureAsync

    def serveStatic(self, directory: str, port: int = 0, hostname: str = "127.0.0.1") -> Any:
        return Sys.serveStatic(directory, port=port, hostname=hostname)

    serve_static = serveStatic

    def serveJson(self, routes_or_handler: Any, port: int = 0, hostname: str = "127.0.0.1") -> Any:
        return Sys.serveJson(routes_or_handler, port=port, hostname=hostname)

    serve_json = serveJson

    def waitForPort(self, host: str, port: int, timeout_ms: float = 10_000.0, interval_ms: float = 150.0) -> bool:
        return Sys.waitForPort(host, port, timeout_ms=timeout_ms, interval_ms=interval_ms)

    wait_for_port = waitForPort

    def waitForHttp(self, url: str, timeout_ms: float = 10_000.0, interval_ms: float = 200.0) -> bool:
        return Sys.waitForHttp(url, timeout_ms=timeout_ms, interval_ms=interval_ms)

    wait_for_http = waitForHttp

    # Shell Completions, Docs, Man Pages & Pure-Stdlib zipapp Bundling
    def generateCompletions(self, shell: str = "zsh") -> str:
        sh = str(shell or "zsh").strip().lower()
        cmd = re.sub(r"[^a-zA-Z0-9_-]", "_", self.app_name)
        flags = list(self._flags_def.values())
        subs = list(self._subcommands.items())

        if sh == "bash":
            flag_words = " ".join(f"--{f.name}" for f in flags) + " --help --version --completion"
            sub_words = " ".join(name for name, _ in subs)
            return (
                f"_{cmd}_completions() {{\n"
                f"  local cur=\"${{COMP_WORDS[COMP_CWORD]}}\"\n"
                f"  if [[ \"$cur\" == -* ]]; then\n"
                f"    COMPREPLY=( $(compgen -W \"{flag_words}\" -- \"$cur\") )\n"
                f"  else\n"
                f"    COMPREPLY=( $(compgen -W \"{sub_words} completion\" -- \"$cur\") )\n"
                f"  fi\n"
                f"}}\n"
                f"complete -F _{cmd}_completions {self.app_name}\n"
            )
        if sh == "fish":
            lines = [f"# fish completions for {self.app_name}"]
            for name, sub in subs:
                desc = (sub.description or name).replace("'", "\\'")
                lines.append(f"complete -c {self.app_name} -f -n '__fish_use_subcommand' -a '{name}' -d '{desc}'")
            lines.append(f"complete -c {self.app_name} -f -n '__fish_use_subcommand' -a 'completion' -d 'Generate shell completions'")
            for f in flags:
                desc = (f.desc or f.name).replace("'", "\\'")
                short_opt = f" -s {f.short}" if f.short else ""
                lines.append(f"complete -c {self.app_name}{short_opt} -l {f.name} -d '{desc}'")
            lines.append(f"complete -c {self.app_name} -s h -l help -d 'Show help'")
            lines.append(f"complete -c {self.app_name} -s V -l version -d 'Show version'")
            return "\n".join(lines) + "\n"

        # zsh (default)
        spec_lines: list[str] = []
        for f in flags:
            desc = (f.desc or f.name).replace("'", "")
            if f.short:
                spec_lines.append(f"    '(-{f.short} --{f.name})'{{-{f.short},--{f.name}}}'[{desc}]'")
            else:
                spec_lines.append(f"    '--{f.name}[{desc}]'")
        spec_lines.append("    '(-h --help)'{-h,--help}'[Show help]'")
        spec_lines.append("    '(-V --version)'{-V,--version}'[Show version]'")
        sub_lines = [f"    '{name}:{(sub.description or name).replace(chr(39), '')}'" for name, sub in subs]
        sub_lines.append("    'completion:Generate shell completions'")
        return (
            f"#compdef {self.app_name}\n"
            f"_{cmd}() {{\n"
            f"  local -a commands\n"
            f"  commands=(\n" + "\n".join(sub_lines) + "\n  )\n"
            f"  _arguments -C \\\n" + " \\\n".join(spec_lines) + " \\\n"
            f"    '1: :->command' '*::arg:->args'\n"
            f"  if [[ $state == command ]]; then\n"
            f"    _describe 'command' commands\n"
            f"  fi\n"
            f"}}\n"
            f"_{cmd} \"$@\"\n"
        )

    generate_completions = generateCompletions

    def generateMarkdownDocs(self) -> str:
        lines = [f"# {self.app_name}", "", f"**Version:** {self.version}", ""]
        if self.description:
            lines.extend([self.description, ""])
        if self.author:
            lines.extend([f"**Author:** {self.author}", ""])
        lines.extend(["## Usage", "", "```bash", f"{self.app_name} [options] [command]", "```", ""])
        if self._flags_def:
            lines.extend(["## Options", "", "| Flag | Type | Default | Description |", "| :--- | :--- | :--- | :--- |"])
            for f in self._flags_def.values():
                alias = f"`-{f.short}`, " if f.short else ""
                lines.append(f"| {alias}`--{f.name}` | `{f.kind}` | `{f.default_val}` | {f.desc} |")
            lines.append("")
        if self._subcommands:
            lines.extend(["## Commands", ""])
            for name, sub in self._subcommands.items():
                lines.append(f"### `{name}`")
                if sub.description:
                    lines.extend(["", sub.description])
                if sub._flags_def:
                    lines.extend(["", "| Flag | Type | Default | Description |", "| :--- | :--- | :--- | :--- |"])
                    for f in sub._flags_def.values():
                        alias = f"`-{f.short}`, " if f.short else ""
                        lines.append(f"| {alias}`--{f.name}` | `{f.kind}` | `{f.default_val}` | {f.desc} |")
                lines.append("")
        return "\n".join(lines).rstrip() + "\n"

    generate_markdown_docs = generateMarkdownDocs

    def generateManPage(self) -> str:
        upper = self.app_name.upper().replace('"', "")
        lines = [
            f'.TH "{upper}" "1" "" "{self.app_name} {self.version}" "User Commands"',
            ".SH NAME",
            f"{self.app_name} \\- {self.description or 'SimpleCLI application'}",
            ".SH SYNOPSIS",
            ".B " + self.app_name,
            "[OPTIONS] [COMMAND]",
        ]
        if self.description:
            lines.extend([".SH DESCRIPTION", self.description])
        if self._flags_def:
            lines.append(".SH OPTIONS")
            for f in self._flags_def.values():
                flag_lbl = f"\\-{f.short}, \\-\\-{f.name}" if f.short else f"\\-\\-{f.name}"
                lines.extend([".TP", f".B {flag_lbl}", f"{f.desc} (type: {f.kind}, default: {f.default_val})"])
        if self._subcommands:
            lines.append(".SH COMMANDS")
            for name, sub in self._subcommands.items():
                lines.extend([".TP", f".B {name}", sub.description or name])
        return "\n".join(lines) + "\n"

    generate_man_page = generateManPage

    @staticmethod
    def compileBinary(
        entry_path: str,
        output_path: str,
        *,
        interpreter: str = "/usr/bin/env python3",
        compressed: bool = True,
        main_entry: str | None = None,
    ) -> str:
        """Pure-stdlib executable packager using `zipapp` for directories or shebang copy for single `.py` files."""
        src = Path(Sys.expandTilde(entry_path))
        dest = Path(Sys.expandTilde(output_path))
        dest.parent.mkdir(parents=True, exist_ok=True)
        if src.is_dir():
            zipapp.create_archive(
                src,
                target=dest,
                interpreter=interpreter,
                main=main_entry,
                compressed=compressed,
            )
        else:
            body = src.read_text(encoding="utf-8")
            if not body.startswith("#!"):
                body = f"#!{interpreter}\n{body}"
            dest.write_text(body, encoding="utf-8")
        try:
            os.chmod(dest, 0o755)
        except OSError:
            pass
        return str(dest)

    compile_binary = compileBinary
    bundleZipApp = compileBinary
    bundle_zip_app = compileBinary
