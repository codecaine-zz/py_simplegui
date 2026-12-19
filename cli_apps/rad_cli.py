#!/usr/bin/env python3
"""Python RAD Utilities CLI (`rad`) ported from `bun_rad_studio/cli_apps/rad_cli.ts`."""

from __future__ import annotations

import hashlib
import heapq
import json
import os
import shutil
import sqlite3
import statistics
import sys
import tempfile
import time
import uuid
import zipfile
from pathlib import Path

_ROOT = Path(__file__).resolve().parent.parent
if str(_ROOT) not in sys.path:
    sys.path.insert(0, str(_ROOT))

from py_simplegui.cli_engines import rad_catalog
from py_simplegui.simplecli import Ansi, SimpleCLI, Stdlib, Sys as ScliSys, colors

RAD_MODULES_CATALOG = rad_catalog.RAD_MODULES_CATALOG


def print_catalog_table() -> None:
    print(colors.bold(colors.cyan("\n=========================================================================================")))
    print(colors.bold(colors.cyan("   Python RAD Development Suite: 44 Production-Grade Modules Catalog                        ")))
    print(colors.bold(colors.cyan("=========================================================================================\n")))

    categories = list(dict.fromkeys(m["category"] for m in RAD_MODULES_CATALOG))
    for cat in categories:
        print(colors.bold(colors.yellow(f"▶ {cat}:")))
        for m in RAD_MODULES_CATALOG:
            if m["category"] != cat:
                continue
            name_padded = m["name"].ljust(16)
            super_padded = m["superpower"].ljust(28)
            print(f"  {colors.bold(colors.green(name_padded))} {colors.gray(f'[{super_padded}]')} {m['description']}")
        print()


def print_recipe(module_name: str) -> int:
    mod = next((m for m in RAD_MODULES_CATALOG if m["name"].lower() == module_name.lower()), None)
    if not mod:
        print(colors.red(f'Unknown module "{module_name}". Use --list to see available modules.'), file=sys.stderr)
        return 1

    print(colors.bold(colors.cyan(f"\n# Recipe: {mod['name']} ({mod['category']})")))
    print(colors.gray(f"# Superpower: {mod['superpower']}"))
    print(colors.gray(f"# {mod['description']}\n"))

    recipes = {
        "fileutils": (
            'from pathlib import Path\nimport json\n'
            'p = Path("/tmp/data.json")\n'
            'p.write_text(json.dumps({"status": "ok"}), encoding="utf-8")\n'
            'print(json.loads(p.read_text(encoding="utf-8"))["status"])'
        ),
        "sqliteutils": (
            'import sqlite3\n'
            'conn = sqlite3.connect(":memory:")\n'
            'conn.execute("CREATE TABLE kv (k TEXT PRIMARY KEY, v TEXT)")\n'
            'conn.execute("INSERT INTO kv VALUES (?, ?)", ("theme", "midnight"))\n'
            'print(conn.execute("SELECT v FROM kv WHERE k=?", ("theme",)).fetchone()[0])'
        ),
        "arrutils": (
            'items = ["alpha", "beta", "gamma"]\n'
            'print(items[-1])  # "gamma"\n'
            'print([items[i:i+2] for i in range(0, len(items), 2)])'
        ),
        "cryptoutils": (
            'import uuid\n'
            'from py_simplegui.simplecli import Stdlib\n'
            'print(Stdlib.sha256("hello"))\n'
            'print(uuid.uuid4())'
        ),
    }
    print(colors.green(recipes.get(mod["name"], f"# Example usage for {mod['name']} ({mod['superpower']})\nprint('{mod['name']} ready')")))
    print()
    return 0


def run_single_module_demo(module_name: str) -> int:
    mod = next((m for m in RAD_MODULES_CATALOG if m["name"].lower() == module_name.lower()), None)
    if not mod:
        print(colors.red(f'Unknown module "{module_name}". Use --list to see available modules.'), file=sys.stderr)
        return 1

    print(colors.bold(colors.cyan(f"\n⚡ Running demonstration for [{mod['name']}] ({mod['category']})...")))
    t0 = time.perf_counter()
    name = mod["name"]

    if name == "fileutils":
        tmp_dir = tempfile.mkdtemp(prefix="rad-cli-")
        try:
            os.chmod(tmp_dir, 0o700)
            tmp = Path(tmp_dir) / "test.json"
            tmp.write_text(json.dumps({"test": True, "timestamp": int(time.time())}), encoding="utf-8")
            loaded = json.loads(tmp.read_text(encoding="utf-8"))
            print(colors.green(f"✓ JSON atomic write & read: {json.dumps(loaded)}"))
        finally:
            shutil.rmtree(tmp_dir, ignore_errors=True)
    elif name == "sqliteutils":
        conn = sqlite3.connect(":memory:")
        conn.execute("CREATE TABLE store (k TEXT PRIMARY KEY, v TEXT)")
        conn.execute("INSERT INTO store VALUES (?, ?)", ("key1", "val1"))
        val = conn.execute("SELECT v FROM store WHERE k='key1'").fetchone()[0]
        conn.close()
        print(colors.green(f'✓ SQLite KV stored & read: key1 = "{val}"'))
    elif name == "statutils":
        vals = [10, 20, 30, 40, 50]
        print(colors.green(f"✓ mean={statistics.mean(vals)}, median={statistics.median(vals)}, stdev={statistics.stdev(vals):.2f}"))
    elif name == "structutils":
        heap = [5, 1, 3]
        heapq.heapify(heap)
        print(colors.green(f"✓ MinHeap pop: {heapq.heappop(heap)}"))
    elif name == "cryptoutils":
        print(colors.green(f"✓ SHA-256('rad'): {Stdlib.sha256('rad')[:16]}..."))
    elif name == "sysutils":
        print(colors.green(f"✓ Platform: {ScliSys.osPlatform()} ({ScliSys.osArch()}) | Host: {ScliSys.osHostname()}"))
    elif name == "archiveutils":
        buf_path = Path(tempfile.mkdtemp(prefix="rad-zip-")) / "demo.zip"
        try:
            with zipfile.ZipFile(buf_path, "w") as zf:
                zf.writestr("hello.txt", "RAD Archive")
            with zipfile.ZipFile(buf_path, "r") as zf:
                print(colors.green(f"✓ ZIP entries: {zf.namelist()}"))
        finally:
            shutil.rmtree(buf_path.parent, ignore_errors=True)
    else:
        print(colors.green(f'✓ Module "{name}" ready ({mod["superpower"]}): {mod["description"]}'))

    elapsed_ms = (time.perf_counter() - t0) * 1000.0
    print(colors.gray(f"Completed in {elapsed_ms:.2f}ms\n"))
    return 0


def run_rad_showcase(app: SimpleCLI) -> int:
    app.banner("Python System Utilities: 44-Module RAD Showcase", "Ported from bun_rad_studio")
    t0 = time.perf_counter()

    print(colors.bold(colors.yellow("\n1. [fileutils] File & Data Persistence:")))
    tmp_dir = tempfile.mkdtemp(prefix="rad-showcase-")
    try:
        tmp_json = Path(tmp_dir) / "rad_demo.json"
        tmp_json.write_text(json.dumps({"project": "py_simplegui", "ready": True}), encoding="utf-8")
        loaded = json.loads(tmp_json.read_text(encoding="utf-8"))
        print(colors.green(f" - Saved & loaded JSON file: {loaded['project']} ({tmp_json.stat().st_size} B)"))
    finally:
        shutil.rmtree(tmp_dir, ignore_errors=True)

    print(colors.bold(colors.yellow("\n2. [sqliteutils] Native SQLite KV & Document Store:")))
    conn = sqlite3.connect(":memory:")
    conn.execute("CREATE TABLE settings (k TEXT PRIMARY KEY, v TEXT)")
    conn.execute("INSERT INTO settings VALUES ('theme', 'cyberpunk')")
    theme = conn.execute("SELECT v FROM settings WHERE k='theme'").fetchone()[0]
    conn.close()
    print(colors.green(f' - KV stored & retrieved: theme = "{theme}"'))

    print(colors.bold(colors.yellow("\n3. [cryptoutils] Hashing & Encoding:")))
    digest = hashlib.sha256(b"py_simplegui").hexdigest()[:24]
    print(colors.green(f" - SHA-256('py_simplegui'): {digest}... | uuid4: {uuid.uuid4()}"))

    print(colors.bold(colors.yellow("\n4. [sysutils] Host Telemetry:")))
    print(colors.green(f" - OS: {ScliSys.osPlatform()} {ScliSys.osArch()} | Host: {ScliSys.osHostname()}"))

    elapsed_ms = (time.perf_counter() - t0) * 1000.0
    print(colors.cyan(f"\n44-Module RAD Showcase completed in {elapsed_ms:.2f}ms (catalog size: {len(RAD_MODULES_CATALOG)})"))
    _ = Ansi.RESET
    return 0


def main(argv: list[str] | None = None) -> int:
    app = SimpleCLI.newApp("rad", "2.0.0").setDescription(
        "Python RAD Utilities CLI (44 Rapid Application Development Modules)"
    )
    app.addFlagBool("list", "l", False, "List all 44 utility modules by category")
    app.addFlagString("module", "m", "", "Run demonstration/test for a specific module")
    app.addFlagString("recipe", "r", "", "Print Python copy-paste recipe for a module")
    app.addFlagString("bible", "b", "", "Search the embedded Python 3.15 Standard Library Bible catalog")
    app.addFlagBool("categories", "", False, "List all 6 module categories")
    app.addFlagBool("json", "", False, "Output module catalog in JSON format")

    if not app.parseCli(argv):
        return 0

    if app.getFlagBool("json"):
        print(json.dumps(RAD_MODULES_CATALOG, indent=2))
        return 0

    if app.getFlagBool("list"):
        print_catalog_table()
        return 0

    if app.getFlagBool("categories"):
        categories = list(dict.fromkeys(m["category"] for m in RAD_MODULES_CATALOG))
        print(colors.bold(colors.cyan("\nRAD Utility Categories:")))
        for c in categories:
            print(f" - {c}")
        print()
        return 0

    bible_q = app.getFlagString("bible")
    if bible_q:
        from py_simplegui.rad import bible as rad_bible

        hits = rad_bible.search(bible_q)
        if not hits:
            print(colors.yellow(f'No Python Stdlib Bible entries matched "{bible_q}".'))
            return 0
        print(colors.bold(colors.cyan(f"\nPython 3.15 Stdlib Bible matches for {bible_q!r} ({len(hits)}):")))
        for h in hits:
            avail = colors.green("✓") if h["available"] else colors.gray("·")
            helper = colors.cyan(f"rad.{h['rad_helper']}")
            print(f"  {avail} {colors.bold(h['name'].ljust(28))} [{helper}] {h['summary']}")
        print()
        return 0

    recipe_mod = app.getFlagString("recipe")
    if recipe_mod:
        return print_recipe(recipe_mod)

    mod_name = app.getFlagString("module")
    if mod_name:
        return run_single_module_demo(mod_name)

    pos_args = app.getPositionalArgs()
    if len(pos_args) == 1:
        candidate = pos_args[0]
        if any(m["name"].lower() == candidate.lower() for m in RAD_MODULES_CATALOG):
            return run_single_module_demo(candidate)

    return run_rad_showcase(app)


if __name__ == "__main__":
    raise SystemExit(main())
