#!/usr/bin/env python3
"""IP address and CIDR subnet inspector CLI (`ipinfo`) ported from `bun_rad_studio/cli_apps/ipinfo_cli.ts`."""

from __future__ import annotations

import csv
import io
import ipaddress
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


def _cidr_or_ip_dict(target: str) -> dict[str, Any]:
    s = target.strip()
    if "/" in s:
        net = ipaddress.ip_network(s, strict=False)
        return {
            "cidr": net.with_prefixlen,
            "network": str(net.network_address),
            "netmask": str(net.netmask),
            "broadcast": str(net.broadcast_address),
            "prefixLength": net.prefixlen,
            "totalHosts": net.num_addresses,
            "ipVersion": f"IPv{net.version}",
            "private": net.is_private,
        }
    try:
        ip = ipaddress.ip_address(s)
    except ValueError:
        resolved = socket.gethostbyname(s)
        ip = ipaddress.ip_address(resolved)
    return {
        "ip": str(ip),
        "ipVersion": f"IPv{ip.version}",
        "private": ip.is_private,
        "loopback": ip.is_loopback,
        "multicast": ip.is_multicast,
    }


def _enrich_public_ip(ip_str: str, token: str = "") -> dict[str, Any] | None:
    try:
        ip_obj = ipaddress.ip_address(ip_str)
        if ip_obj.is_private or ip_obj.is_loopback or ip_obj.is_multicast:
            return None
    except ValueError:
        return None
    url = f"https://ipinfo.io/{ip_str}/json" + (f"?token={token}" if token else "")
    resp = Stdlib.httpRequest("GET", url, timeout=4.0)
    if resp.ok:
        try:
            data = json.loads(resp.body)
            if isinstance(data, dict):
                return data
        except Exception:
            pass
    return None


def _inspect_one(target: str, *, token: str = "", field: str = "", as_json: bool = False, as_csv: bool = False) -> str:
    try:
        info = _cidr_or_ip_dict(target)
    except Exception as exc:
        return f"Invalid IP/CIDR or hostname '{target}': {exc}"

    if "ip" in info:
        extra = _enrich_public_ip(info["ip"], token=token)
        if extra:
            info.update(extra)

    if field:
        return str(info.get(field, ""))
    if as_json:
        return json.dumps(info, indent=2)
    if as_csv:
        buf = io.StringIO()
        writer = csv.DictWriter(buf, fieldnames=list(info.keys()))
        writer.writeheader()
        writer.writerow(info)
        return buf.getvalue().rstrip("\n")

    if "/" in target or "ip" not in info:
        return sys_tools_engine.run_ipinfo(target)

    if len(info) <= 5:
        return sys_tools_engine.run_ipinfo(info["ip"])

    lines = [f"{k:<14}: {v}" for k, v in info.items()]
    return "\n".join(lines)


def main(argv: list[str] | None = None) -> int:
    app = SimpleCLI.newApp("ipinfo", "2.0.0").setDescription(
        "Look up details for an IP address, calculate CIDR subnet, or inspect network interfaces."
    )
    app.addFlagBool("local", "l", False, "Show local network interfaces and IP addresses")
    app.addFlagString("token", "t", "", "Use API token")
    app.addFlagString("field", "f", "", "Lookup specific field (e.g. country, org, city, loc)")
    app.addFlagBool("json", "j", False, "Output in JSON format")
    app.addFlagBool("csv", "c", False, "Output in CSV format")
    app.addFlagString("bulk", "b", "", 'Lookup multiple IPs from a file or stdin ("-")')
    app.addFlagBool("nocolor", "", False, "Disable colored output")

    if not app.parseCli(argv):
        return 0

    if app.getFlagBool("nocolor"):
        app.setNoColor(True)

    local = app.getFlagBool("local")
    token = app.getFlagString("token")
    field = app.getFlagString("field")
    as_json = app.getFlagBool("json")
    as_csv = app.getFlagBool("csv")
    bulk_file = app.getFlagString("bulk")

    pos_args = app.getPositionalArgs()
    raw_target = pos_args[0] if pos_args else ""
    if raw_target == "-" and not bulk_file:
        bulk_file = "-"

    _ = (Ansi, colors)

    if local:
        ifaces = ScliSys.networkInterfaces()
        if as_json:
            print(json.dumps(ifaces, indent=2))
            return 0
        if as_csv:
            rows: list[dict[str, Any]] = []
            for name, addrs in ifaces.items():
                for addr in addrs:
                    rows.append({"interface": name, "address": addr})
            buf = io.StringIO()
            writer = csv.DictWriter(buf, fieldnames=["interface", "address"])
            writer.writeheader()
            writer.writerows(rows)
            print(buf.getvalue().rstrip("\n"))
            return 0
        app.banner("Local Network Interfaces", f"Host: {ScliSys.osHostname()}")
        table_rows: list[list[str]] = []
        for name, addrs in ifaces.items():
            for addr in addrs:
                family = "IPv6" if ":" in addr else "IPv4"
                table_rows.append([name, family, addr])
        app.table(["Interface", "Family", "Address"], table_rows)
        return 0

    if bulk_file:
        if bulk_file == "-":
            lines = [ln.strip() for ln in sys.stdin.read().splitlines() if ln.strip()]
        else:
            p = Path(bulk_file)
            if not p.is_file():
                app.error(f"Bulk file not found: {bulk_file}")
                return 1
            lines = [ln.strip() for ln in p.read_text(encoding="utf-8").splitlines() if ln.strip()]
        results: list[dict[str, Any]] = []
        for item in lines:
            if as_json or as_csv:
                try:
                    results.append(_cidr_or_ip_dict(item))
                except Exception as exc:
                    results.append({"target": item, "error": str(exc)})
            else:
                print(_inspect_one(item, token=token, field=field))
                print()
        if as_json:
            print(json.dumps(results, indent=2))
        elif as_csv:
            all_keys = list(dict.fromkeys(k for r in results for k in r.keys()))
            buf = io.StringIO()
            writer = csv.DictWriter(buf, fieldnames=all_keys)
            writer.writeheader()
            writer.writerows(results)
            print(buf.getvalue().rstrip("\n"))
        return 0

    target = raw_target
    if not target:
        local_ip = ScliSys.localIp()
        target = local_ip or "127.0.0.1"

    print(_inspect_one(target, token=token, field=field, as_json=as_json, as_csv=as_csv))
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
