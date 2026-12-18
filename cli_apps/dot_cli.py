#!/usr/bin/env python3
"""Dotfiles manager and symlink synchronizer."""

from __future__ import annotations

import os
import sys
from pathlib import Path

_ROOT = str(Path(__file__).resolve().parent.parent)
if _ROOT not in sys.path:
    sys.path.insert(0, _ROOT)

from py_simplegui.simplecli import SimpleCLI, Sys as ScliSys, TreeNode


def main(argv: list[str] | None = None) -> int:
    app = SimpleCLI.newApp("dot-cli", "1.0.0").setDescription(
        "Dotfiles Manager & Symlink Synchronizer"
    )
    app.addFlagString("dir", "d", "~/.dotfiles", "Path to dotfiles repository")
    app.addFlagBool("sync", "s", False, "Create symlinks in user home directory")

    if not app.parseCli(argv):
        return 0

    app.banner("Dotfiles Manager CLI", "v1.0.0 - Config Symlink Pilot")

    dot_dir = ScliSys.expandTilde(app.getFlagString("dir"))
    home = ScliSys.osHomedir()
    do_sync = app.getFlagBool("sync")

    root = TreeNode(f"dotfiles ({dot_dir})")
    common_configs = [
        ".zshrc",
        ".bashrc",
        ".gitconfig",
        ".tmux.conf",
        ".vimrc",
        ".config/nvim",
    ]

    for cfg in common_configs:
        src = Path(dot_dir) / cfg
        dst = Path(home) / cfg
        exists = src.exists()
        status = app.green("[READY]") if exists else app.dim("[MISSING]")
        if do_sync and exists:
            if dst.is_symlink() and os.path.realpath(dst) == os.path.realpath(src):
                status = app.green("[LINKED]")
            elif not dst.exists() and not dst.is_symlink():
                try:
                    dst.parent.mkdir(parents=True, exist_ok=True)
                    dst.symlink_to(src)
                    status = app.green("[LINKED]")
                except OSError as exc:
                    status = app.yellow(f"[ERR: {exc.strerror or exc}]")
            else:
                status = app.yellow("[EXISTS]")
        root.addChild(f"{cfg} -> {status}")

    app.tree(root)
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
