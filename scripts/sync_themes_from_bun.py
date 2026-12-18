#!/usr/bin/env python3
"""Extract SimpleGUI themes, semantic palettes, FX CSS vars, and FX assets from bun_rad_studio."""

from __future__ import annotations

import json
import os
import shutil
import subprocess
from pathlib import Path

BUN_STUDIO_ROOT = Path("/Users/codecaine/bun_rad_studio")
OUT_DIR = Path(__file__).resolve().parent.parent / "py_simplegui" / "assets"

BUN_SCRIPT = r"""
import * as fs from "fs";
import * as path from "path";

import {
  SIMPLEGUI_THEMES,
  DEFAULT_FAVORITE_SIMPLEGUI_THEMES,
} from "/Users/codecaine/bun_rad_studio/src/shared/simpleguiThemes.ts";
import {
  buildSemanticPalette,
  overridesForTheme,
} from "/Users/codecaine/bun_rad_studio/src/shared/themeSemantic.ts";
import {
  FX_THEME_KEYS,
  FX_THEME_ALIASES,
  FX_FALLBACK_THEMES,
  fxCssVars,
  fxRootAttrs,
  syntaxPalette,
} from "/Users/codecaine/bun_rad_studio/src/shared/fxThemes.ts";
import { fxCss } from "/Users/codecaine/bun_rad_studio/src/shared/fxCss.ts";
import { FX_POINTER_SOURCE } from "/Users/codecaine/bun_rad_studio/src/shared/fxPointer.ts";

const outDir = process.env.SG_OUT_DIR!;
fs.mkdirSync(outDir, { recursive: true });

const enrichedThemes: Record<string, any> = {};
for (const [key, theme] of Object.entries(SIMPLEGUI_THEMES)) {
  const isDark = Boolean(theme.is_dark);
  const bg = theme.background_color || (isDark ? "#0f172a" : "#f8fafc");
  const card = theme.card_background || (isDark ? "#1e293b" : "#ffffff");
  const overrides = theme.semantic ?? overridesForTheme(theme.name);
  const semanticPalette = buildSemanticPalette({
    background: bg,
    card,
    isDark,
    overrides,
  });
  const enriched: Record<string, any> = {
    ...theme,
    semantic_palette: semanticPalette,
    syntax_palette: syntaxPalette(theme),
  };
  if (theme.fx) {
    enriched.fx_css_vars = fxCssVars(theme);
    enriched.fx_root_attrs = fxRootAttrs(theme, "full");
  }
  enrichedThemes[key] = enriched;
}

const payload = {
  favorites: DEFAULT_FAVORITE_SIMPLEGUI_THEMES,
  fx_theme_keys: FX_THEME_KEYS,
  fx_theme_aliases: FX_THEME_ALIASES,
  fx_fallback_themes: FX_FALLBACK_THEMES,
  themes: enrichedThemes,
};

fs.writeFileSync(
  path.join(outDir, "themes.json"),
  JSON.stringify(payload, null, 2) + "\n",
  "utf8",
);
fs.writeFileSync(path.join(outDir, "fx.css"), fxCss() + "\n", "utf8");
fs.writeFileSync(
  path.join(outDir, "fx_pointer.js"),
  FX_POINTER_SOURCE + "\n",
  "utf8",
);

console.log(
  JSON.stringify({
    themeCount: Object.keys(enrichedThemes).length,
    favoritesCount: DEFAULT_FAVORITE_SIMPLEGUI_THEMES.length,
    fxKeysCount: FX_THEME_KEYS.length,
  }),
);
"""


def main() -> None:
    OUT_DIR.mkdir(parents=True, exist_ok=True)
    env = os.environ.copy()
    env["SG_OUT_DIR"] = str(OUT_DIR)
    bun_bin = shutil.which("bun") or "/opt/homebrew/bin/bun"
    proc = subprocess.run(
        [bun_bin, "-e", BUN_SCRIPT],
        cwd=str(BUN_STUDIO_ROOT),
        env=env,
        capture_output=True,
        text=True,
        timeout=60,
    )
    if proc.returncode != 0:
        raise RuntimeError(f"Bun failed ({proc.returncode}): {proc.stderr}\n{proc.stdout}")
    info = json.loads(proc.stdout.strip().splitlines()[-1])
    print(f"Synced assets to {OUT_DIR}: {info}")


if __name__ == "__main__":
    main()
