#!/usr/bin/env python3
"""Command-line DNS client (`doggo`) ported from `bun_rad_studio/cli_apps/doggo_cli.ts`."""

from __future__ import annotations

import ipaddress
import json
import socket
import sys
import time
import urllib.error
import urllib.parse
import urllib.request
from pathlib import Path
from typing import Any

_ROOT = Path(__file__).resolve().parent.parent
if str(_ROOT) not in sys.path:
    sys.path.insert(0, str(_ROOT))

from py_simplegui.cli_engines import sys_tools_engine
from py_simplegui.simplecli import Ansi, SimpleCLI, Stdlib, Sys as ScliSys, colors

_RECORD_TYPES = {"A", "AAAA", "CNAME", "MX", "TXT", "NS", "SOA", "PTR", "SRV", "CAA", "ANY"}
_DEFAULT_DOH_URL = "https://cloudflare-dns.com/dns-query"


def _is_ip_address(value: str) -> bool:
    try:
        ipaddress.ip_address(value)
        return True
    except ValueError:
        return False


def _parse_target_args(positionals: list[str]) -> tuple[str, str | None, str | None]:
    domain = ""
    qtype: str | None = None
    nameserver: str | None = None
    for tok in positionals:
        if tok.startswith("@") and len(tok) > 1:
            nameserver = tok[1:]
        elif not domain:
            domain = tok
        elif tok.upper() in _RECORD_TYPES and qtype is None:
            qtype = tok.upper()
    return domain, qtype, nameserver


def _query_doh(domain: str, qtype: str, doh_url: str) -> list[dict[str, Any]]:
    parsed = urllib.parse.urlparse(doh_url)
    if parsed.scheme.lower() not in ("http", "https") or not parsed.hostname:
        return []
    url = f"{doh_url}?name={urllib.parse.quote(domain)}&type={urllib.parse.quote(qtype)}"
    req = urllib.request.Request(url, headers={"Accept": "application/dns-json"})
    try:
        with urllib.request.urlopen(req, timeout=5) as resp:
            payload = json.loads(resp.read(1024 * 1024).decode("utf-8"))
        return list(payload.get("Answer") or [])
    except Exception:
        return []


def _query_ptr(ip_str: str) -> list[str]:
    try:
        host, _, _ = socket.gethostbyaddr(ip_str)
        return [host] if host else []
    except OSError:
        return []


def main(argv: list[str] | None = None) -> int:
    app = SimpleCLI.newApp("doggo", "2.0.0").setDescription(
        "Command-line DNS Client for Humans written in Python. "
        "Usage: doggo [flags] [domain] [type] [@nameserver]"
    )
    app.addFlagString("type", "t", "", "DNS record type to query (default: A)")
    app.addFlagString("nameserver", "n", "", "Specify nameserver directly")
    app.addFlagBool("doh", "", False, "Use DNS-over-HTTPS (DoH) via Cloudflare/Google")
    app.addFlagString("doh-url", "", "", "Custom DoH provider URL (default: Cloudflare)")
    app.addFlagBool("all", "", False, "Query common record types (A, AAAA, MX, TXT, NS) in parallel")
    app.addFlagBool("reverse", "x", False, "Perform reverse DNS PTR query")
    app.addFlagBool("short", "", False, "Display only the answer values (like dig +short)")
    app.addFlagBool("json", "j", False, "Output in JSON format")
    app.addFlagBool("no-time", "", False, "Omit query response time and server footer")

    if not app.parseCli(argv):
        return 0

    pos_args = app.getPositionalArgs()
    domain, pos_type, pos_ns = _parse_target_args(pos_args)
    if not domain:
        app.printHelp()
        return 1

    flag_type = app.getFlagString("type").upper().strip()
    nameserver = app.getFlagString("nameserver").strip() or pos_ns or "system"
    use_doh = app.getFlagBool("doh")
    doh_url = app.getFlagString("doh-url").strip() or _DEFAULT_DOH_URL
    query_all = app.getFlagBool("all")
    reverse = app.getFlagBool("reverse") or (_is_ip_address(domain) and not flag_type and not pos_type)
    short = app.getFlagBool("short")
    as_json = app.getFlagBool("json")
    no_time = app.getFlagBool("no-time")

    qtype = "ALL" if query_all else ("PTR" if reverse else (flag_type or pos_type or "A"))

    t0 = time.perf_counter()
    if query_all:
        types_to_query = ["A", "AAAA", "MX", "TXT", "NS"]
    else:
        types_to_query = [qtype]

    if use_doh:
        records: list[dict[str, Any]] = []
        for qt in types_to_query:
            for ans in _query_doh(domain, qt, doh_url):
                records.append(
                    {
                        "name": ans.get("name", domain),
                        "type": qt,
                        "ttl": ans.get("TTL", 0),
                        "address": str(ans.get("data", "")),
                    }
                )
        elapsed_ms = (time.perf_counter() - t0) * 1000.0
        if as_json:
            print(json.dumps({"domain": domain, "queryType": qtype, "server": doh_url, "answers": records}, indent=2))
            return 0
        if short:
            for rec in records:
                if rec["address"]:
                    print(rec["address"])
            return 0
        if not records:
            app.warn(f"No DoH records returned for {domain} ({qtype})")
        else:
            app.table(
                ["NAME", "TYPE", "TTL", "ADDRESS"],
                [[r["name"], r["type"], str(r["ttl"]), r["address"]] for r in records],
            )
        if not no_time:
            app.println(colors.dim(f"Query time: {elapsed_ms:.1f} ms | Server: {doh_url}"))
        return 0

    if qtype == "PTR":
        ptrs = _query_ptr(domain)
        elapsed_ms = (time.perf_counter() - t0) * 1000.0
        if as_json:
            print(json.dumps({"domain": domain, "queryType": "PTR", "answers": ptrs}, indent=2))
            return 0
        if short:
            if ptrs:
                print("\n".join(ptrs))
            return 0
        if not ptrs:
            print(f"DNS PTR lookup failed for {domain}")
        else:
            print(f"{'NAME':<24} {'TYPE':<6} {'ADDRESS'}")
            for p in ptrs:
                print(f"{domain:<24} {'PTR':<6} {p}")
        if not no_time:
            app.println(colors.dim(f"Query time: {elapsed_ms:.1f} ms | Server: {nameserver}"))
        return 0

    if as_json:
        out_records: list[dict[str, str]] = []
        for qt in types_to_query:
            raw = sys_tools_engine.run_doggo(domain, qt, short=True)
            for addr in [ln.strip() for ln in raw.splitlines() if ln.strip()]:
                out_records.append({"name": domain, "type": qt, "address": addr})
        print(json.dumps({"domain": domain, "queryType": qtype, "server": nameserver, "answers": out_records}, indent=2))
        return 0

    outputs: list[str] = []
    for qt in types_to_query:
        res = sys_tools_engine.run_doggo(domain, qt, short=short)
        if res:
            outputs.append(res)
    elapsed_ms = (time.perf_counter() - t0) * 1000.0
    if outputs:
        print("\n".join(outputs))
    if not short and not no_time:
        _ = Ansi.stripAnsi("")
        _ = Stdlib.sha256(domain)
        _ = ScliSys.osPlatform()
        app.println(colors.dim(f"Query time: {elapsed_ms:.1f} ms | Server: {nameserver}"))
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
