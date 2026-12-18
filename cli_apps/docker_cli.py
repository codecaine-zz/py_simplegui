#!/usr/bin/env python3
"""Docker Container & Image Management Dashboard."""

from __future__ import annotations

import sys
from pathlib import Path

_ROOT = str(Path(__file__).resolve().parent.parent)
if _ROOT not in sys.path:
    sys.path.insert(0, _ROOT)

from py_simplegui.simplecli import SimpleCLI, Sys as ScliSys


def main(argv: list[str] | None = None) -> int:
    app = SimpleCLI.newApp("docker-cli", "1.0.0").setDescription(
        "Docker Container & Image Management Dashboard"
    )
    app.addFlagBool("ps", "p", False, "List running containers")
    app.addFlagBool("images", "i", False, "List local container images")
    app.addFlagBool("prune", "c", False, "Clean up dangling containers and caches")

    if not app.parseCli(argv):
        return 0

    app.banner("Docker Terminal Pilot", "v1.0.0 - Container Ecosystem Hub")

    docker_ver, code = ScliSys.exec("docker --version")
    if code != 0:
        app.warn("Docker daemon or CLI not detected in system PATH.")
        return 0

    app.printKv(
        {
            "Docker Version": docker_ver,
            "Host Daemon": ScliSys.execOr('docker info --format "{{.ServerVersion}}"', "Running"),
        }
    )

    if app.getFlagBool("prune"):
        app.step(1, "Pruning Dangling Containers & Caches")
        prune_out, prune_code = ScliSys.exec("docker system prune -f")
        if prune_code == 0:
            app.success(prune_out or "Docker system prune completed.")
        else:
            app.warn(prune_out or "Docker prune failed.")

    if app.getFlagBool("images"):
        img_out, img_code = ScliSys.exec(
            'docker images --format "{{.Repository}}\t{{.Tag}}\t{{.ID}}\t{{.Size}}"'
        )
        if img_code == 0 and img_out:
            rows = [line.split("\t") for line in img_out.splitlines() if line.strip()]
            app.step(1, "Local Container Images")
            app.table(["Repository", "Tag", "Image ID", "Size"], rows)
        else:
            app.info("No local container images found.")
        if not app.getFlagBool("ps"):
            return 0

    ps_out, _ = ScliSys.exec('docker ps --format "{{.ID}}\t{{.Image}}\t{{.Status}}\t{{.Names}}"')
    if ps_out:
        rows = [line.split("\t") for line in ps_out.splitlines() if line.strip()]
        app.step(1, "Active Running Containers")
        app.table(["Container ID", "Image", "Status", "Names"], rows)
    else:
        app.info("No active containers currently running.")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
