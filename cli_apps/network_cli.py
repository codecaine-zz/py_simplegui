#!/usr/bin/env python3
"""Network Forensics Studio CLI -- TCP Port Scanner, DNS Resolver & HTTP TTFB Probe."""

from __future__ import annotations

import concurrent.futures
import json
import shutil
import socket
import subprocess
import sys
import time
import urllib.parse
import urllib.request
from pathlib import Path
from typing import Any

_ROOT = str(Path(__file__).resolve().parent.parent)
if _ROOT not in sys.path:
    sys.path.insert(0, _ROOT)

from py_simplegui.simplecli import AlertKind, Ansi, SimpleCLI, Stdlib, Sys as ScliSys, TaskStatus


def _build_app() -> SimpleCLI:
    app = SimpleCLI.newApp("network-cli", "1.0.0").setDescription(
        "TCP Socket Port Scanner, DNS Resolver & HTTP TTFB Latency Probe"
    )
    app.addFlagString("scan", "s", "", "Target host to scan for open TCP ports (e.g. 127.0.0.1, localhost)")
    app.addFlagString(
        "ports",
        "p",
        "80,443,3000,4567,5173,5432,6379,8080",
        "Comma-separated port numbers or range (e.g. 80-90)",
    )
    app.addFlagInt("timeout", "t", 500, "Socket connect timeout in ms")
    app.addFlagString("dns", "d", "", "Domain name to resolve DNS records (e.g. google.com)")
    app.addFlagString("record", "r", "ALL", "DNS record type: A, AAAA, MX, TXT, NS, ALL")
    app.addFlagString("probe", "P", "", "URL to probe for HTTP Time-To-First-Byte (TTFB)")
    app.addFlagBool("json", "j", False, "Output results as JSON")
    return app


def _check_port(host: str, port: int, timeout_ms: int) -> dict[str, Any]:
    start = time.perf_counter()
    timeout_sec = max(0.05, timeout_ms / 1000.0)
    try:
        with socket.create_connection((host, int(port)), timeout=timeout_sec):
            elapsed = round((time.perf_counter() - start) * 1000.0)
            return {"port": int(port), "status": "OPEN", "elapsed": elapsed}
    except Exception:
        elapsed = round((time.perf_counter() - start) * 1000.0)
        return {"port": int(port), "status": "CLOSED", "elapsed": elapsed}


def _run_port_scan(app: SimpleCLI, host: str, is_json: bool) -> int:
    port_str = app.getFlagString("ports")
    timeout = app.getFlagInt("timeout") or 500
    ports_to_scan: list[int] = []

    if "-" in port_str and "," not in port_str:
        parts = [p.strip() for p in port_str.split("-", 1)]
        try:
            start_p = int(parts[0] or "80")
            end_p = int(parts[1] or "80")
            ports_to_scan = list(range(start_p, end_p + 1))
        except ValueError:
            ports_to_scan = [80]
    else:
        for tok in port_str.split(","):
            tok = tok.strip()
            if tok.isdigit():
                ports_to_scan.append(int(tok))

    app.info(f"Scanning {len(ports_to_scan)} ports on {host} (timeout: {timeout}ms)...")
    workers = max(1, min(len(ports_to_scan), 32))
    with concurrent.futures.ThreadPoolExecutor(max_workers=workers) as pool:
        results = list(pool.map(lambda p: _check_port(host, p, timeout), ports_to_scan))

    if is_json:
        print(json.dumps(results, indent=2))
        return 0

    open_ports = [r for r in results if r["status"] == "OPEN"]
    app.success(f"Found {len(open_ports)} OPEN ports:")
    app.table(
        ["Port", "Status", "Latency"],
        [
            [
                str(r["port"]),
                app.green("OPEN") if r["status"] == "OPEN" else app.red("CLOSED"),
                f"{r['elapsed']}ms",
            ]
            for r in results
        ],
    )
    return 0


def _resolve_via_dig(domain: str, qtype: str) -> list[str]:
    if not shutil.which("dig") or not domain or domain.startswith("-"):
        return []
    try:
        res = subprocess.run(
            ["dig", "+short", domain, qtype],
            capture_output=True,
            text=True,
            timeout=5.0,
        )
        if res.returncode == 0 and res.stdout:
            return [ln.strip() for ln in res.stdout.splitlines() if ln.strip()]
    except Exception:
        pass
    return []


def _run_dns(app: SimpleCLI, domain: str, is_json: bool) -> int:
    rec_type = app.getFlagString("record").upper()
    app.info(f"Resolving DNS for {domain} (Record: {rec_type})...")
    records: dict[str, Any] = {}

    try:
        if rec_type in ("A", "ALL"):
            try:
                infos = socket.getaddrinfo(domain, None, socket.AF_INET)
                records["A"] = sorted({info[4][0] for info in infos})
            except Exception:
                records["A"] = []
        if rec_type in ("AAAA", "ALL"):
            try:
                infos = socket.getaddrinfo(domain, None, socket.AF_INET6)
                records["AAAA"] = sorted({info[4][0] for info in infos})
            except Exception:
                records["AAAA"] = []
        if rec_type in ("MX", "ALL"):
            records["MX"] = _resolve_via_dig(domain, "MX")
        if rec_type in ("TXT", "ALL"):
            records["TXT"] = _resolve_via_dig(domain, "TXT")
        if rec_type in ("NS", "ALL"):
            records["NS"] = _resolve_via_dig(domain, "NS")

        if is_json:
            print(json.dumps(records, indent=2))
            return 0

        for rtype, data in records.items():
            app.panel(
                f"DNS [{rtype}] Records",
                json.dumps(data, indent=2) if isinstance(data, list) and data else "None found",
            )
        return 0
    except Exception as err:
        app.error(f"DNS query failed: {err}")
        return 1


def _run_probe(app: SimpleCLI, url: str, is_json: bool) -> int:
    parsed_u = urllib.parse.urlparse(str(url or "").strip())
    if parsed_u.scheme.lower() not in ("http", "https") or not parsed_u.hostname:
        app.error("HTTP probe only supports http:// and https:// URLs.")
        return 1
    app.info(f"Probing TTFB latency for {url}...")
    start = time.perf_counter()
    try:
        req = urllib.request.Request(parsed_u.geturl(), headers={"User-Agent": "py_simplegui-network-cli/1.0"})
        with urllib.request.urlopen(req, timeout=20.0) as resp:
            ttfb = f"{(time.perf_counter() - start) * 1000.0:.2f}"
            body = resp.read(16 * 1024 * 1024)
            total_time = f"{(time.perf_counter() - start) * 1000.0:.2f}"
            status_code = resp.status
            status_text = getattr(resp, "reason", "OK") or "OK"

        if is_json:
            print(
                json.dumps(
                    {
                        "url": url,
                        "status": status_code,
                        "ttfbMs": ttfb,
                        "totalMs": total_time,
                        "sizeBytes": len(body),
                    },
                    indent=2,
                )
            )
            return 0

        app.success(f"Probe completed in {total_time}ms:")
        app.printKv(
            {
                "Endpoint": url,
                "HTTP Status": f"{status_code} {status_text}",
                "TTFB Latency": f"{ttfb}ms",
                "Total Roundtrip": f"{total_time}ms",
                "Payload Size": f"{len(body)} bytes",
            }
        )
        return 0
    except Exception as err:
        app.error(f"Probe failed: {err}")
        return 1


def main(argv: list[str] | None = None) -> int:
    app = _build_app()
    if not app.parseCli(argv):
        return 0

    is_json = app.getFlagBool("json")
    if not is_json:
        app.banner("Network Forensics Studio CLI", "v1.0.0 - Sockets & DNS Exploration")

    scan_host = app.getFlagString("scan")
    dns_domain = app.getFlagString("dns")
    probe_url = app.getFlagString("probe")

    if scan_host:
        return _run_port_scan(app, scan_host, is_json)
    if dns_domain:
        return _run_dns(app, dns_domain, is_json)
    if probe_url:
        return _run_probe(app, probe_url, is_json)
    return _run_port_scan(app, "127.0.0.1", is_json)


if __name__ == "__main__":
    raise SystemExit(main())
