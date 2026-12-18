#!/usr/bin/env python3
"""DNS Lookup, Nameserver & Latency Inspector CLI."""

from __future__ import annotations

import re
import shutil
import socket
import subprocess
import sys
from pathlib import Path

_ROOT = str(Path(__file__).resolve().parent.parent)
if _ROOT not in sys.path:
    sys.path.insert(0, _ROOT)

from py_simplegui.simplecli import SimpleCLI


def _resolve_socket(domain: str, family: int) -> list[str]:
    infos = socket.getaddrinfo(domain, None, family, socket.SOCK_STREAM)
    seen: list[str] = []
    for info in infos:
        addr = str(info[4][0])
        if addr not in seen:
            seen.append(addr)
    return seen


def _resolve_via_dig(domain: str, rtype: str) -> list[str]:
    dig_bin = shutil.which("dig")
    if dig_bin:
        proc = subprocess.run(
            [dig_bin, "+short", domain, rtype],
            capture_output=True,
            text=True,
            timeout=10,
        )
        if proc.returncode == 0:
            lines = [line.strip() for line in proc.stdout.splitlines() if line.strip()]
            if rtype == "MX":
                formatted: list[str] = []
                for line in lines:
                    parts = line.split(None, 1)
                    if len(parts) == 2:
                        formatted.append(f"{parts[1].rstrip('.')} (pri: {parts[0]})")
                    else:
                        formatted.append(line)
                return formatted
            return [line.strip('"') for line in lines]

    nslookup_bin = shutil.which("nslookup")
    if nslookup_bin:
        proc = subprocess.run(
            [nslookup_bin, f"-type={rtype}", domain],
            capture_output=True,
            text=True,
            timeout=10,
        )
        if proc.returncode == 0 and proc.stdout:
            results: list[str] = []
            for line in proc.stdout.splitlines():
                if "=" in line or "mail exchanger" in line or "nameserver" in line or "text" in line:
                    m = re.search(r"=\s*(.+)$", line)
                    if m:
                        results.append(m.group(1).strip())
            return results

    raise RuntimeError(f"Unable to query {rtype} records (dig/nslookup unavailable or no records)")


def _resolve_records(domain: str, rtype: str) -> list[str]:
    if rtype == "A":
        return _resolve_socket(domain, socket.AF_INET)
    if rtype == "AAAA":
        return _resolve_socket(domain, socket.AF_INET6)
    if rtype in ("MX", "TXT", "NS", "CNAME"):
        return _resolve_via_dig(domain, rtype)
    return _resolve_socket(domain, socket.AF_INET)


def main(argv: list[str] | None = None) -> int:
    app = SimpleCLI.newApp("dns-cli", "1.0.0").setDescription(
        "DNS Lookup, Nameserver & Latency Inspector CLI"
    )
    app.addFlagString("domain", "d", "", "Target domain name to resolve")
    app.addFlagString("type", "t", "A", "DNS record type (A, AAAA, MX, TXT, NS, CNAME)")

    if not app.parseCli(argv):
        return 0

    app.banner("DNS Resolution Studio", "v1.0.0 - Domain Name Diagnostics")

    pos = app.getPositionalArgs()
    domain = app.getFlagString("domain") or (pos[0] if pos else "google.com")
    rtype = app.getFlagString("type").upper()

    app.info(f"Resolving {rtype} records for {domain}...")
    app.resetTimer()

    try:
        records = _resolve_records(domain, rtype)
        if not records:
            raise RuntimeError(f"No {rtype} records returned")
        elapsed = app.elapsedMs()
        app.success(f"DNS resolution succeeded in {elapsed} ms:")
        app.table(
            ["Domain", "Record Type", "Resolved Value"],
            [[domain, rtype, str(r)] for r in records],
        )
        return 0
    except Exception as exc:
        app.error(f"DNS resolution failed for {domain}: {exc}")
        return 1


if __name__ == "__main__":
    raise SystemExit(main())
