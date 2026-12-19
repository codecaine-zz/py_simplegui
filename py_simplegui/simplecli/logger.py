"""Structured multi-level logger with ANSI colors and optional file streaming."""

from __future__ import annotations

import datetime as _dt
import json
import os
import sys
from pathlib import Path
from typing import Any

from .ansi import Ansi
from .types import LogLevel

_LEVEL_MAP: dict[str, LogLevel] = {
    "trace": LogLevel.TRACE,
    "debug": LogLevel.DEBUG,
    "info": LogLevel.INFO,
    "warn": LogLevel.WARN,
    "warning": LogLevel.WARN,
    "error": LogLevel.ERROR,
    "silent": LogLevel.SILENT,
}


class Logger:
    """Structured multi-level console and file logger with timestamped output."""

    def __init__(
        self,
        level: LogLevel | str = LogLevel.INFO,
        log_file: str | None = None,
        no_color: bool = False,
    ) -> None:
        self.level: LogLevel = LogLevel.INFO
        self.log_file: str | None = None
        self.no_color: bool = bool(no_color) or bool(os.environ.get("NO_COLOR"))
        self.setLevel(level)
        if log_file:
            self.setLogFile(log_file)

    def setLevel(self, level: LogLevel | str) -> "Logger":
        if isinstance(level, str):
            self.level = _LEVEL_MAP.get(level.strip().lower(), LogLevel.INFO)
        else:
            self.level = LogLevel(int(level))
        return self

    set_level = setLevel

    def getLevel(self) -> LogLevel:
        return self.level

    get_level = getLevel

    def setLogFile(self, file_path: str | None) -> "Logger":
        self.log_file = str(file_path) if file_path else None
        return self

    set_log_file = setLogFile

    def setNoColor(self, no_color: bool) -> "Logger":
        self.no_color = bool(no_color)
        return self

    set_no_color = setNoColor

    @staticmethod
    def _timestamp() -> str:
        now = _dt.datetime.now()
        ms = now.microsecond // 1000
        return f"{now.strftime('%Y-%m-%d %H:%M:%S')}.{ms:03d}"

    def _write(
        self,
        level: LogLevel,
        prefix: str,
        color_prefix: str,
        message: object,
        *args: Any,
    ) -> None:
        if self.level > level:
            return
        time_str = self._timestamp()
        extra = ""
        if args:
            parts: list[str] = []
            for a in args:
                if isinstance(a, (dict, list, tuple)):
                    try:
                        parts.append(json.dumps(a, default=str))
                    except Exception:
                        parts.append(str(a))
                else:
                    parts.append(str(a))
            extra = " " + " ".join(parts)

        msg_str = str(message)
        if self.no_color:
            console_msg = f"[{time_str}] [{prefix}] {msg_str}{extra}"
        else:
            console_msg = f"{Ansi.dim(f'[{time_str}]')} {color_prefix} {msg_str}{extra}"

        stream = sys.stderr if level >= LogLevel.WARN else sys.stdout
        print(console_msg, file=stream)

        if self.log_file:
            try:
                p = Path(self.log_file)
                p.parent.mkdir(parents=True, exist_ok=True)
                with open(p, "a", encoding="utf-8") as fh:
                    fh.write(f"[{time_str}] [{prefix}] {msg_str}{extra}\n")
            except OSError as exc:
                print(
                    f'[Logger Error] Failed writing to log file "{self.log_file}": {exc}',
                    file=sys.stderr,
                )

    def trace(self, message: object, *args: Any) -> None:
        tag = "[TRACE]" if self.no_color else Ansi.style(" TRACE ", Ansi.BG_MAGENTA + Ansi.WHITE)
        self._write(LogLevel.TRACE, "TRACE", tag, message, *args)

    def debug(self, message: object, *args: Any) -> None:
        tag = "[DEBUG]" if self.no_color else Ansi.style(" DEBUG ", Ansi.BG_BLUE + Ansi.WHITE)
        self._write(LogLevel.DEBUG, "DEBUG", tag, message, *args)

    def info(self, message: object, *args: Any) -> None:
        tag = "[INFO]" if self.no_color else Ansi.style(" INFO  ", Ansi.BG_CYAN + Ansi.BLACK)
        self._write(LogLevel.INFO, "INFO", tag, message, *args)

    def success(self, message: object, *args: Any) -> None:
        tag = "[SUCCESS]" if self.no_color else Ansi.style("   OK  ", Ansi.BG_GREEN + Ansi.BLACK)
        self._write(LogLevel.INFO, "SUCCESS", tag, message, *args)

    def warn(self, message: object, *args: Any) -> None:
        tag = "[WARN]" if self.no_color else Ansi.style(" WARN  ", Ansi.BG_YELLOW + Ansi.BLACK)
        self._write(LogLevel.WARN, "WARN", tag, message, *args)

    def error(self, message: object, *args: Any) -> None:
        tag = "[ERROR]" if self.no_color else Ansi.style(" ERROR ", Ansi.BG_RED + Ansi.WHITE)
        self._write(LogLevel.ERROR, "ERROR", tag, message, *args)

    def fatal(self, message: object, *args: Any) -> None:
        tag = "[FATAL]" if self.no_color else Ansi.style(" FATAL ", Ansi.BG_RED + Ansi.BOLD + Ansi.WHITE)
        self._write(LogLevel.ERROR, "FATAL", tag, message, *args)
        raise SystemExit(1)
