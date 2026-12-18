#!/usr/bin/env python3
"""Extract SimpleGUI's 49 enterprise & extension pack UI components from bun_rad_studio."""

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
  UI_CLIENT_HTML,
  UI_DEFAULT_SIZES,
} from "/Users/codecaine/bun_rad_studio/src/simplegui_components.ts";
import { PACK_AI_DEV_SIZES } from "/Users/codecaine/bun_rad_studio/src/simplegui_pack_ai_dev.ts";
import { PACK_GRID_VIZ_SIZES } from "/Users/codecaine/bun_rad_studio/src/simplegui_pack_grid_viz.ts";

const outDir = process.env.SG_OUT_DIR!;
fs.mkdirSync(outDir, { recursive: true });

const defaultSizes = {
  ...UI_DEFAULT_SIZES,
  ...PACK_AI_DEV_SIZES,
  ...PACK_GRID_VIZ_SIZES,
};

fs.writeFileSync(path.join(outDir, "ui_components.html"), UI_CLIENT_HTML + "\n", "utf8");
fs.writeFileSync(
  path.join(outDir, "ui_default_sizes.json"),
  JSON.stringify(defaultSizes, null, 2) + "\n",
  "utf8",
);

console.log(
  JSON.stringify({
    htmlBytes: UI_CLIENT_HTML.length,
    defaultSizeCount: Object.keys(defaultSizes).length,
  }),
);
"""


def _find_bun() -> str:
    found = shutil.which("bun")
    if found:
        return found
    for candidate in ("/Users/codecaine/.bun/bin/bun", "/opt/homebrew/bin/bun", "/usr/local/bin/bun"):
        if Path(candidate).exists():
            return candidate
    raise FileNotFoundError("Could not locate bun executable")


def main() -> None:
    OUT_DIR.mkdir(parents=True, exist_ok=True)
    env = os.environ.copy()
    env["SG_OUT_DIR"] = str(OUT_DIR)
    proc = subprocess.run(
        [_find_bun(), "-e", BUN_SCRIPT],
        cwd=str(BUN_STUDIO_ROOT),
        env=env,
        capture_output=True,
        text=True,
        timeout=60,
    )
    if proc.returncode != 0:
        raise RuntimeError(f"Bun failed ({proc.returncode}): {proc.stderr}\n{proc.stdout}")
    info = json.loads(proc.stdout.strip().splitlines()[-1])
    print(f"Synced UI components to {OUT_DIR}: {info}")


if __name__ == "__main__":
    main()
