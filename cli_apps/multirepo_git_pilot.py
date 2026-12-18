#!/usr/bin/env python3
"""Multi-Repository Git Orchestrator."""

from __future__ import annotations

import subprocess
import sys
from pathlib import Path

_ROOT = str(Path(__file__).resolve().parent.parent)
if _ROOT not in sys.path:
    sys.path.insert(0, _ROOT)

from py_simplegui.simplecli import SimpleCLI


def _run_git_in_repo(repo_dir: Path, args: list[str]) -> tuple[str, int]:
    try:
        proc = subprocess.run(
            ["git", *args],
            cwd=str(repo_dir),
            capture_output=True,
            text=True,
            timeout=60,
        )
        return (proc.stdout or "").strip(), int(proc.returncode)
    except Exception:
        return "", 1


def main(argv: list[str] | None = None) -> int:
    app = SimpleCLI.newApp("multirepo-pilot", "1.0.0").setDescription(
        "Multi-Repository Git Orchestrator"
    )
    app.addFlagString("dir", "d", ".", "Root directory containing repositories")
    app.addFlagBool("fetch", "f", False, "Fetch remote status for all repositories")

    if not app.parseCli(argv):
        return 0

    app.banner("MultiRepo Git Pilot", "v1.0.0 - Workspace Orchestrator")

    root_dir = Path(app.getFlagString("dir")).resolve()
    if not root_dir.exists() or not root_dir.is_dir():
        app.error(f"Directory not found: {root_dir}")
        return 1

    do_fetch = app.getFlagBool("fetch")
    repos = sorted(
        entry
        for entry in root_dir.iterdir()
        if entry.is_dir() and (entry / ".git").exists()
    )

    app.info(f"Detected {len(repos)} Git repositories in {root_dir}")
    rows: list[list[str]] = []
    for repo in repos:
        if do_fetch:
            _run_git_in_repo(repo, ["fetch", "--quiet"])
        branch_out, branch_code = _run_git_in_repo(repo, ["branch", "--show-current"])
        branch = branch_out if branch_code == 0 and branch_out else "HEAD"
        status_out, status_code = _run_git_in_repo(repo, ["status", "--porcelain"])
        status = "CLEAN" if status_code == 0 and len(status_out) == 0 else "DIRTY"
        rows.append([repo.name, branch, status])

    app.table(["Repository", "Active Branch", "Status"], rows)
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
