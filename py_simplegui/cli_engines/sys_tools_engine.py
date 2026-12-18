"""Pure-Python backends for `doggo`, `gdu`, `ipinfo`, `procs`, `sd`, `subfinder`, `tokei`, `watchexec`."""

from __future__ import annotations

import ipaddress
import json
import os
import re
import shlex
import socket
import subprocess
import time
from pathlib import Path
from typing import Any

from ..filemanager.fm_core import atomic_write_bytes

# ---------------------------------------------------------------------------
# 1. Tokei (Code Statistics)
# ---------------------------------------------------------------------------

_EXT_LANG = {
    ".py": "Python",
    ".pyw": "Python",
    ".ts": "TypeScript",
    ".tsx": "TSX",
    ".js": "JavaScript",
    ".jsx": "JSX",
    ".mjs": "JavaScript",
    ".cjs": "JavaScript",
    ".rs": "Rust",
    ".go": "Go",
    ".v": "V",
    ".c": "C",
    ".h": "C Header",
    ".cpp": "C++",
    ".hpp": "C++ Header",
    ".java": "Java",
    ".kt": "Kotlin",
    ".swift": "Swift",
    ".rb": "Ruby",
    ".php": "PHP",
    ".sh": "Shell",
    ".zsh": "Zsh",
    ".bash": "Bash",
    ".ps1": "PowerShell",
    ".html": "HTML",
    ".htm": "HTML",
    ".css": "CSS",
    ".scss": "SCSS",
    ".json": "JSON",
    ".toml": "TOML",
    ".yaml": "YAML",
    ".yml": "YAML",
    ".md": "Markdown",
    ".sql": "SQL",
    ".xml": "XML",
}

_COMMENT_PREFIX = {
    "Python": "#",
    "Shell": "#",
    "Zsh": "#",
    "Bash": "#",
    "Ruby": "#",
    "TOML": "#",
    "YAML": "#",
    "SQL": "--",
}


def run_tokei(paths: list[str], *, output_json: bool = False) -> tuple[str, dict[str, Any]]:
    stats: dict[str, dict[str, int]] = {}
    targets = paths or ["."]
    skip_dirs = {".git", "node_modules", "__pycache__", ".pytest_cache", ".venv"}

    def _scan_file(fp: Path) -> None:
        lang = _EXT_LANG.get(fp.suffix.lower())
        if not lang:
            return
        try:
            lines = fp.read_text(encoding="utf-8", errors="ignore").splitlines()
        except OSError:
            return
        comment_pfx = _COMMENT_PREFIX.get(lang, "//")
        blanks = 0
        comments = 0
        code = 0
        for line in lines:
            s = line.strip()
            if not s:
                blanks += 1
            elif s.startswith(comment_pfx):
                comments += 1
            else:
                code += 1
        bucket = stats.setdefault(lang, {"files": 0, "lines": 0, "code": 0, "comments": 0, "blanks": 0})
        bucket["files"] += 1
        bucket["lines"] += len(lines)
        bucket["code"] += code
        bucket["comments"] += comments
        bucket["blanks"] += blanks

    for raw in targets:
        p = Path(raw).expanduser().resolve()
        if p.is_file():
            _scan_file(p)
        elif p.is_dir():
            for root, dirs, files in os.walk(p):
                dirs[:] = [d for d in dirs if d not in skip_dirs]
                for fn in files:
                    _scan_file(Path(root) / fn)

    if output_json:
        return json.dumps(stats, indent=2), stats

    hdr = f"{'Language':<18} {'Files':>6} {'Lines':>8} {'Code':>8} {'Comments':>8} {'Blanks':>8}"
    sep = "=" * len(hdr)
    rows = [sep, hdr, sep]
    totals = {"files": 0, "lines": 0, "code": 0, "comments": 0, "blanks": 0}
    for lang, d in sorted(stats.items(), key=lambda kv: -kv[1]["code"]):
        rows.append(f"{lang:<18} {d['files']:>6} {d['lines']:>8} {d['code']:>8} {d['comments']:>8} {d['blanks']:>8}")
        for k in totals:
            totals[k] += d[k]
    rows.append(sep)
    rows.append(
        f"{'Total':<18} {totals['files']:>6} {totals['lines']:>8} {totals['code']:>8} {totals['comments']:>8} {totals['blanks']:>8}"
    )
    rows.append(sep)
    return "\n".join(rows), stats


# ---------------------------------------------------------------------------
# 2. SD (Find & Replace / Count)
# ---------------------------------------------------------------------------


def run_sd(
    pattern: str,
    replacement: str,
    files: list[str],
    *,
    count_only: bool = False,
    fixed_strings: bool = False,
    preview: bool = False,
) -> tuple[str, int]:
    try:
        rx = re.compile(re.escape(pattern) if fixed_strings else pattern)
    except re.error as exc:
        raise ValueError(f"Invalid regular expression: {exc}") from exc
    total = 0
    lines: list[str] = []
    for f in files:
        p = Path(f)
        if not p.is_file() or p.is_symlink():
            continue
        text = p.read_text(encoding="utf-8", errors="replace")
        matches = len(rx.findall(text))
        total += matches
        if count_only:
            lines.append(f"{f}: {matches} match(es)")
        elif preview:
            new_text = rx.sub(replacement, text)
            lines.append(f"--- {f} ({matches} match(es)) ---")
            if new_text != text:
                lines.append(new_text[:500])
        else:
            new_text = rx.sub(replacement, text)
            if new_text != text:
                atomic_write_bytes(str(p), new_text.encode("utf-8"), mode=0o644)
            lines.append(f"{f}: replaced {matches} match(es)")
    if count_only and not lines:
        lines.append("0 match(es)")
    return "\n".join(lines), total


# ---------------------------------------------------------------------------
# 3. GDU (Disk Usage Analyzer)
# ---------------------------------------------------------------------------


def _human_size(n: int) -> str:
    val = float(n)
    for unit in ("B", "KiB", "MiB", "GiB", "TiB"):
        if abs(val) < 1024.0 or unit == "TiB":
            return f"{int(val)} {unit}" if unit == "B" else f"{val:.1f} {unit}"
        val /= 1024.0
    return f"{n} B"


def run_gdu(target: str = ".", *, summarize: bool = False, non_interactive: bool = True) -> str:
    root = Path(target).expanduser().resolve()
    if not root.exists():
        return f"Path not found: {target}"
    if root.is_file():
        sz = root.stat().st_size
        return f"{_human_size(sz):>10}  {root.name}"

    entries: list[tuple[int, str]] = []
    total = 0
    for item in root.iterdir():
        if item.is_symlink():
            sz = 0
        elif item.is_file():
            try:
                sz = item.stat().st_size
            except OSError:
                sz = 0
        else:
            sz = 0
            for r, _, fns in os.walk(item):
                for fn in fns:
                    try:
                        sz += os.lstat(os.path.join(r, fn)).st_size
                    except OSError:
                        pass
        total += sz
        entries.append((sz, item.name + ("/" if item.is_dir() else "")))

    if summarize:
        return f"{_human_size(total):>10}  {root.name}"

    entries.sort(key=lambda x: -x[0])
    out = [f"Disk Usage: {root} (Total: {_human_size(total)})"]
    for sz, name in entries[:50]:
        out.append(f"  {_human_size(sz):>10}  {name}")
    return "\n".join(out)


# ---------------------------------------------------------------------------
# 4. Doggo (DNS Query)
# ---------------------------------------------------------------------------


def run_doggo(domain: str, qtype: str = "A", *, short: bool = False) -> str:
    qt = (qtype or "A").upper()
    ips: list[str] = []
    try:
        family = socket.AF_INET6 if qt == "AAAA" else (socket.AF_INET if qt == "A" else socket.AF_UNSPEC)
        infos = socket.getaddrinfo(domain, None, family)
        seen: set[str] = set()
        for info in infos:
            addr = str(info[4][0])
            if addr not in seen:
                seen.add(addr)
                ips.append(addr)
    except socket.gaierror as exc:
        if short:
            return ""
        return f"DNS lookup failed for {domain} ({qt}): {exc}"

    if short:
        return "\n".join(ips)
    lines = [f"{'NAME':<24} {'TYPE':<6} {'ADDRESS'}"]
    for ip in ips:
        lines.append(f"{domain:<24} {qt:<6} {ip}")
    return "\n".join(lines)


# ---------------------------------------------------------------------------
# 5. IpInfo (CIDR / IP Inspector)
# ---------------------------------------------------------------------------


def run_ipinfo(target: str) -> str:
    s = (target or "").strip()
    if "/" in s:
        net = ipaddress.ip_network(s, strict=False)
        lines = [
            f"CIDR          : {net.with_prefixlen}",
            f"Network       : {net.network_address}",
            f"Netmask       : {net.netmask}",
            f"Broadcast     : {net.broadcast_address}",
            f"Prefix Length : /{net.prefixlen}",
            f"Total Hosts   : {net.num_addresses}",
            f"IP Version    : IPv{net.version}",
            f"Private       : {net.is_private}",
        ]
        return "\n".join(lines)
    ip = ipaddress.ip_address(s)
    return "\n".join(
        [
            f"Address       : {ip}",
            f"IP Version    : IPv{ip.version}",
            f"Private       : {ip.is_private}",
            f"Loopback      : {ip.is_loopback}",
            f"Multicast     : {ip.is_multicast}",
        ]
    )


# ---------------------------------------------------------------------------
# 6. Procs (Process Lister)
# ---------------------------------------------------------------------------


def run_procs(limit: int = 20, search: str = "") -> str:
    if os.name == "nt":
        proc = subprocess.run(["tasklist"], capture_output=True, text=True, timeout=5)
        lines = proc.stdout.splitlines()
        return "\n".join(lines[: limit + 3])
    proc = subprocess.run(["ps", "-axo", "pid,ppid,%cpu,%mem,comm"], capture_output=True, text=True, timeout=5)
    lines = proc.stdout.splitlines()
    if not lines:
        return "PID   PPID  %CPU  %MEM  COMMAND"
    hdr = lines[0]
    body = lines[1:]
    if search:
        q = search.lower()
        body = [l for l in body if q in l.lower()]
    return "\n".join([hdr, *body[:limit]])


# ---------------------------------------------------------------------------
# 7. Subfinder (Subdomain Discovery)
# ---------------------------------------------------------------------------

_COMMON_SUBS = ("www", "api", "mail", "dev", "staging", "cdn", "app", "admin", "docs", "status", "git", "auth")


def run_subfinder(domain: str, *, silent: bool = False) -> str:
    found: list[str] = []
    for sub in _COMMON_SUBS:
        fqdn = f"{sub}.{domain}"
        try:
            socket.gethostbyname(fqdn)
            found.append(fqdn)
        except OSError:
            continue
    if silent:
        return "\n".join(found)
    if not found:
        return f"No common subdomains resolved for {domain}."
    return "\n".join(found)


# ---------------------------------------------------------------------------
# 8. Watchexec (Command Watcher)
# ---------------------------------------------------------------------------


def run_watchexec(command: str, watch_paths: list[str], *, once: bool = False, poll_sec: float = 0.5) -> int:
    def _exec_cmd() -> int:
        argv = shlex.split(command)
        if not argv:
            return 1
        res = subprocess.run(argv, timeout=300)
        return res.returncode

    def _snapshot() -> dict[str, float]:
        snap: dict[str, float] = {}
        for wp in watch_paths or ["."]:
            p = Path(wp)
            if p.is_file():
                try:
                    snap[str(p)] = p.stat().st_mtime
                except OSError:
                    pass
            elif p.is_dir():
                for r, dirs, files in os.walk(p):
                    dirs[:] = [d for d in dirs if d not in (".git", "__pycache__", "node_modules")]
                    for fn in files:
                        fp = os.path.join(r, fn)
                        try:
                            snap[fp] = os.stat(fp).st_mtime
                        except OSError:
                            pass
        return snap

    code = _exec_cmd()
    if once:
        return code
    prev = _snapshot()
    try:
        while True:
            time.sleep(poll_sec)
            curr = _snapshot()
            if curr != prev:
                prev = curr
                _exec_cmd()
    except KeyboardInterrupt:
        return 0
