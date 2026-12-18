#!/usr/bin/env python3
"""Codecaine Utility Suite - Master CLI & Application Hub.

Unified command-line runner and suite companion for macOS, Linux, and Windows.
Provides unified access to all Desktop Studio Applications, CLI Utilities, and Showcase Demos.
"""

from __future__ import annotations

import sys
from pathlib import Path

_REPO_ROOT = str(Path(__file__).resolve().parent.parent)
if _REPO_ROOT not in sys.path:
    sys.path.insert(0, _REPO_ROOT)

import json
import os
import platform
import re
import shutil
import subprocess
from typing import Any

from py_simplegui.cli_engines.launcher_engine import DetectedApp, scan_all_applications

SUITE_NAME = "Codecaine Utility Suite"
FALLBACK_VERSION = "0.1.0"


def _read_pyproject_meta(pyproject_path: Path) -> tuple[str, str]:
    """Reads project name and version from pyproject.toml."""
    text = pyproject_path.read_text(encoding="utf-8")
    try:
        import tomllib  # type: ignore[import-not-found]

        data = tomllib.loads(text)
        proj = data.get("project", {})
        return str(proj.get("name") or ""), str(proj.get("version") or "")
    except Exception:
        name_m = re.search(r'(?m)^name\s*=\s*"([^"]+)"', text)
        ver_m = re.search(r'(?m)^version\s*=\s*"([^"]+)"', text)
        return (name_m.group(1) if name_m else ""), (ver_m.group(1) if ver_m else "")


def is_valid_suite_project_root(candidate: str) -> bool:
    """Verifies that a candidate directory is an authentic `py_simplegui` / `py-simplegui` root."""
    if not candidate:
        return False
    try:
        root = Path(candidate)
        pyproject = root / "pyproject.toml"
        if pyproject.is_file():
            name, _ = _read_pyproject_meta(pyproject)
            if name in ("py_simplegui", "py-simplegui"):
                return (
                    (root / "cli_apps").exists()
                    or (root / "demos").exists()
                    or (root / "applications").exists()
                )
            return False
        if (root / "VERSION").is_file() and (root / "cli_apps").is_dir():
            return True
        return False
    except Exception:
        return False


def get_project_root(cwd_override: str | None = None, env_home_override: str | None = None) -> str:
    """Finds the suite root directory via CODECAINE_HOME, script parent, or CWD."""
    env_home = (
        env_home_override
        if env_home_override is not None
        else (os.environ.get("CODECAINE_HOME") or os.environ.get("CODECAINE_ROOT") or "")
    )
    candidates = [
        str(Path(env_home).resolve()) if env_home else "",
        str(Path(__file__).resolve().parent.parent),
        str(Path(cwd_override).resolve()) if cwd_override else str(Path.cwd().resolve()),
    ]
    for cand in candidates:
        if cand and is_valid_suite_project_root(cand):
            return cand
    return str(Path(__file__).resolve().parent.parent)


def resolve_suite_version(root_override: str | None = None) -> str:
    """Reads the suite version dynamically from pyproject.toml or VERSION."""
    root = Path(root_override or get_project_root())
    try:
        pyproject = root / "pyproject.toml"
        if pyproject.is_file():
            _, ver = _read_pyproject_meta(pyproject)
            if ver.strip():
                return ver.strip()
        ver_file = root / "VERSION"
        if ver_file.is_file():
            ver = ver_file.read_text(encoding="utf-8").strip()
            if ver:
                return ver
    except Exception:
        pass
    return FALLBACK_VERSION


def detect_install_method(root_override: str | None = None) -> str:
    """Detects how the user installed the suite."""
    raw_root = root_override or get_project_root()
    norm = raw_root.replace("\\", "/")
    if "/Cellar/" in norm or "/Homebrew/" in norm:
        return "homebrew-formula"
    if "/site-packages/" in norm or "/dist-packages/" in norm:
        return "pip-global"
    which_cmd = shutil.which("codecaine") or ""
    if which_cmd and ("homebrew" in which_cmd or which_cmd.startswith("/usr/local/bin/codecaine")):
        try:
            resolved_bin = str(Path(which_cmd).resolve()).replace("\\", "/")
            if resolved_bin.startswith(f"{norm}/"):
                return "homebrew-link"
        except Exception:
            pass
    if (Path(raw_root) / ".git").exists():
        return "source"
    return "source"


SUITE_VERSION = resolve_suite_version()


def print_banner() -> None:
    print(
        f"\x1b[1m\x1b[36m⚡ {SUITE_NAME}\x1b[0m \x1b[33mv{SUITE_VERSION}\x1b[0m — "
        "\x1b[2mComplete Desktop & CLI Suite for macOS, Linux & Windows\x1b[0m"
    )


def print_help() -> None:
    print_banner()
    print(
        """
\x1b[1mUSAGE:\x1b[0m
  python3 cli_apps/codecaine_suite_cli.py [command] [options] [arguments...]

\x1b[1mCORE COMMANDS:\x1b[0m
  \x1b[32mcodecaine\x1b[0m                        Open Unified Launcher GUI (or CLI overview in terminal)
  \x1b[32mcodecaine list\x1b[0m (\x1b[33m--list\x1b[0m)          List all available Studio applications and CLI utilities
  \x1b[32mcodecaine search <term>\x1b[0m          Search tools by name, keyword, or category
  \x1b[32mcodecaine run <name> [args...]\x1b[0m   Run any application or CLI utility with forwarded arguments
  \x1b[32mcodecaine app <name> [args...]\x1b[0m   Launch a GUI Studio application
  \x1b[32mcodecaine cli <name> [args...]\x1b[0m   Execute a CLI utility tool
  \x1b[32mcodecaine demo <name>\x1b[0m            Run a feature showcase demo
  \x1b[32mcodecaine launcher\x1b[0m               Launch the Launcher Studio desktop workstation
  \x1b[32mcodecaine launcher-cli [args]\x1b[0m    Run the Launcher Studio CLI companion
  \x1b[32mcodecaine doctor\x1b[0m                 Run installation, runtime, and desktop environment health checks
  \x1b[32mcodecaine status\x1b[0m                 Alias for doctor health and catalog status
  \x1b[32mcodecaine upgrade\x1b[0m                Show or run (`--yes`) the upgrade command for your install method
  \x1b[32mcodecaine brew <subcommand>\x1b[0m      Homebrew suite integration & dependency management
  \x1b[32mcodecaine info\x1b[0m                   Show suite installation paths, system telemetry, and tool stats

\x1b[1mLIST OPTIONS:\x1b[0m
  \x1b[33m--apps\x1b[0m, \x1b[33m-a\x1b[0m                      Show only GUI Studio applications
  \x1b[33m--cli\x1b[0m, \x1b[33m-c\x1b[0m                       Show only CLI utilities
  \x1b[33m--demos\x1b[0m, \x1b[33m-d\x1b[0m                     Show showcase demos
  \x1b[33m--category <cat>\x1b[0m, \x1b[33m-C <cat>\x1b[0m        Filter by category
  \x1b[33m--search <query>\x1b[0m, \x1b[33m-s <query>\x1b[0m      Search query
  \x1b[33m--json\x1b[0m, \x1b[33m-j\x1b[0m                      Output results as JSON

\x1b[1mHOMEBREW SUBCOMMANDS:\x1b[0m
  \x1b[32mcodecaine brew status\x1b[0m            Show Homebrew environment, tap, Formula, and Cask status
  \x1b[32mcodecaine brew doctor\x1b[0m            Verify Homebrew & suite installation health
  \x1b[32mcodecaine brew check\x1b[0m             Check external dependencies
  \x1b[32mcodecaine brew install-deps\x1b[0m      Install optional dependencies via Homebrew

\x1b[1mEXAMPLES:\x1b[0m
  $ python3 cli_apps/codecaine_suite_cli.py list --cli
  $ python3 cli_apps/codecaine_suite_cli.py search vault
  $ python3 cli_apps/codecaine_suite_cli.py run vault_cli --help
  $ python3 cli_apps/codecaine_suite_cli.py app file_manager_studio
  $ python3 cli_apps/codecaine_suite_cli.py doctor
"""
    )


def _source_label(source: str) -> str:
    if source == "rad_studio":
        return "App Studio"
    if source == "cli_tool":
        return "CLI Tool"
    if source == "rad_demo":
        return "Demo"
    return source


def _stem_of(app: DetectedApp) -> str:
    return Path(app.path).stem.lower()


def _compute_kpis(apps: list[DetectedApp]) -> tuple[dict[str, int], list[str]]:
    rad_studios = sum(1 for a in apps if a.source == "rad_studio")
    cli_tools = sum(1 for a in apps if a.source == "cli_tool")
    demos = sum(1 for a in apps if a.source == "rad_demo")
    favorites = sum(1 for a in apps if a.favorite)
    categories = sorted({a.category for a in apps})
    return (
        {
            "total": len(apps),
            "radStudios": rad_studios,
            "cliTools": cli_tools,
            "demos": demos,
            "favorites": favorites,
        },
        categories,
    )


def find_tool(query: str, apps: list[DetectedApp]) -> DetectedApp | None:
    """Matches target tool by id, name, stem, or alias."""
    raw_query = query.lower().strip()
    q = re.sub(r"^codecaine[-_]", "", raw_query).replace("-", "_")

    # Exact ID or stem match
    for a in apps:
        aid = a.id.lower()
        stem = _stem_of(a)
        if aid in (q, f"rad_studio:{q}", f"cli_tool:{q}", f"rad_demo:{q}") or stem == q:
            return a

    # Exact name match
    for a in apps:
        if a.name.lower() == q or a.name.lower() == raw_query:
            return a

    # Base filename match without _studio / _cli suffix
    for a in apps:
        base = _stem_of(a).replace("-", "_")
        if base == q or re.sub(r"_studio$", "", base) == q or re.sub(r"_cli$", "", base) == q:
            return a

    # Substring match
    q_space = q.replace("_", " ")
    for a in apps:
        if raw_query in a.name.lower() or q_space in a.name.lower() or q in _stem_of(a):
            return a

    return None


def execute_tool(tool: DetectedApp, extra_args: list[str] | None = None) -> int:
    """Executes a target application or CLI tool with forwarded arguments."""
    root = get_project_root()
    script_path = Path(tool.path)
    if not script_path.is_file():
        print(f"\x1b[31m❌ Target script not found:\x1b[0m {script_path}", file=sys.stderr)
        return 1

    is_gui = tool.source in ("rad_studio", "rad_demo")
    if is_gui:
        print(f"\x1b[36m🚀 Launching {tool.name}\x1b[0m ({_source_label(tool.source)})...")

    env = dict(os.environ)
    env["CODECAINE_SUITE"] = "1"
    env["CODECAINE_HOME"] = root
    env["CODECAINE_ROOT"] = root
    existing_pp = env.get("PYTHONPATH", "")
    env["PYTHONPATH"] = f"{root}{os.pathsep}{existing_pp}" if existing_pp else root

    run_cwd = root if is_gui else os.getcwd()
    cmd = [sys.executable, str(script_path), *(extra_args or [])]
    proc = subprocess.run(cmd, cwd=run_cwd, env=env)
    return int(proc.returncode)


def run_doctor_report() -> None:
    root = get_project_root()
    method = detect_install_method(root)
    scan = scan_all_applications(root)
    apps: list[DetectedApp] = scan["apps"]
    kpis, _ = _compute_kpis(apps)
    which_codecaine = shutil.which("codecaine")
    has_brew = shutil.which("brew") is not None

    has_pywebview = False
    try:
        import importlib.util

        has_pywebview = importlib.util.find_spec("webview") is not None
    except Exception:
        has_pywebview = False

    print_banner()
    print("\n\x1b[1m🩺 Codecaine Utility Suite Health Check:\x1b[0m")
    print("─" * 58)
    print(f"  • Suite Version:      \x1b[32mv{SUITE_VERSION}\x1b[0m")
    print(f"  • Install Method:     \x1b[36m{method}\x1b[0m")
    print(f"  • Install Root:       {root}")
    print(
        f"  • Python Runtime:     \x1b[32m✔ v{platform.python_version()}\x1b[0m "
        f"({sys.platform}-{platform.machine()})"
    )
    print(
        f"  • Detected Catalog:   \x1b[32m✔ {kpis['total']} tools\x1b[0m "
        f"({kpis['radStudios']} GUI Studios, {kpis['cliTools']} CLI Tools, {kpis['demos']} Demos)"
    )
    print(
        f"  • Global PATH:        {chr(27) + '[32m✔ ' + which_codecaine + chr(27) + '[0m' if which_codecaine else chr(27) + '[33m○ codecaine not on PATH' + chr(27) + '[0m'}"
    )
    print(
        f"  • Desktop WebView:    {chr(27) + '[32m✔ pywebview ready' + chr(27) + '[0m' if has_pywebview else chr(27) + '[33m○ pywebview not installed (CLI & --server modes still work)' + chr(27) + '[0m'}"
    )
    if sys.platform != "win32":
        brew_prefix = ""
        if has_brew:
            res = subprocess.run(["brew", "--prefix"], capture_output=True, text=True, timeout=10)
            brew_prefix = res.stdout.strip() or "/opt/homebrew"
        print(
            f"  • Homebrew Status:    {chr(27) + '[32m✔ ' + brew_prefix + chr(27) + '[0m' if has_brew else chr(27) + '[2mNot installed (optional)' + chr(27) + '[0m'}"
        )
    print("\n\x1b[32m✔ Diagnostic check complete — Codecaine Utility Suite is ready!\x1b[0m\n")


def handle_upgrade_command(sub_args: list[str]) -> int:
    auto_run = "--yes" in sub_args or "-y" in sub_args
    root = get_project_root()
    method = detect_install_method(root)

    cmd_by_method: dict[str, tuple[str, list[str]]] = {
        "homebrew-formula": ("Homebrew Formula", ["brew", "upgrade", "codecaine-utility-suite"]),
        "homebrew-link": ("Source + Homebrew Symlink", ["git", "-C", root, "pull", "--ff-only"]),
        "pip-global": ("Python pip Package", [sys.executable, "-m", "pip", "install", "--upgrade", "py-simplegui"]),
        "source": ("Git Source Checkout", ["git", "-C", root, "pull", "--ff-only"]),
    }
    label, cmd = cmd_by_method.get(method, ("Git Source Checkout", ["git", "-C", root, "pull", "--ff-only"]))
    print_banner()
    print(f"\n\x1b[1m🔄 Upgrade Guide ({label}):\x1b[0m\n")
    print(f"  Recommended command: \x1b[32m{' '.join(cmd)}\x1b[0m")
    if not auto_run:
        print("  \x1b[2mTip: Pass --yes (-y) to run this upgrade command automatically.\x1b[0m\n")
        return 0
    print("\n\x1b[36m⬇️ Running upgrade...\x1b[0m\n")
    proc = subprocess.run(cmd, cwd=root, timeout=180)
    return int(proc.returncode)


def handle_brew_subcommand(sub_args: list[str]) -> int:
    sub = sub_args[0].lower() if sub_args else "status"
    root = get_project_root()
    if sub == "status":
        print_banner()
        print("\n\x1b[1m🍺 Homebrew Integration Status:\x1b[0m\n")
        brew_bin = shutil.which("brew")
        if not brew_bin:
            print("\x1b[31m✖ Homebrew is not installed or not in PATH.\x1b[0m")
            return 0
        ver = subprocess.run(["brew", "--version"], capture_output=True, text=True, timeout=10).stdout.splitlines()[0]
        prefix = subprocess.run(["brew", "--prefix"], capture_output=True, text=True, timeout=10).stdout.strip()
        taps = subprocess.run(["brew", "tap"], capture_output=True, text=True, timeout=10).stdout.strip().replace("\n", ", ")
        print(f"  • Homebrew Version:  {ver}")
        print(f"  • Homebrew Prefix:   {prefix}")
        print(f"  • Active Taps:       {taps or 'None'}\n")
        return 0
    if sub == "doctor":
        run_doctor_report()
        return 0
    if sub == "check":
        brewfile = Path(root) / "Brewfile"
        if brewfile.is_file() and shutil.which("brew"):
            return int(subprocess.run(["brew", "bundle", "check", "--file", str(brewfile)], cwd=root, timeout=60).returncode)
        print("Optional external CLI tools: sqlite3, jq, ripgrep (rg), fd, ffmpeg, imagemagick.")
        return 0
    if sub in ("install-deps", "bundle"):
        if not shutil.which("brew"):
            print("Homebrew not installed.", file=sys.stderr)
            return 1
        brewfile = Path(root) / "Brewfile"
        if brewfile.is_file():
            return int(subprocess.run(["brew", "bundle", "--file", str(brewfile)], cwd=root, timeout=300).returncode)
        return int(subprocess.run(["brew", "install", "sqlite", "jq", "ripgrep", "fd", "ffmpeg"], timeout=300).returncode)
    print(f"Unknown brew subcommand: {sub}. Valid: status | doctor | check | install-deps", file=sys.stderr)
    return 1


def _handle_list(raw_args: list[str], apps: list[DetectedApp], kpis: dict[str, int], categories: list[str]) -> int:
    is_json = "--json" in raw_args or "-j" in raw_args
    apps_only = "--apps" in raw_args or "-a" in raw_args
    cli_only = "--cli" in raw_args or "-c" in raw_args
    demos_only = "--demos" in raw_args or "-d" in raw_args

    cat_filter = ""
    for flag in ("--category", "-C"):
        if flag in raw_args:
            idx = raw_args.index(flag)
            if idx + 1 < len(raw_args):
                cat_filter = raw_args[idx + 1].lower()

    search_filter = ""
    for flag in ("--search", "-s"):
        if flag in raw_args:
            idx = raw_args.index(flag)
            if idx + 1 < len(raw_args):
                search_filter = raw_args[idx + 1].lower()

    filtered = list(apps)
    if apps_only:
        filtered = [a for a in filtered if a.source == "rad_studio"]
    if cli_only:
        filtered = [a for a in filtered if a.source == "cli_tool"]
    if demos_only:
        filtered = [a for a in filtered if a.source == "rad_demo"]
    if cat_filter:
        filtered = [a for a in filtered if cat_filter in a.category.lower()]
    if search_filter:
        filtered = [
            a
            for a in filtered
            if search_filter in a.name.lower()
            or search_filter in _stem_of(a)
            or search_filter in a.category.lower()
            or search_filter in a.description.lower()
        ]

    if is_json:
        payload = {
            "suite": SUITE_NAME,
            "version": SUITE_VERSION,
            "count": len(filtered),
            "kpis": kpis,
            "categories": categories,
            "tools": [
                {
                    "id": t.id,
                    "name": _stem_of(t),
                    "displayName": t.name,
                    "type": _source_label(t.source),
                    "category": t.category,
                    "description": t.description,
                    "command": f"python3 cli_apps/codecaine_suite_cli.py run {_stem_of(t)}",
                    "script": t.path,
                }
                for t in filtered
            ],
        }
        print(json.dumps(payload, indent=2))
        return 0

    print_banner()
    print(
        f"\x1b[1m📊 Catalog Overview:\x1b[0m {kpis['total']} Total Tools "
        f"(\x1b[32m{kpis['radStudios']} GUI Studios\x1b[0m | "
        f"\x1b[34m{kpis['cliTools']} CLI Tools\x1b[0m | "
        f"\x1b[35m{kpis['demos']} Demos\x1b[0m)\n"
    )
    print(f"Showing {len(filtered)} matching tools:\n")
    print(f" {'TYPE'.ljust(12)} | {'NAME'.ljust(32)} | {'CATEGORY'.ljust(24)} | RUN COMMAND")
    print("-" * 12 + "-+-" + "-" * 32 + "-+-" + "-" * 24 + "-+-" + "-" * 34)
    for t in filtered:
        color = "\x1b[32m" if t.source == "rad_studio" else ("\x1b[34m" if t.source == "cli_tool" else "\x1b[35m")
        type_str = f"{color}{_source_label(t.source).ljust(12)}\x1b[0m"
        name_str = t.name[:32].ljust(32)
        cat_str = t.category[:24].ljust(24)
        cmd_str = f"\x1b[33mpython3 cli_apps/codecaine_suite_cli.py run {_stem_of(t)}\x1b[0m"
        print(f" {type_str} | {name_str} | {cat_str} | {cmd_str}")
    print("\n\x1b[2mTip: Run any tool with: python3 cli_apps/codecaine_suite_cli.py run <name>\x1b[0m\n")
    return 0


def main(argv: list[str] | None = None) -> int:
    raw_args = list(argv) if argv is not None else sys.argv[1:]
    first_arg = raw_args[0].lower() if raw_args else ""

    if first_arg in ("--version", "-v", "version"):
        print(f"{SUITE_NAME} v{SUITE_VERSION} (Python v{platform.python_version()}, {sys.platform}-{platform.machine()})")
        return 0

    if first_arg in ("--help", "-h", "help"):
        print_help()
        return 0

    root = get_project_root()
    scan = scan_all_applications(root)
    apps: list[DetectedApp] = scan["apps"]
    kpis, categories = _compute_kpis(apps)

    if first_arg in ("list", "ls", "--list"):
        return _handle_list(raw_args[1:], apps, kpis, categories)

    if first_arg in ("search", "find"):
        term = " ".join(raw_args[1:]).strip().lower()
        if not term:
            print("\x1b[31mUsage:\x1b[0m codecaine search <term>", file=sys.stderr)
            return 1
        matches = [
            a
            for a in apps
            if term in a.name.lower()
            or term in _stem_of(a)
            or term in a.category.lower()
            or term in a.description.lower()
        ]
        print_banner()
        print(f'\x1b[1mSearch results for "{term}" ({len(matches)} matches):\x1b[0m\n')
        for m in matches:
            print(f" ⚡ \x1b[1m{m.name}\x1b[0m (\x1b[36m{_source_label(m.source)}\x1b[0m) [{m.category}]")
            print(f"    \x1b[2m{m.description}\x1b[0m")
            print(f"    \x1b[33mpython3 cli_apps/codecaine_suite_cli.py run {_stem_of(m)}\x1b[0m\n")
        return 0

    if first_arg == "run":
        if len(raw_args) < 2:
            print("\x1b[31mUsage:\x1b[0m codecaine run <tool_name_or_id> [arguments...]", file=sys.stderr)
            return 1
        target = raw_args[1]
        tool = find_tool(target, apps)
        if not tool:
            print(f"\x1b[31m❌ Error:\x1b[0m Tool '{target}' not found in {SUITE_NAME}.", file=sys.stderr)
            print(f"Run \x1b[33msearch {target}\x1b[0m or \x1b[33mlist\x1b[0m to find available tools.", file=sys.stderr)
            return 1
        return execute_tool(tool, raw_args[2:])

    if first_arg == "app":
        if len(raw_args) < 2:
            print("\x1b[31mUsage:\x1b[0m codecaine app <studio_name> [arguments...]", file=sys.stderr)
            return 1
        target = raw_args[1]
        studios = [a for a in apps if a.source == "rad_studio"]
        tool = find_tool(target, studios) or find_tool(target, apps)
        if not tool:
            print(f"\x1b[31m❌ Error:\x1b[0m Studio application '{target}' not found.", file=sys.stderr)
            return 1
        return execute_tool(tool, raw_args[2:])

    if first_arg == "cli":
        if len(raw_args) < 2:
            print("\x1b[31mUsage:\x1b[0m codecaine cli <tool_name> [arguments...]", file=sys.stderr)
            return 1
        target = raw_args[1]
        cli_tools = [a for a in apps if a.source == "cli_tool"]
        tool = find_tool(target, cli_tools) or find_tool(target, apps)
        if not tool:
            print(f"\x1b[31m❌ Error:\x1b[0m CLI utility '{target}' not found.", file=sys.stderr)
            return 1
        return execute_tool(tool, raw_args[2:])

    if first_arg == "demo":
        if len(raw_args) < 2:
            print("\x1b[31mUsage:\x1b[0m codecaine demo <demo_name> [arguments...]", file=sys.stderr)
            return 1
        target = raw_args[1]
        demos = [a for a in apps if a.source == "rad_demo"]
        tool = find_tool(target, demos) or find_tool(target, apps)
        if not tool:
            print(f"\x1b[31m❌ Error:\x1b[0m Demo '{target}' not found.", file=sys.stderr)
            return 1
        return execute_tool(tool, raw_args[2:])

    if first_arg == "launcher":
        launcher_tool = find_tool("launcher_studio", apps)
        if launcher_tool:
            return execute_tool(launcher_tool, raw_args[1:])
        print("Launcher Studio not found; running launcher_cli instead.")
        launcher_cli = find_tool("launcher_cli", apps)
        if launcher_cli:
            return execute_tool(launcher_cli, raw_args[1:])
        return 1

    if first_arg == "launcher-cli":
        launcher_cli = find_tool("launcher_cli", apps)
        if launcher_cli:
            return execute_tool(launcher_cli, raw_args[1:])
        print("launcher_cli not found.", file=sys.stderr)
        return 1

    if first_arg in ("doctor", "status"):
        run_doctor_report()
        return 0

    if first_arg in ("upgrade", "update"):
        return handle_upgrade_command(raw_args[1:])

    if first_arg == "brew":
        return handle_brew_subcommand(raw_args[1:])

    if first_arg == "info":
        print_banner()
        has_brew = shutil.which("brew") is not None
        brew_prefix = "N/A"
        if has_brew:
            brew_prefix = subprocess.run(["brew", "--prefix"], capture_output=True, text=True).stdout.strip() or "/opt/homebrew"
        method = detect_install_method(root)
        print(
            f"""
\x1b[1mSystem Environment:\x1b[0m
  OS Platform:        {platform.system()} {platform.release()} ({platform.machine()})
  Platform Tag:       {sys.platform}-{platform.machine()}
  Python Runtime:     v{platform.python_version()} ({platform.python_implementation()})
  CPUs / Cores:       {os.cpu_count() or 1}x

\x1b[1mCodecaine Utility Suite:\x1b[0m
  Suite Version:      {SUITE_VERSION}
  Install Method:     {method}
  Install Root:       {root}
  Total Tools:        {kpis['total']}
  • GUI Studios:      {kpis['radStudios']}
  • CLI Utilities:    {kpis['cliTools']}
  • Showcase Demos:   {kpis['demos']}
  • Active Favorites: {kpis['favorites']}

\x1b[1mHomebrew Integration:\x1b[0m
  Homebrew Installed: {chr(27) + '[32m✔ YES' + chr(27) + '[0m' if has_brew else chr(27) + '[31m✖ NO' + chr(27) + '[0m'}
  Homebrew Prefix:    {brew_prefix}
"""
        )
        return 0

    if first_arg and not first_arg.startswith("-"):
        tool = find_tool(first_arg, apps)
        if tool:
            return execute_tool(tool, raw_args[1:])

    print_help()
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
