#!/usr/bin/env python3
"""Port Sentinel & Process Killer CLI."""

from __future__ import annotations

import dataclasses
import os
import re
import signal
import sys
from pathlib import Path

_ROOT = str(Path(__file__).resolve().parent.parent)
if _ROOT not in sys.path:
    sys.path.insert(0, _ROOT)

from py_simplegui.simplecli import AlertKind, Ansi, SimpleCLI, Sys as ScliSys


@dataclasses.dataclass
class PortEntry:
    port: int
    pid: int
    process: str
    user: str
    proto: str


def _get_listening_ports() -> list[PortEntry]:
    plat = ScliSys.osPlatform()
    entries: list[PortEntry] = []

    try:
        if plat in ("darwin", "linux"):
            out, code = ScliSys.exec("lsof -iTCP -sTCP:LISTEN -P -n")
            if code == 0 and out:
                lines = out.strip().splitlines()
                for line in lines[1:]:
                    if not line:
                        continue
                    parts = line.split()
                    if len(parts) >= 9:
                        proc = parts[0] or "unknown"
                        try:
                            pid = int(parts[1] or "0")
                        except ValueError:
                            pid = 0
                        user = parts[2] or "unknown"
                        name_field = parts[8] or ""
                        m = re.search(r":(\d+)$", name_field)
                        if m:
                            port = int(m.group(1))
                            entries.append(
                                PortEntry(
                                    port=port,
                                    pid=pid,
                                    process=proc,
                                    user=user,
                                    proto="TCP",
                                )
                            )
    except Exception:
        pass

    unique: dict[tuple[int, int], PortEntry] = {}
    for e in entries:
        unique[(e.port, e.pid)] = e

    return sorted(unique.values(), key=lambda e: e.port)


def main(argv: list[str] | None = None) -> int:
    app = SimpleCLI.newApp("port_kill_cli", "1.0.0").setDescription(
        "Inspect active listening network ports and terminate stuck dev processes"
    )
    app.addFlagInt("port", "p", 0, "Target specific TCP port to inspect or kill")
    app.addFlagBool("kill", "k", False, "Kill processes matching the specified port")
    app.addFlagBool("force", "f", False, "Force kill (SIGKILL -9)")
    app.addFlagBool("json", "j", False, "Output active listening ports as JSON")

    if not app.parseCli(argv):
        return 0

    ports = _get_listening_ports()
    target_port = app.getFlagInt("port")
    should_kill = app.getFlagBool("kill")
    force = app.getFlagBool("force")

    if app.getFlagBool("json"):
        filtered = [p for p in ports if p.port == target_port] if target_port > 0 else ports
        app.output([dataclasses.asdict(p) for p in filtered], format="json")
        return 0

    app.banner(
        "Port Sentinel & Process Killer",
        "Zero-Dependency Dev Server & Network Process Manager",
    )

    if not ports:
        app.alert(
            AlertKind.INFO,
            "Network Clean",
            "No active listening TCP ports detected.",
        )
        return 0

    if target_port > 0:
        matching = [p for p in ports if p.port == target_port]
        if not matching:
            app.alert(
                AlertKind.WARNING,
                "Port Free",
                f"No active process found listening on port {target_port}.",
            )
            return 0

        rows = [[f":{m.port}", m.pid, m.process, m.user, m.proto] for m in matching]
        app.table(["Port", "PID", "Process", "User", "Protocol"], rows)

        if should_kill:
            sig = signal.SIGKILL if force else signal.SIGTERM
            self_pid, parent_pid = os.getpid(), os.getppid()
            for m in matching:
                if m.pid <= 1 or m.pid in (self_pid, parent_pid):
                    app.println(f"  {Ansi.red('✖')} Refusing to signal protected PID {m.pid}")
                    continue
                try:
                    os.kill(m.pid, sig)
                    app.println(
                        f"  {Ansi.green('✔')} Terminated process {Ansi.bold(m.process)} "
                        f"(PID {m.pid}) on port :{m.port}"
                    )
                except Exception as exc:
                    app.println(
                        f"  {Ansi.red('✖')} Failed killing PID {m.pid}: {exc}"
                    )
        return 0

    rows = [[f":{m.port}", m.pid, m.process, m.user, m.proto] for m in ports]
    app.table(["Port", "PID", "Process", "User", "Protocol"], rows)

    if not sys.stdin.isatty():
        return 0

    choices = [f":{p.port} - {p.process} (PID: {p.pid}, user: {p.user})" for p in ports]
    choices.append("Cancel / Exit")

    idx = app.select("Select a process to terminate:", choices, len(choices) - 1)
    if idx < 0 or idx >= len(ports):
        return 0

    match = ports[idx]
    confirm_kill = app.confirm(
        f"Are you sure you want to kill {match.process} (PID {match.pid}) on port :{match.port}?",
        True,
    )
    if confirm_kill:
        if match.pid <= 1 or match.pid in (os.getpid(), os.getppid()):
            app.error(f"Refusing to signal protected PID {match.pid}")
            return 1
        try:
            os.kill(match.pid, signal.SIGTERM)
            app.println(
                f"\n{Ansi.green('✔')} Successfully killed {Ansi.bold(match.process)} "
                f"(PID {match.pid}) on port :{match.port}"
            )
        except Exception as exc:
            app.println(f"\n{Ansi.red('✖')} Error killing PID {match.pid}: {exc}")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
