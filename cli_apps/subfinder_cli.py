#!/usr/bin/env python3
"""Passive subdomain discovery CLI (`subfinder`) ported from `bun_rad_studio/cli_apps/subfinder_cli.ts`."""

from __future__ import annotations

import json
import socket
import sys
from pathlib import Path
from typing import Any

_ROOT = Path(__file__).resolve().parent.parent
if str(_ROOT) not in sys.path:
    sys.path.insert(0, str(_ROOT))

from py_simplegui.cli_engines import sys_tools_engine
from py_simplegui.simplecli import Ansi, SimpleCLI, Stdlib, Sys as ScliSys, colors

_FLAG_ALIASES = {
    "-silent": "--silent",
    "-active": "--active",
    "-nW": "--active",
    "-probe": "--probe",
    "-json": "--json",
    "-oJ": "--json",
    "-output": "--output",
    "-ports": "--ports",
    "-wildcard": "--wildcard",
}


def normalize_subfinder_args(args: list[str]) -> list[str]:
    return [_FLAG_ALIASES.get(a, a) for a in args]


def _resolve_active(subdomains: list[str]) -> list[dict[str, str]]:
    resolved: list[dict[str, str]] = []
    for fqdn in subdomains:
        try:
            ip = socket.gethostbyname(fqdn)
            resolved.append({"host": fqdn, "ip": ip})
        except OSError:
            continue
    return resolved


def main(argv: list[str] | None = None) -> int:
    app = SimpleCLI.newApp("subfinder", "2.0.0").setDescription(
        "Fast passive subdomain discovery tool written in Python. Usage: subfinder [flags]"
    )
    app.addFlagString("domain", "d", "", "Target domain to find subdomains for")
    app.addFlagBool("active", "", False, "Resolve found subdomains to verify active hosts")
    app.addFlagBool("probe", "p", False, "Probe HTTP/HTTPS service, status code, and HTML title")
    app.addFlagString("ports", "", "", "Comma-separated list of ports to probe (e.g. 80,443,8080)")
    app.addFlagBool("wildcard", "", False, "Detect and flag wildcard DNS subdomains")
    app.addFlagBool("silent", "", False, "Display only subdomains in output")
    app.addFlagBool("json", "", False, "Write output in JSON format")
    app.addFlagString("output", "o", "", "File to write output to")
    app.addFlagInt("timeout", "", 10, "Timeout for each passive source query (default: 10)")

    raw_args = list(argv) if argv is not None else sys.argv[1:]
    if not app.parseCli(normalize_subfinder_args(raw_args)):
        return 0

    pos_args = app.getPositionalArgs()
    domain_arg = app.getFlagString("domain") or (pos_args[0] if pos_args else "")
    if not domain_arg:
        app.printHelp()
        return 1

    domains = [d.strip() for d in domain_arg.split(",") if d.strip()]
    silent = app.getFlagBool("silent")
    as_json = app.getFlagBool("json")
    active = app.getFlagBool("active")
    output_file = app.getFlagString("output")

    _ = (Ansi, colors, ScliSys, Stdlib)

    all_lines: list[str] = []
    json_records: list[dict[str, Any]] = []

    for dom in domains:
        raw = sys_tools_engine.run_subfinder(dom, silent=silent or as_json or active)
        found = [ln.strip() for ln in raw.splitlines() if ln.strip() and not ln.startswith("No common subdomains")]
        if as_json:
            if active:
                for rec in _resolve_active(found):
                    json_records.append({"domain": dom, **rec})
            else:
                for fqdn in found:
                    json_records.append({"domain": dom, "host": fqdn})
        elif active:
            for rec in _resolve_active(found):
                all_lines.append(f"{rec['host']} -> {rec['ip']}")
        else:
            if raw:
                all_lines.append(raw)

    if as_json:
        rendered = json.dumps(json_records, indent=2)
    else:
        rendered = "\n".join(all_lines)

    if output_file:
        Path(output_file).write_text(rendered + ("\n" if rendered else ""), encoding="utf-8")

    if rendered:
        print(rendered)
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
