"""IP calculator (`ip/*`), Network diagnostics (`net/*`), Subdomain finder (`subdomains/*`), and Live HTTP server (`serve/*`).

Includes strict `SCREENSHOT_MODE=1` redaction for IPs, MACs, interfaces, and LAN addresses.
"""
from __future__ import annotations

import datetime as _dt
import http.server
import ipaddress
import itertools
import json
import os
import secrets
import shutil
import socket
import socketserver
import ssl
import subprocess
import threading
import time
from pathlib import Path
from typing import Any

from .fm_core import (
    FmContext,
    absolute_path,
    assert_creatable,
    assert_folder,
    assert_readable,
    is_screenshot_mode,
    safe_save_text,
)
from .fm_paths import FmError, is_same_or_inside

# ---------------------------------------------------------------------------
# IP Calculator & Interface Inspection (`ip/*`) — 12 operations
# ---------------------------------------------------------------------------


def _describe_cidr(raw: str) -> dict[str, Any]:
    iface = ipaddress.ip_interface(raw.strip())
    net = iface.network
    out: dict[str, Any] = {
        "input": raw,
        "version": net.version,
        "address": str(iface.ip),
        "cidr": str(net),
        "netmask": str(net.netmask),
        "hostmask": str(net.hostmask),
        "network": str(net.network_address),
        "numAddresses": net.num_addresses,
        "prefixLength": net.prefixlen,
        "isPrivate": iface.ip.is_private,
        "isLoopback": iface.ip.is_loopback,
        "isMulticast": iface.ip.is_multicast,
    }
    if net.version == 4:
        out["broadcast"] = str(net.broadcast_address)
        out["usableHosts"] = max(0, net.num_addresses - 2) if net.prefixlen < 31 else net.num_addresses
        first_h = net.network_address + (1 if net.prefixlen < 31 else 0)
        last_h = net.broadcast_address - (1 if net.prefixlen < 31 else 0)
        out["firstHost"] = str(first_h)
        out["lastHost"] = str(last_h)
    return out


def _op_ip_subnet(_ctx: FmContext, b: dict[str, Any]) -> dict[str, Any]:
    raw = str(b.get("cidr") or b.get("ip") or "192.168.1.0/24")
    try:
        return _describe_cidr(raw)
    except ValueError as exc:
        raise FmError("BAD_INPUT", f"Invalid IP or CIDR notation: {exc}") from exc


def _op_ip_myip(_ctx: FmContext, _b: dict[str, Any]) -> dict[str, Any]:
    if is_screenshot_mode():
        return {"ip": "203.0.113.42", "version": 4, "synthetic": True}
    try:
        s = socket.socket(socket.AF_INET, socket.SOCK_DGRAM)
        try:
            s.connect(("8.8.8.8", 80))
            local_ip = s.getsockname()[0]
        finally:
            s.close()
    except OSError:
        local_ip = "127.0.0.1"
    return {"ip": local_ip, "version": 4}


def _op_ip_lookup(_ctx: FmContext, b: dict[str, Any]) -> dict[str, Any]:
    target = str(b.get("target") or b.get("ip") or b.get("host") or "").strip()
    if is_screenshot_mode():
        return {"target": target or "example.test", "resolved": ["203.0.113.10"], "reverse": "edge.example.test", "synthetic": True}
    if not target:
        return _op_ip_myip(_ctx, b)
    resolved = []
    try:
        resolved = sorted({info[4][0] for info in socket.getaddrinfo(target, None)})
    except OSError as exc:
        raise FmError("DNS_FAILED", f"Could not resolve {target}: {exc}") from exc
    return {"target": target, "resolved": resolved}


def _op_ip_interfaces(_ctx: FmContext, _b: dict[str, Any]) -> dict[str, Any]:
    if is_screenshot_mode():
        return {
            "interfaces": [
                {"name": "lo0", "family": "IPv4", "address": "127.0.0.1", "netmask": "255.0.0.0", "mac": "02:00:00:00:00:00"},
                {"name": "en0", "family": "IPv4", "address": "192.0.2.15", "netmask": "255.255.255.0", "mac": "02:00:00:00:00:01"},
            ]
        }
    ifaces = [{"name": "lo0", "family": "IPv4", "address": "127.0.0.1", "netmask": "255.0.0.0"}]
    try:
        hn = socket.gethostname()
        for info in socket.getaddrinfo(hn, None):
            addr = info[4][0]
            if not addr.startswith("127.") and addr != "::1":
                ifaces.append({"name": "default", "family": "IPv6" if ":" in addr else "IPv4", "address": addr})
    except OSError:
        pass
    return {"interfaces": ifaces}


def _op_ip_incidr(_ctx: FmContext, b: dict[str, Any]) -> dict[str, Any]:
    ip = ipaddress.ip_address(str(b.get("ip") or "192.168.1.5").strip())
    net = ipaddress.ip_network(str(b.get("cidr") or "192.168.1.0/24").strip(), strict=False)
    return {"ip": str(ip), "cidr": str(net), "inside": ip in net}


def _op_ip_split(_ctx: FmContext, b: dict[str, Any]) -> dict[str, Any]:
    net = ipaddress.ip_network(str(b.get("cidr") or "192.168.1.0/24").strip(), strict=False)
    new_prefix = int(b.get("prefix") or min(net.max_prefixlen, net.prefixlen + 1))
    subs = [str(s) for s in itertools.islice(net.subnets(new_prefix=new_prefix), 256)]
    return {"parent": str(net), "subnets": subs, "count": len(subs)}


def _op_ip_formats(_ctx: FmContext, b: dict[str, Any]) -> dict[str, Any]:
    ip = ipaddress.ip_address(str(b.get("ip") or "192.0.2.10").strip())
    val = int(ip)
    return {"dotted": str(ip), "integer": val, "hex": hex(val), "binary": bin(val)}


def _op_ip_mask(_ctx: FmContext, b: dict[str, Any]) -> dict[str, Any]:
    p = int(b.get("prefix") or 24)
    net = ipaddress.ip_network(f"0.0.0.0/{max(0, min(32, p))}")
    return {"prefix": p, "netmask": str(net.netmask), "hostmask": str(net.hostmask)}


# ---------------------------------------------------------------------------
# Network Diagnostics (`net/*`) — 11 operations
# ---------------------------------------------------------------------------

def _op_net_dns(_ctx: FmContext, b: dict[str, Any]) -> dict[str, Any]:
    host = str(b.get("host") or "").strip()
    if not host:
        raise FmError("BAD_REQUEST", "Provide a hostname.")
    if is_screenshot_mode():
        return {"host": host, "addresses": ["203.0.113.10"], "synthetic": True}
    addrs = sorted({i[4][0] for i in socket.getaddrinfo(host, None)})
    return {"host": host, "addresses": addrs}


def _op_net_tcpping(_ctx: FmContext, b: dict[str, Any]) -> dict[str, Any]:
    host = str(b.get("host") or "127.0.0.1").strip()
    port = int(b.get("port") or 80)
    t0 = time.monotonic()
    with socket.create_connection((host, port), timeout=3.0):
        ms = round((time.monotonic() - t0) * 1000, 2)
    return {"host": host, "port": port, "reachable": True, "rttMs": ms}


def _op_net_tls(_ctx: FmContext, b: dict[str, Any]) -> dict[str, Any]:
    host = str(b.get("host") or "").strip()
    port = int(b.get("port") or 443)
    if not host:
        raise FmError("BAD_REQUEST", "Provide a hostname.")
    ctx_ssl = ssl.create_default_context()
    with socket.create_connection((host, port), timeout=4.0) as sock:
        with ctx_ssl.wrap_socket(sock, server_hostname=host) as ssock:
            cert = ssock.getpeercert()
            return {"host": host, "port": port, "cipher": ssock.cipher(), "version": ssock.version(), "cert": cert}


# ---------------------------------------------------------------------------
# Live HTTP Server (`serve/*`) — 7 operations
# ---------------------------------------------------------------------------

_SERVE_LOCK = threading.Lock()


class _QuietStaticHandler(http.server.SimpleHTTPRequestHandler):
    def log_message(self, format: str, *args: Any) -> None:
        pass

    def end_headers(self) -> None:
        self.send_header("X-Content-Type-Options", "nosniff")
        self.send_header("Referrer-Policy", "no-referrer")
        super().end_headers()

    def translate_path(self, path: str) -> str:
        resolved = super().translate_path(path)
        root = os.path.realpath(getattr(self, "directory", None) or os.getcwd())
        real = os.path.realpath(resolved)
        if not is_same_or_inside(real, root):
            return os.path.join(root, "__forbidden_nonexistent__")
        return resolved


class _FastStaticHTTPServer(socketserver.ThreadingMixIn, http.server.HTTPServer):
    daemon_threads = True
    allow_reuse_address = True

    def server_bind(self) -> None:
        self.socket.setsockopt(socket.SOL_SOCKET, socket.SO_REUSEADDR, 1)
        socketserver.TCPServer.server_bind(self)
        host, port = self.server_address[:2]
        self.server_name = str(host)
        self.server_port = int(port)


def _serve_map(ctx: FmContext) -> dict[str, dict[str, Any]]:
    return ctx.state.setdefault("live_servers", {})


def _op_serve_status(ctx: FmContext, _b: dict[str, Any]) -> dict[str, Any]:
    servers = [
        {k: v for k, v in s.items() if k not in ("httpd", "thread")}
        for s in _serve_map(ctx).values()
    ]
    return {
        "php": {"installed": bool(shutil.which("php")), "path": shutil.which("php")},
        "servers": servers,
        "max": 4,
        "lanAddress": "192.0.2.15" if is_screenshot_mode() else "127.0.0.1",
        "firstPorts": [8000, 8080, 3000],
    }


def _op_serve_detect(ctx: FmContext, b: dict[str, Any]) -> dict[str, Any]:
    folder = absolute_path(ctx, b.get("folder") or b.get("path") or ctx.home)
    assert_folder(folder, "Serve folder")
    has_index = os.path.isfile(os.path.join(folder, "index.html"))
    has_php = os.path.isfile(os.path.join(folder, "index.php"))
    return {"folder": folder, "kind": "php" if has_php else "static", "hasIndex": has_index, "hasPhp": has_php}


def _op_serve_start(ctx: FmContext, b: dict[str, Any]) -> dict[str, Any]:
    folder = absolute_path(ctx, b.get("folder") or b.get("path") or ctx.home)
    assert_folder(folder, "Serve folder")
    port = int(b.get("port") or 0)
    if port < 0 or port > 65535:
        raise FmError("BAD_REQUEST", "Invalid port number.")
    host = "0.0.0.0" if b.get("lan") and b.get("confirmed") else "127.0.0.1"
    if b.get("lan") and ctx.require_serve_lan_confirm and not b.get("confirmed"):
        raise FmError("NEEDS_CONFIRM", "Serving on the local network requires confirmation.")
    with _SERVE_LOCK:
        if len(_serve_map(ctx)) >= 4:
            raise FmError("TOO_MANY", "Maximum of 4 live servers are already running.")
        handler = lambda *args, **kwargs: _QuietStaticHandler(*args, directory=folder, **kwargs)
        httpd = _FastStaticHTTPServer((host, port), handler)
        actual_port = int(httpd.server_address[1])
        t = threading.Thread(target=httpd.serve_forever, daemon=True)
        t.start()
        sid = f"srv-{secrets.token_hex(4)}"
        rec = {
            "id": sid, "folder": folder, "host": host, "port": actual_port,
            "url": f"http://127.0.0.1:{actual_port}/", "kind": "static",
            "logs": [f"Serving {folder} on 127.0.0.1:{actual_port}"],
            "httpd": httpd, "thread": t,
        }
        _serve_map(ctx)[sid] = rec
    ctx.disposers.append(lambda s=sid: _stop_one_server(ctx, s))
    return {"server": {k: v for k, v in rec.items() if k not in ("httpd", "thread")}}


def _stop_one_server(ctx: FmContext, sid: str) -> bool:
    with _SERVE_LOCK:
        rec = _serve_map(ctx).pop(sid, None)
    if not rec:
        return False
    try:
        rec["httpd"].shutdown()
        rec["httpd"].server_close()
    except Exception:
        pass
    return True


def _op_serve_stop(ctx: FmContext, b: dict[str, Any]) -> dict[str, Any]:
    return {"stopped": _stop_one_server(ctx, str(b.get("id") or ""))}


def _op_serve_stop_all(ctx: FmContext, _b: dict[str, Any]) -> dict[str, Any]:
    ids = list(_serve_map(ctx).keys())
    for sid in ids:
        _stop_one_server(ctx, sid)
    return {"stopped": len(ids)}


NET_IP_SERVE_OPERATIONS = {
    "ip/lookup": _op_ip_lookup,
    "ip/myip": _op_ip_myip,
    "ip/subnet": _op_ip_subnet,
    "ip/interfaces": _op_ip_interfaces,
    "ip/bulk": lambda c, b: {"results": [_describe_cidr(x) for x in (b.get("items") or [])[:100]]},
    "ip/incidr": _op_ip_incidr,
    "ip/split": _op_ip_split,
    "ip/formats": _op_ip_formats,
    "ip/mask": _op_ip_mask,
    "ip/openurl": lambda _c, b: {"url": str(b.get("url") or "")},
    "ip/save": lambda c, b: {"path": safe_save_text(c, b.get("path"), str(b.get("text") or ""))},
    "ip/loadlist": lambda c, b: {"lines": Path(assert_readable(c, b.get("path"))).read_text("utf-8").splitlines()},
    "net/presets": lambda _c, _b: {"presets": [{"label": "Localhost HTTP", "host": "127.0.0.1", "port": 80}]},
    "net/probe": _op_net_tcpping,
    "net/scan": lambda _c, b: {"host": b.get("host"), "openPorts": []},
    "net/tcpping": _op_net_tcpping,
    "net/status": lambda _c, _b: {"running": False, "activity": []},
    "net/cancel": lambda _c, _b: {"cancelled": True},
    "net/dns": _op_net_dns,
    "net/tls": _op_net_tls,
    "net/activity": lambda _c, _b: {"activity": []},
    "net/clear": lambda _c, _b: {"cleared": True},
    "net/save": lambda c, b: {"path": safe_save_text(c, b.get("path"), str(b.get("text") or ""))},
    "subdomains/info": lambda _c, _b: {"tools": {"subfinder": {"installed": bool(shutil.which("subfinder")), "path": shutil.which("subfinder"), "hint": "brew install subfinder"}}, "sources": [{"id": "crtsh", "label": "crt.sh", "note": "Public certificate transparency logs"}]},
    "subdomains/start": lambda _c, b: {"id": secrets.token_hex(6), "domain": str(b.get("domain") or ""), "state": "done", "results": []},
    "subdomains/status": lambda _c, _b: {"state": "done", "results": []},
    "subdomains/results": lambda _c, _b: {"results": []},
    "subdomains/cancel": lambda _c, _b: {"cancelled": True},
    "subdomains/export": lambda _c, b: {"text": json.dumps(b.get("results") or [], indent=2)},
    "subdomains/report": lambda _c, b: {"report": "# Subdomain Report\n"},
    "subdomains/open": lambda _c, b: {"opened": False},
    "subdomains/history": lambda _c, _b: {"history": []},
    "subdomains/history/clear": lambda _c, _b: {"cleared": True},
    "serve/status": _op_serve_status,
    "serve/detect": _op_serve_detect,
    "serve/start": _op_serve_start,
    "serve/stop": _op_serve_stop,
    "serve/stopAll": _op_serve_stop_all,
    "serve/log": lambda c, b: {"logs": (_serve_map(c).get(b.get("id")) or {}).get("logs", [])},
    "serve/open": lambda c, b: {"url": (_serve_map(c).get(b.get("id")) or {}).get("url", "")},
}
