#!/usr/bin/env python3
"""Homebrew Package Manager Assistant & Health Dashboard."""

from __future__ import annotations

import subprocess
import sys
from dataclasses import dataclass
from pathlib import Path

_ROOT = str(Path(__file__).resolve().parent.parent)
if _ROOT not in sys.path:
    sys.path.insert(0, _ROOT)

from py_simplegui.simplecli import SimpleCLI


@dataclass
class BrewResult:
    stdout: str
    stderr: str
    exit_code: int


def _run_brew(args: list[str]) -> BrewResult:
    try:
        proc = subprocess.run(["brew", *args], capture_output=True, text=True, timeout=60)
        return BrewResult(
            stdout=(proc.stdout or "").strip(),
            stderr=(proc.stderr or "").strip(),
            exit_code=int(proc.returncode),
        )
    except Exception as exc:
        return BrewResult(stdout="", stderr=str(exc), exit_code=127)


def main(argv: list[str] | None = None) -> int:
    app = SimpleCLI.newApp("brew-cli", "1.0.0").setDescription(
        "Homebrew Package Manager Assistant & Health Dashboard"
    )
    app.addFlagString("search", "s", "", "Search for Homebrew formula or cask")
    app.addFlagBool("list", "l", False, "List installed formulas")
    app.addFlagBool("doctor", "d", False, "Run brew doctor diagnostic check")
    app.addFlagBool("update", "u", False, "Run brew update and outdated check")

    if not app.parseCli(argv):
        return 0

    app.banner("Homebrew Companion CLI", "v1.0.0 - Package Manager Guardian")

    search_q = app.getFlagString("search").strip()
    if search_q:
        if search_q.startswith("-"):
            app.error(f'Invalid search query "{search_q}": must not start with \'-\'.')
            return 1
        app.info(f'Searching Homebrew for "{search_q}"...')
        res = _run_brew(["search", "--", search_q])
        if res.exit_code == 0 and res.stdout:
            formulas = [line.strip() for line in res.stdout.splitlines() if line.strip()]
            app.table(
                ["Search Results", "Type"],
                [[f, "formula/cask"] for f in formulas[:15]],
            )
        elif res.exit_code == 127:
            app.error(f"Homebrew executable not found: {res.stderr}")
            return 1
        else:
            app.warn(f'No formulas found matching "{search_q}"')
        return 0

    if app.getFlagBool("list"):
        app.info("Querying installed Homebrew packages...")
        res = _run_brew(["list", "--formula"])
        if res.exit_code != 0:
            app.error(f"Failed to list Homebrew formulas: {res.stderr or 'brew unavailable'}")
            return 1
        items = [line.strip() for line in res.stdout.splitlines() if line.strip()] if res.stdout else []
        app.success(f"Found {len(items)} installed formulas:")
        suffix = f" ... (+{len(items) - 20} more)" if len(items) > 20 else ""
        app.println(", ".join(items[:20]) + suffix)
        return 0

    if app.getFlagBool("doctor"):
        app.info("Running brew doctor...")
        res = _run_brew(["doctor"])
        if res.exit_code == 0:
            app.success("Your Homebrew system is ready to brew (healthy).")
            return 0
        app.warn("Brew doctor found warnings:")
        app.println(res.stdout or res.stderr)
        return 1

    if app.getFlagBool("update"):
        app.info("Running brew update & checking outdated packages...")
        upd = _run_brew(["update"])
        if upd.exit_code != 0:
            app.error(f"brew update failed: {upd.stderr or upd.stdout}")
            return 1
        outdated = _run_brew(["outdated"])
        app.success("Homebrew updated.")
        if outdated.stdout:
            app.println(outdated.stdout)
        else:
            app.info("All installed packages are up to date.")
        return 0

    brew_version = _run_brew(["--version"])
    formula_list = _run_brew(["list", "--formula"])
    cask_list = _run_brew(["list", "--cask"])
    prefix_res = _run_brew(["--prefix"])

    formula_count = (
        len([line for line in formula_list.stdout.splitlines() if line.strip()])
        if formula_list.stdout
        else 0
    )
    cask_count = (
        len([line for line in cask_list.stdout.splitlines() if line.strip()])
        if cask_list.stdout
        else 0
    )
    ver_line = brew_version.stdout.splitlines()[0] if brew_version.stdout else "Homebrew not installed"

    app.printKv(
        {
            "Homebrew Version": ver_line,
            "Installed Formulas": str(formula_count),
            "Installed Casks": str(cask_count),
            "Prefix Path": prefix_res.stdout or "/opt/homebrew",
        }
    )
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
