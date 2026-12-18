"""CLI entry point for py_simplegui (`designer`, `demos`, `run`, `themes`, `init`)."""

from __future__ import annotations

import argparse
import runpy
import subprocess
import sys
from pathlib import Path
from typing import Sequence

from .designer import create_rad_designer
from .themes import SIMPLEGUI_THEMES, get_theme_keys
from .window import SimpleWindow

STARTER_APP_TEMPLATE = '''"""Starter py_simplegui desktop application."""

from py_simplegui import create_window

win = create_window("My py_simplegui App", 780, 520, theme="apple_dark")

win.add_heading("Welcome to py_simplegui", "Lightweight Python RAD GUI with webview")
with win.card("Quick Form"):
    win.add_form_field("Your Name:", "txt_name", "Alex")
    win.add_form_dropdown("Theme:", "dd_pick", ["apple_dark", "catppuccin", "nord", "tokyo_night"], "apple_dark")

with win.row():
    win.add_button("Greet", lambda w: w.info("Hello", f"Welcome, {w.get_text('txt_name') or 'Friend'}!"))
    win.add_button("Apply Theme", lambda w: w.set_theme(w.get_text("dd_pick")))

if __name__ == "__main__":
    win.run()
'''


def _build_demo_launcher(demos_dir: Path) -> SimpleWindow:
    win = SimpleWindow("py_simplegui Demo Studio Launcher", 860, 560, theme="apple_dark", auto_save_state=False)
    win.add_heading("py_simplegui Demo Launcher", "Select or double-click any demo to inspect or launch")
    files = sorted(demos_dir.glob("*.py")) if demos_dir.exists() else []
    rows = [[f.name, str(f.stem).replace("_", " ").title(), "Ready"] for f in files]
    win.add_table("tbl_demos", ["File", "Demo Title", "Status"], rows)
    win.add_status_bar(f"{len(rows)} demos available in demos/")
    return win


def _find_cli_apps_dir() -> Path:
    pkg_root = Path(__file__).resolve().parent.parent / "cli_apps"
    if pkg_root.is_dir():
        return pkg_root
    return Path.cwd() / "cli_apps"


def _run_cli_apps_subcommand(args: list[str]) -> int:
    cli_dir = _find_cli_apps_dir()
    if not args or args[0] in ("--list", "-l", "list"):
        scripts = sorted(p for p in cli_dir.glob("*.py") if not p.name.startswith("_")) if cli_dir.is_dir() else []
        print(f"Available cli_apps ({len(scripts)}):")
        for p in scripts:
            print(f"  {p.stem}")
        return 0
    if args[0] in ("-h", "--help"):
        print("Usage: py-simplegui cli [--list | <app_name> [args...]]")
        return 0
    target = args[0]
    rest = args[1:]
    if "/" in target or "\\" in target or ".." in target or "\0" in target:
        print(f"Invalid CLI app name: {target}", file=sys.stderr)
        return 1
    stem = target[:-3] if target.endswith(".py") else target
    cli_root = cli_dir.resolve()
    candidates = [cli_dir / f"{stem}.py", cli_dir / f"{stem}_cli.py"]
    script = next((c for c in candidates if c.is_file() and c.resolve().is_relative_to(cli_root)), None)
    if script is None:
        print(f"CLI app not found: {target} (searched {cli_dir})", file=sys.stderr)
        return 1
    proc = subprocess.run([sys.executable, str(script), *rest])
    return int(proc.returncode)


def main(argv: Sequence[str] | None = None) -> int:
    raw = list(argv) if argv is not None else sys.argv[1:]
    if raw and raw[0] in ("filemanager", "files", "fm"):
        from .filemanager import main as fm_main
        return fm_main(raw[1:])
    if raw and raw[0] in ("cli", "cli-apps", "cli_apps"):
        return _run_cli_apps_subcommand(raw[1:])

    parser = argparse.ArgumentParser(prog="py-simplegui", description="py_simplegui RAD Studio CLI")
    sub = parser.add_subparsers(dest="command")

    sub.add_parser("filemanager", help="Launch or control Codecaine File Manager Studio")
    sub.add_parser("cli", help="List or run ported cli_apps utilities")

    for name in ("designer", "studio"):
        p_des = sub.add_parser(name, help="Launch Visual RAD Form Designer Studio")
        p_des.add_argument("--serve", action="store_true", help="Serve over HTTP + SSE instead of native webview")
        p_des.add_argument("--port", type=int, default=8765, help="Port when --serve is active")
        p_des.add_argument("--theme", type=str, default=None, help="Initial theme key")

    p_demos = sub.add_parser("demos", help="List or launch demo showcase")
    p_demos.add_argument("--list", action="store_true", help="Print available demos")
    p_demos.add_argument("--serve", action="store_true")
    p_demos.add_argument("--port", type=int, default=8766)

    p_run = sub.add_parser("run", help="Run a py_simplegui Python script")
    p_run.add_argument("target", help="Path to Python script")

    p_themes = sub.add_parser("themes", help="List built-in themes")
    p_themes.add_argument("--filter", type=str, default="", help="Filter by key or name")

    p_init = sub.add_parser("init", help="Create a starter py_simplegui Python app")
    p_init.add_argument("target", nargs="?", default="app.py", help="Output Python filename")

    args = parser.parse_args(list(argv) if argv is not None else None)
    cmd = args.command or "designer"

    if cmd in ("designer", "studio"):
        win = create_rad_designer(theme=getattr(args, "theme", None))
        if getattr(args, "serve", False):
            port = getattr(args, "port", 8765)
            print(f"Serving py_simplegui RAD Designer on http://127.0.0.1:{port}/")
            win.serve(port=port, open_browser=False, block=True)
        else:
            win.run()
        return 0

    if cmd == "demos":
        demos_dir = Path.cwd() / "demos"
        if not demos_dir.is_dir():
            demos_dir = Path(__file__).resolve().parent.parent / "demos"
        if getattr(args, "list", False):
            for f in sorted(demos_dir.glob("*.py")):
                print(f.name)
            return 0
        win = _build_demo_launcher(demos_dir)
        if getattr(args, "serve", False):
            win.serve(port=getattr(args, "port", 8766), block=True)
        else:
            win.run()
        return 0

    if cmd == "run":
        target = Path(args.target).resolve()
        if not target.exists():
            print(f"File not found: {target}", file=sys.stderr)
            return 1
        runpy.run_path(str(target), run_name="__main__")
        return 0

    if cmd == "themes":
        q = getattr(args, "filter", "").strip().lower()
        for k in get_theme_keys():
            t = SIMPLEGUI_THEMES[k]
            if not q or q in k.lower() or q in str(t.get("name", "")).lower():
                mode = "dark" if t.get("is_dark") else "light"
                print(f"{k:28s} | {mode:5s} | {t.get('name', k)}")
        return 0

    if cmd == "init":
        out = Path(args.target)
        if out.exists():
            print(f"Refusing to overwrite existing file: {out}", file=sys.stderr)
            return 1
        out.write_text(STARTER_APP_TEMPLATE, encoding="utf-8")
        print(f"Created {out}")
        return 0

    return 0
