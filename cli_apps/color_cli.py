#!/usr/bin/env python3
"""Color & Design Token Studio CLI -- HEX/RGB/HSL conversion, WCAG 2.1 contrast audit & 50-950 scale."""

from __future__ import annotations

import json
import sys
from pathlib import Path

_ROOT = str(Path(__file__).resolve().parent.parent)
if _ROOT not in sys.path:
    sys.path.insert(0, _ROOT)

from py_simplegui.simplecli import AlertKind, Ansi, SimpleCLI, Stdlib, Sys as ScliSys, TaskStatus


def _build_app() -> SimpleCLI:
    app = SimpleCLI.newApp("color-cli", "1.0.0").setDescription(
        "Color Converter, WCAG 2.1 Accessibility Auditor & Design Token Generator"
    )
    app.addFlagString("color", "c", "#0284c7", "Base HEX color code (e.g. #0284c7, #10b981)")
    app.addFlagString("tokens", "t", "", "Export design tokens format: css, tailwind, ts, json")
    app.addFlagBool("contrast", "C", False, "Audit WCAG 2.1 contrast against white & black")
    app.addFlagBool("scale", "s", False, "Generate 50-950 tonal palette")
    return app


def hex_to_rgb(h: str) -> dict[str, int]:
    clean = h.lstrip("#").strip()
    if len(clean) == 3:
        clean = "".join(c * 2 for c in clean)
    if len(clean) != 6:
        raise ValueError(f"Invalid HEX color: #{h}")
    num = int(clean, 16)
    return {"r": (num >> 16) & 255, "g": (num >> 8) & 255, "b": num & 255}


def rgb_to_hsl(r: int, g: int, b: int) -> dict[str, int]:
    rf = r / 255.0
    gf = g / 255.0
    bf = b / 255.0
    mx = max(rf, gf, bf)
    mn = min(rf, gf, bf)
    h = 0.0
    s = 0.0
    l = (mx + mn) / 2.0
    if mx != mn:
        d = mx - mn
        s = d / (2.0 - mx - mn) if l > 0.5 else d / (mx + mn)
        if mx == rf:
            h = (gf - bf) / d + (6.0 if gf < bf else 0.0)
        elif mx == gf:
            h = (bf - rf) / d + 2.0
        else:
            h = (rf - gf) / d + 4.0
        h /= 6.0
    return {"h": round(h * 360), "s": round(s * 100), "l": round(l * 100)}


def get_luminance(r: int, g: int, b: int) -> float:
    parts: list[float] = []
    for v in (r, g, b):
        vf = v / 255.0
        parts.append(vf / 12.92 if vf <= 0.03928 else ((vf + 0.055) / 1.055) ** 2.4)
    return 0.2126 * parts[0] + 0.7152 * parts[1] + 0.0722 * parts[2]


def get_contrast(rgb1: dict[str, int], rgb2: dict[str, int]) -> float:
    l1 = get_luminance(rgb1["r"], rgb1["g"], rgb1["b"])
    l2 = get_luminance(rgb2["r"], rgb2["g"], rgb2["b"])
    ratio = (max(l1, l2) + 0.05) / (min(l1, l2) + 0.05)
    return round(ratio, 2)


def hsl_to_rgb(h: float, s: float, l: float) -> dict[str, int]:
    sf = s / 100.0
    lf = l / 100.0

    def _k(n: float) -> float:
        return (n + h / 30.0) % 12.0

    a = sf * min(lf, 1.0 - lf)

    def _f(n: float) -> float:
        kn = _k(n)
        return lf - a * max(-1.0, min(kn - 3.0, min(9.0 - kn, 1.0)))

    return {
        "r": max(0, min(255, round(_f(0) * 255))),
        "g": max(0, min(255, round(_f(8) * 255))),
        "b": max(0, min(255, round(_f(4) * 255))),
    }


def generate_scale(h: int, s: int) -> dict[str, str]:
    light_map = {
        "50": 96,
        "100": 90,
        "200": 80,
        "300": 70,
        "400": 60,
        "500": 50,
        "600": 40,
        "700": 30,
        "800": 20,
        "900": 12,
        "950": 6,
    }
    res: dict[str, str] = {}
    for step, lv in light_map.items():
        rgb = hsl_to_rgb(h, s, lv)
        res[step] = f"#{rgb['r']:02x}{rgb['g']:02x}{rgb['b']:02x}"
    return res


def main(argv: list[str] | None = None) -> int:
    app = _build_app()
    if not app.parseCli(argv):
        return 0

    raw_hex = app.getFlagString("color").lstrip("#")
    try:
        rgb = hex_to_rgb(raw_hex)
    except ValueError as err:
        app.error(str(err))
        return 1

    hsl = rgb_to_hsl(rgb["r"], rgb["g"], rgb["b"])
    contrast_white = get_contrast(rgb, {"r": 255, "g": 255, "b": 255})
    contrast_black = get_contrast(rgb, {"r": 0, "g": 0, "b": 0})
    token_fmt = app.getFlagString("tokens").lower()
    scale = generate_scale(hsl["h"], hsl["s"])

    if token_fmt == "css":
        print(":root {")
        for step, hex_val in scale.items():
            print(f"  --color-brand-{step}: {hex_val};")
        print("}")
        return 0

    if token_fmt == "tailwind":
        print(f"brand: {json.dumps(scale, indent=2)}")
        return 0

    if token_fmt == "ts":
        print(f"export const brandColors = {json.dumps(scale, indent=2)} as const;")
        return 0

    if token_fmt == "json":
        print(
            json.dumps(
                {
                    "hex": f"#{raw_hex}",
                    "rgb": rgb,
                    "hsl": hsl,
                    "contrast": {"white": contrast_white, "black": contrast_black},
                    "scale": scale,
                },
                indent=2,
            )
        )
        return 0

    app.banner("Color & Design Token Studio CLI", f"Base Color: #{raw_hex}")
    app.printKv(
        {
            "HEX": f"#{raw_hex}",
            "RGB": f"rgb({rgb['r']}, {rgb['g']}, {rgb['b']})",
            "HSL": f"hsl({hsl['h']}, {hsl['s']}%, {hsl['l']}%)",
            "Contrast vs White (#FFF)": f"{contrast_white}:1 {app.green('(AA PASS)') if contrast_white >= 4.5 else app.red('(FAIL)')}",
            "Contrast vs Black (#000)": f"{contrast_black}:1 {app.green('(AA PASS)') if contrast_black >= 4.5 else app.red('(FAIL)')}",
        }
    )

    app.info("50-950 Tonal Scale:")
    app.table(["Stop", "HEX Value"], [[s, val] for s, val in scale.items()])
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
