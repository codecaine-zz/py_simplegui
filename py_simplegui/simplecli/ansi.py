"""Zero-dependency ANSI styling, truecolor/HSL/256-color, cursor, and terminal width helpers."""

from __future__ import annotations

import colorsys
import os
import re
import sys

_ANSI_RE = re.compile(r"\x1b\[[0-9;?]*[ -/]*[@-~]|\x1b\][^\x07\x1b]*(?:\x07|\x1b\\)")


def _no_color_env() -> bool:
    return bool(os.environ.get("NO_COLOR"))


def _parse_hex_rgb(hex_color: str) -> tuple[int, int, int]:
    h = str(hex_color).strip().lstrip("#")
    if len(h) == 3:
        h = "".join(ch * 2 for ch in h)
    if len(h) != 6:
        raise ValueError(f"Invalid hex color: {hex_color!r}")
    return int(h[0:2], 16), int(h[2:4], 16), int(h[4:6], 16)


def _hsl_to_rgb(h: float, s: float, l: float) -> tuple[int, int, int]:
    hue = (float(h) % 360.0) / 360.0
    sat = max(0.0, min(1.0, float(s) / 100.0 if s > 1 else float(s)))
    lig = max(0.0, min(1.0, float(l) / 100.0 if l > 1 else float(l)))
    r, g, b = colorsys.hls_to_rgb(hue, lig, sat)
    return round(r * 255), round(g * 255), round(b * 255)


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

    # Text styles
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

    # Foreground colors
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

    # Bright foreground colors
    @staticmethod
    def brightRed(text: object) -> str:
        return Ansi.style(text, Ansi.BRIGHT_RED)

    bright_red = brightRed

    @staticmethod
    def brightGreen(text: object) -> str:
        return Ansi.style(text, Ansi.BRIGHT_GREEN)

    bright_green = brightGreen

    @staticmethod
    def brightYellow(text: object) -> str:
        return Ansi.style(text, Ansi.BRIGHT_YELLOW)

    bright_yellow = brightYellow

    @staticmethod
    def brightBlue(text: object) -> str:
        return Ansi.style(text, Ansi.BRIGHT_BLUE)

    bright_blue = brightBlue

    @staticmethod
    def brightMagenta(text: object) -> str:
        return Ansi.style(text, Ansi.BRIGHT_MAGENTA)

    bright_magenta = brightMagenta

    @staticmethod
    def brightCyan(text: object) -> str:
        return Ansi.style(text, Ansi.BRIGHT_CYAN)

    bright_cyan = brightCyan

    @staticmethod
    def brightWhite(text: object) -> str:
        return Ansi.style(text, Ansi.BRIGHT_WHITE)

    bright_white = brightWhite

    # Background colors
    @staticmethod
    def bgBlack(text: object) -> str:
        return Ansi.style(text, Ansi.BG_BLACK)

    bg_black = bgBlack

    @staticmethod
    def bgRed(text: object) -> str:
        return Ansi.style(text, Ansi.BG_RED)

    bg_red = bgRed

    @staticmethod
    def bgGreen(text: object) -> str:
        return Ansi.style(text, Ansi.BG_GREEN)

    bg_green = bgGreen

    @staticmethod
    def bgYellow(text: object) -> str:
        return Ansi.style(text, Ansi.BG_YELLOW)

    bg_yellow = bgYellow

    @staticmethod
    def bgBlue(text: object) -> str:
        return Ansi.style(text, Ansi.BG_BLUE)

    bg_blue = bgBlue

    @staticmethod
    def bgMagenta(text: object) -> str:
        return Ansi.style(text, Ansi.BG_MAGENTA)

    bg_magenta = bgMagenta

    @staticmethod
    def bgCyan(text: object) -> str:
        return Ansi.style(text, Ansi.BG_CYAN)

    bg_cyan = bgCyan

    @staticmethod
    def bgWhite(text: object) -> str:
        return Ansi.style(text, Ansi.BG_WHITE)

    bg_white = bgWhite

    @staticmethod
    def bgGray(text: object) -> str:
        return Ansi.style(text, Ansi.BG_GRAY)

    bg_gray = bgGray

    # Truecolor / Hex / HSL / 256-color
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

    @staticmethod
    def hex(hex_color: str, text: object) -> str:
        if _no_color_env():
            return str(text)
        r, g, b = _parse_hex_rgb(hex_color)
        return Ansi.rgb(r, g, b, text)

    @staticmethod
    def bgHex(hex_color: str, text: object) -> str:
        if _no_color_env():
            return str(text)
        r, g, b = _parse_hex_rgb(hex_color)
        return Ansi.bgRgb(r, g, b, text)

    bg_hex = bgHex

    @staticmethod
    def hsl(h: float, s: float, l: float, text: object) -> str:
        if _no_color_env():
            return str(text)
        r, g, b = _hsl_to_rgb(h, s, l)
        return Ansi.rgb(r, g, b, text)

    @staticmethod
    def color256(code: int, text: object) -> str:
        if _no_color_env():
            return str(text)
        c = max(0, min(255, int(code)))
        return f"\x1b[38;5;{c}m{text}{Ansi.RESET}"

    color_256 = color256

    @staticmethod
    def bgColor256(code: int, text: object) -> str:
        if _no_color_env():
            return str(text)
        c = max(0, min(255, int(code)))
        return f"\x1b[48;5;{c}m{text}{Ansi.RESET}"

    bg_color_256 = bgColor256

    # ANSI stripping & width
    @staticmethod
    def stripAnsi(text: object) -> str:
        return _ANSI_RE.sub("", str(text))

    strip_ansi = stripAnsi

    @staticmethod
    def stringWidth(text: object) -> int:
        return len(Ansi.stripAnsi(text))

    string_width = stringWidth

    # Screen & cursor controls
    @staticmethod
    def clearLine() -> str:
        return "\x1b[2K\r"

    clear_line = clearLine

    @staticmethod
    def clearScreen() -> str:
        return "\x1b[2J\x1b[H"

    clear_screen = clearScreen

    @staticmethod
    def cursorUp(n: int = 1) -> str:
        return f"\x1b[{max(1, int(n))}A"

    cursor_up = cursorUp

    @staticmethod
    def cursorDown(n: int = 1) -> str:
        return f"\x1b[{max(1, int(n))}B"

    cursor_down = cursorDown

    @staticmethod
    def cursorForward(n: int = 1) -> str:
        return f"\x1b[{max(1, int(n))}C"

    cursor_forward = cursorForward

    @staticmethod
    def cursorBack(n: int = 1) -> str:
        return f"\x1b[{max(1, int(n))}D"

    cursor_back = cursorBack

    @staticmethod
    def cursorTo(x: int, y: int | None = None) -> str:
        if y is None:
            return f"\x1b[{max(1, int(x))}G"
        return f"\x1b[{max(1, int(y))};{max(1, int(x))}H"

    cursor_to = cursorTo

    @staticmethod
    def cursorHide() -> str:
        return "\x1b[?25l"

    cursor_hide = cursorHide

    @staticmethod
    def cursorShow() -> str:
        return "\x1b[?25h"

    cursor_show = cursorShow

    @staticmethod
    def cursorSave() -> str:
        return "\x1b[s"

    cursor_save = cursorSave

    @staticmethod
    def cursorRestore() -> str:
        return "\x1b[u"

    cursor_restore = cursorRestore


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
