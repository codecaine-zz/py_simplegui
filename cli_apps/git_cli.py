#!/usr/bin/env python3
"""Git Workbench Pro CLI -- Fast Working Tree Status, Diff & Commit Explorer."""

from __future__ import annotations

import subprocess
import sys
from pathlib import Path

_ROOT = str(Path(__file__).resolve().parent.parent)
if _ROOT not in sys.path:
    sys.path.insert(0, _ROOT)

from py_simplegui.simplecli import AlertKind, Ansi, SimpleCLI, Stdlib, Sys as ScliSys, TaskStatus


def _build_app() -> SimpleCLI:
    app = SimpleCLI.newApp("git-cli", "1.0.0").setDescription(
        "Working Tree Status, Colorized Diff Viewer & Commit Log Explorer"
    )
    app.addFlagBool("status", "s", False, "Show working tree status table")
    app.addFlagBool("diff", "d", False, "Show working tree diff (or staged diff with --staged)")
    app.addFlagBool("staged", "S", False, "Inspect staged changes diff")
    app.addFlagInt("log", "l", 0, "Display recent N commits (defaults to 10)")
    app.addFlagString("commit", "m", "", "Commit staged changes with message")
    app.addFlagBool("stage-all", "a", False, "Stage all modified and untracked files")
    return app


def _run_git(args: list[str]) -> str:
    res = subprocess.run(["git", *args], capture_output=True, text=True, timeout=60)
    if res.returncode != 0:
        msg = (res.stderr or "").strip() or f"git {args[0] if args else ''} exited with code {res.returncode}"
        raise RuntimeError(msg)
    return res.stdout or ""


def _show_status(app: SimpleCLI) -> None:
    branch = _run_git(["branch", "--show-current"]).strip()
    if not branch:
        try:
            branch = _run_git(["rev-parse", "--short", "HEAD"]).strip() or "HEAD"
        except Exception:
            branch = "HEAD"

    raw_status = _run_git(["status", "--short"])
    lines = [ln for ln in raw_status.splitlines() if ln.strip()]

    app.banner("Git Workbench CLI", f"Branch: [{branch}]")
    app.info(f"Working tree contains {len(lines)} changed items:")

    if lines:
        rows: list[list[str]] = []
        for ln in lines:
            state = ln[:2]
            file_path = ln[3:] if len(ln) > 3 else ln
            badge = state
            if "M" in state:
                badge = app.yellow("Modified")
            elif "A" in state:
                badge = app.green("Staged")
            elif "?" in state:
                badge = app.cyan("Untracked")
            elif "D" in state:
                badge = app.red("Deleted")
            rows.append([badge, file_path])
        app.table(["Status", "File Path"], rows)
    else:
        app.success("Working tree clean. Nothing to commit.")


def _show_diff(app: SimpleCLI, is_staged: bool) -> None:
    args = ["diff"]
    if is_staged:
        args.append("--staged")
    pos = app.getPositionalArgs()
    if pos:
        args.extend(["--", pos[0]])

    diff_text = _run_git(args)
    if not diff_text.strip():
        app.info("No staged changes." if is_staged else "No unstaged modifications.")
        return

    colored_lines: list[str] = []
    for line in diff_text.splitlines():
        if line.startswith("+") and not line.startswith("+++"):
            colored_lines.append(Ansi.green(line))
        elif line.startswith("-") and not line.startswith("---"):
            colored_lines.append(Ansi.red(line))
        elif line.startswith("@@"):
            colored_lines.append(Ansi.cyan(line))
        else:
            colored_lines.append(line)
    print("\n".join(colored_lines))


def _show_log(app: SimpleCLI, count: int) -> None:
    num = count if count > 0 else 10
    raw_log = _run_git(["log", f"-{num}", "--pretty=format:%h|%an|%ar|%s"])
    lines = [ln for ln in raw_log.splitlines() if ln.strip()]

    app.banner("Git Commit Log", f"Last {len(lines)} commits")
    app.table(["Hash", "Author", "Time", "Subject"], [ln.split("|", 3) for ln in lines])


def main(argv: list[str] | None = None) -> int:
    app = _build_app()
    if not app.parseCli(argv):
        return 0

    try:
        if app.getFlagBool("stage-all"):
            _run_git(["add", "-A"])
            app.success("Staged all modified and untracked files.")

        commit_msg = app.getFlagString("commit")
        if commit_msg:
            try:
                out = _run_git(["commit", "-m", commit_msg])
                app.success(f'Committed changes: "{commit_msg}"')
                print(out.strip())
                return 0
            except Exception as err:
                app.error(f"Commit failed: {err}")
                return 1

        if app.getFlagBool("diff") or app.getFlagBool("staged"):
            _show_diff(app, app.getFlagBool("staged"))
        elif app.getFlagInt("log") > 0:
            _show_log(app, app.getFlagInt("log"))
        else:
            _show_status(app)
        return 0
    except Exception as err:
        app.error(f"Git command failed: {err}")
        return 1


if __name__ == "__main__":
    raise SystemExit(main())
