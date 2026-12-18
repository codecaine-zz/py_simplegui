"""Zero-dependency ANSI styling and terminal width helpers."""

from __future__ import annotations

import os
import re
import sys

_ANSI_RE = re.compile(r"\x1b\[[0-9;?]*[ -/]*[@-~]|\x1b\][^\x07\x1b]*(?:\x07|\x1b\\)")


def _no_color_env() -> bool:
    return bool(os.environ.get("NO_COLOR"))


class Ansi:
    ESC = "\x1b["
    RESET = "\x1b[0m"

    BOLD = "\x1b[1m"
    DIM = "\x1b[2m"
    ITALIC = "\x1b[3m"
    UNDERLINE = "\x1b[4m"
    INVERSE = "\x1b[7m"
    HIDDEN = "\x1b[8m"
    STRIKETHROUGH = "\x1b[9m"

    BLACK = "\x1b[30m"
    RED = "\x1b[31m"
    GREEN = "\x1b[32m"
    YELLOW = "\x1b[33m"
    BLUE = "\x1b[34m"
    MAGENTA = "\x1b[35m"
    CYAN = "\x1b[36m"
    WHITE = "\x1b[37m"
    GRAY = "\x1b[90m"

    BRIGHT_RED = "\x1b[91m"
    BRIGHT_GREEN = "\x1b[92m"
    BRIGHT_YELLOW = "\x1b[93m"
    BRIGHT_BLUE = "\x1b[94m"
    BRIGHT_MAGENTA = "\x1b[95m"
    BRIGHT_CYAN = "\x1b[96m"
    BRIGHT_WHITE = "\x1b[97m"

    BG_BLACK = "\x1b[40m"
    BG_RED = "\x1b[41m"
    BG_GREEN = "\x1b[42m"
    BG_YELLOW = "\x1b[43m"
    BG_BLUE = "\x1b[44m"
    BG_MAGENTA = "\x1b[45m"
    BG_CYAN = "\x1b[46m"
    BG_WHITE = "\x1b[47m"
    BG_GRAY = "\x1b[100m"

    @staticmethod
    def style(text: object, open_code: str, close_code: str = RESET) -> str:
        s = str(text)
        if _no_color_env():
            return s
        return f"{open_code}{s}{close_code}"

    @staticmethod
    def bold(text: object) -> str:
        return Ansi.style(text, Ansi.BOLD)

    @staticmethod
    def dim(text: object) -> str:
        return Ansi.style(text, Ansi.DIM)

    @staticmethod
    def italic(text: object) -> str:
        return Ansi.style(text, Ansi.ITALIC)

    @staticmethod
    def underline(text: object) -> str:
        return Ansi.style(text, Ansi.UNDERLINE)

    @staticmethod
    def inverse(text: object) -> str:
        return Ansi.style(text, Ansi.INVERSE)

    @staticmethod
    def strike(text: object) -> str:
        return Ansi.style(text, Ansi.STRIKETHROUGH)

    @staticmethod
    def black(text: object) -> str:
        return Ansi.style(text, Ansi.BLACK)

    @staticmethod
    def red(text: object) -> str:
        return Ansi.style(text, Ansi.RED)

    @staticmethod
    def green(text: object) -> str:
        return Ansi.style(text, Ansi.GREEN)

    @staticmethod
    def yellow(text: object) -> str:
        return Ansi.style(text, Ansi.YELLOW)

    @staticmethod
    def blue(text: object) -> str:
        return Ansi.style(text, Ansi.BLUE)

    @staticmethod
    def magenta(text: object) -> str:
        return Ansi.style(text, Ansi.MAGENTA)

    @staticmethod
    def cyan(text: object) -> str:
        return Ansi.style(text, Ansi.CYAN)

    @staticmethod
    def white(text: object) -> str:
        return Ansi.style(text, Ansi.WHITE)

    @staticmethod
    def gray(text: object) -> str:
        return Ansi.style(text, Ansi.GRAY)

    @staticmethod
    def bgCyan(text: object) -> str:
        return Ansi.style(text, Ansi.BG_CYAN)

    bg_cyan = bgCyan

    @staticmethod
    def stripAnsi(text: object) -> str:
        return _ANSI_RE.sub("", str(text))

    strip_ansi = stripAnsi

    @staticmethod
    def stringWidth(text: object) -> int:
        return len(Ansi.stripAnsi(text))

    string_width = stringWidth

    @staticmethod
    def clearLine() -> str:
        return "\x1b[2K\r"

    clear_line = clearLine

    @staticmethod
    def rgb(r: int, g: int, b: int, text: object) -> str:
        if _no_color_env():
            return str(text)
        return f"\x1b[38;2;{int(r)};{int(g)};{int(b)}m{text}{Ansi.RESET}"

    @staticmethod
    def bgRgb(r: int, g: int, b: int, text: object) -> str:
        if _no_color_env():
            return str(text)
        return f"\x1b[48;2;{int(r)};{int(g)};{int(b)}m{text}{Ansi.RESET}"

    bg_rgb = bgRgb


def colorText(text: object, code: str) -> str:
    s = str(text)
    if _no_color_env() or not sys.stdout.isatty():
        return s
    return f"\x1b[{code}m{s}\x1b[0m"


color_text = colorText


class _ColorsNamespace:
    bold = staticmethod(lambda t: colorText(t, "1"))
    dim = staticmethod(lambda t: colorText(t, "2"))
    red = staticmethod(lambda t: colorText(t, "31"))
    green = staticmethod(lambda t: colorText(t, "32"))
    yellow = staticmethod(lambda t: colorText(t, "33"))
    blue = staticmethod(lambda t: colorText(t, "34"))
    magenta = staticmethod(lambda t: colorText(t, "35"))
    cyan = staticmethod(lambda t: colorText(t, "36"))
    gray = staticmethod(lambda t: colorText(t, "90"))


colors = _ColorsNamespace()
