#!/usr/bin/env python3
"""Build-time sync script exporting Codecaine File Manager assets from bun_rad_studio.

Copies static frontend resources (`resources/file_manager` and embedded mini-apps/games)
and exports deterministic JSON catalogs (492 API operations manifest, 338+ built-in themes
with OKLab contrast telemetry, CLI utilities catalog, and GameMasterFX HTML/CSS/JS) into
`py_simplegui` so that the Python port runs at runtime with zero dependency on Bun.
"""
from __future__ import annotations

import json
import os
import pathlib
import shutil
import subprocess

ROOT = pathlib.Path(__file__).resolve().parent.parent
BUN_ROOT = pathlib.Path(os.environ.get("BUN_RAD_STUDIO_DIR", "/Users/codecaine/bun_rad_studio"))
BUN_BIN = shutil.which("bun") or "/opt/homebrew/bin/bun"
ASSETS_DIR = ROOT / "py_simplegui" / "assets"
RESOURCES_DST = ROOT / "resources"
RESOURCES_SRC = BUN_ROOT / "resources"


def sync_resources() -> None:
    if not RESOURCES_SRC.is_dir():
        raise FileNotFoundError(f"bun_rad_studio resources not found at {RESOURCES_SRC}")
    RESOURCES_DST.mkdir(parents=True, exist_ok=True)
    # Remove only clean synced targets or use copytree dirs_exist_ok=True
    shutil.copytree(RESOURCES_SRC, RESOURCES_DST, dirs_exist_ok=True)
    # Ensure index.html and ui files exist
    index_html = RESOURCES_DST / "file_manager" / "index.html"
    if not index_html.is_file():
        raise RuntimeError(f"Expected {index_html} after copy")
    ui_count = len(list((RESOURCES_DST / "file_manager" / "ui").glob("*")))
    print(f"Synced resources -> {RESOURCES_DST} (file_manager/ui: {ui_count} items)")


def export_catalogs() -> None:
    ASSETS_DIR.mkdir(parents=True, exist_ok=True)
    bun_script = r"""
import { promises as fsp } from "fs";
import * as nodePath from "path";
import {
  API_OPERATIONS,
  EMBEDDED_APPS,
  APP_ID,
  APP_NAME,
  APP_VERSION,
} from "./src/features/filemanager/fmServer";
import { createContext } from "./src/features/filemanager/fmCore";
import {
  themeOperations,
  FM_BUILTIN_MASTER_THEMES,
  FM_BUILTIN_MASTER_THEME_SPECS,
  DEFAULT_FAVORITE_THEMES,
  DEFAULT_FAVORITE_THEME_IDS,
} from "./src/features/filemanager/fmThemes";
import {
  FX_THEME_KEYS,
  FX_FALLBACK_THEMES,
} from "./src/shared/fxThemes";
import { OS_THEME_KEYS, RARE_OS_THEME_KEYS } from "./src/shared/osThemes";
import { cliUtilsOperations } from "./src/features/filemanager/fmCliUtils";
import {
  GAME_MASTER_FX_STYLE,
  GAME_MASTER_FX_SCRIPT,
  GAME_MASTER_SHADER_PRESETS,
} from "./src/shared/gameMasterFx";
import { SYSINFO_PROBE_CATALOG } from "./src/features/filemanager/fmSysinfo";

const outDir = process.env.PY_FM_ASSETS_OUT!;
const ctx = createContext({
  home: "/tmp/fm_sync_home",
  dataDir: "/tmp/fm_sync_data",
});

// 1. Manifest
await fsp.writeFile(
  nodePath.join(outDir, "fm_operations_manifest.json"),
  JSON.stringify(
    {
      appId: APP_ID,
      appName: APP_NAME,
      appVersion: APP_VERSION,
      operations: [...API_OPERATIONS].sort(),
      embeddedApps: EMBEDDED_APPS,
      sysinfoProbeCatalog: SYSINFO_PROBE_CATALOG,
    },
    null,
    2,
  ),
);

// 2. Built-in themes & full resolved vars + editable sources
const listRes: any = await themeOperations["themes/list"]!(ctx, {});
const resolvedByKey: Record<string, unknown> = {};
const sourcesByKey: Record<string, unknown> = {};
for (const summary of listRes.themes) {
  const got: any = await themeOperations["themes/get"]!(ctx, { key: summary.key });
  resolvedByKey[summary.key] = got.theme;
  sourcesByKey[summary.key] = got.source;
}

await fsp.writeFile(
  nodePath.join(outDir, "fm_themes.json"),
  JSON.stringify(
    {
      summaries: listRes.themes,
      resolved: resolvedByKey,
      sources: sourcesByKey,
      masterThemes: FM_BUILTIN_MASTER_THEMES,
      masterSpecs: FM_BUILTIN_MASTER_THEME_SPECS,
      fxThemeKeys: [...FX_THEME_KEYS],
      fxFallbackThemes: FX_FALLBACK_THEMES,
      osThemeKeys: [...OS_THEME_KEYS],
      rareOsThemeKeys: [...RARE_OS_THEME_KEYS],
      defaultFavoriteThemes: DEFAULT_FAVORITE_THEMES,
      defaultFavoriteThemeIds: DEFAULT_FAVORITE_THEME_IDS,
    },
    null,
    2,
  ),
);

// 3. CLI Utilities catalog
const cliList: any = await cliUtilsOperations["cliutils/list"]!(ctx, {});
await fsp.writeFile(
  nodePath.join(outDir, "fm_cli_utils.json"),
  JSON.stringify(
    {
      tools: cliList.tools ?? cliList.entries ?? cliList.items ?? [],
      categories: cliList.categories ?? [],
      raw: cliList,
    },
    null,
    2,
  ),
);

// 4. GameMasterFX HTML/CSS/JS
await fsp.writeFile(
  nodePath.join(outDir, "game_master_fx.json"),
  JSON.stringify(
    {
      style: GAME_MASTER_FX_STYLE,
      script: GAME_MASTER_FX_SCRIPT,
      presets: GAME_MASTER_SHADER_PRESETS,
    },
    null,
    2,
  ),
);

console.log(
  JSON.stringify({
    operations: API_OPERATIONS.length,
    embeddedApps: Object.keys(EMBEDDED_APPS).length,
    themes: listRes.themes.length,
    cliUtils: (cliList.tools ?? cliList.entries ?? cliList.items ?? []).length,
  }),
);
"""
    env = os.environ.copy()
    env["PY_FM_ASSETS_OUT"] = str(ASSETS_DIR)
    proc = subprocess.run(
        [BUN_BIN, "-e", bun_script],
        cwd=str(BUN_ROOT),
        env=env,
        capture_output=True,
        text=True,
        timeout=60,
        check=True,
    )
    print("Exported JSON catalogs:", proc.stdout.strip())


def main() -> None:
    sync_resources()
    export_catalogs()


if __name__ == "__main__":
    main()
