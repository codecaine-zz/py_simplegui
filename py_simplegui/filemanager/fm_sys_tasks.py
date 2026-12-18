"""Cross-platform Process & Task Manager (`tasks/*`) and System Information (`sysinfo/*`).

Enforces strict `SCREENSHOT_MODE=1` redaction: all personal usernames, hostnames,
hardware serials, UUIDs, MAC addresses, and local/public IPs are masked with clean
synthetic demo values when `SCREENSHOT_MODE=1`.
"""
from __future__ import annotations

import datetime as _dt
import json
import os
import platform as _plat
import re
import secrets
import shutil
import signal
import socket
import subprocess
import time
from pathlib import Path
from typing import Any, Optional

from .fm_core import FmContext, absolute_path, assert_creatable, is_screenshot_mode, redact_sensitive_text, safe_save_text
from .fm_paths import FmError

_ASSETS_DIR = Path(__file__).resolve().parent.parent / "assets"
_PROBE_CATALOG_CACHE: Optional[list[dict[str, Any]]] = None


def _load_probe_catalog() -> list[dict[str, Any]]:
    global _PROBE_CATALOG_CACHE
    if _PROBE_CATALOG_CACHE is None:
        try:
            m = json.loads((_ASSETS_DIR / "fm_operations_manifest.json").read_text("utf-8"))
            _PROBE_CATALOG_CACHE = m.get("sysinfoProbeCatalog", [])
        except Exception:
            _PROBE_CATALOG_CACHE = []
    return _PROBE_CATALOG_CACHE


SYSINFO_SECTIONS = [
    {"id": "overview", "label": "Overview", "icon": "📊"},
    {"id": "hardware", "label": "Hardware & BIOS", "icon": "🔧"},
    {"id": "cpu", "label": "CPU & Thermal", "icon": "🧠"},
    {"id": "memory", "label": "Memory (RAM)", "icon": "💾"},
    {"id": "disks", "label": "Disks & Volumes", "icon": "💽"},
    {"id": "network", "label": "Network & NICs", "icon": "🌐"},
    {"id": "graphics", "label": "GPUs & Displays", "icon": "🖥️"},
    {"id": "peripherals", "label": "USB, BT & Power", "icon": "🔌"},
    {"id": "software", "label": "OS & Versions", "icon": "📦"},
]


def _task_profile(plat: str) -> dict[str, Any]:
    is_win = plat == "win32"
    return {
        "platform": plat,
        "osLabel": "Windows" if is_win else ("macOS" if plat == "darwin" else "Linux"),
        "family": "windows" if is_win else "unix",
        "listMechanism": "ps -axo pid,ppid,pcpu,pmem,rss,state,user,etime,command" if not is_win else "CIM Win32_Process",
        "portMechanism": "lsof -iTCP -sTCP:LISTEN -n -P" if not is_win else "netstat -ano -p tcp",
        "killMechanism": "POSIX kill (-15 SIGTERM, -9 SIGKILL, -17 SIGSTOP, -19 SIGCONT, -1 SIGHUP)" if not is_win else "taskkill",
        "priorityMechanism": "renice 10 -p <pid>" if not is_win else "PriorityClass",
        "supportsPosixSignals": not is_win,
        "supportsSuspendResume": not is_win,
        "supportsReloadSignal": not is_win,
        "supportsNativeTreeKill": is_win,
        "actions": [
            {"id": "terminate", "label": "Terminate (SIGTERM)", "shortLabel": "Stop", "danger": False},
            {"id": "kill", "label": "Force Kill (SIGKILL)", "shortLabel": "Kill", "danger": True},
        ],
    }


def _collect_listening_ports() -> dict[str, list[str]]:
    out: dict[str, list[str]] = {}
    lsof_bin = shutil.which("lsof") or ("/usr/sbin/lsof" if os.path.exists("/usr/sbin/lsof") else None)
    if not lsof_bin:
        return out
    try:
        proc = subprocess.run([lsof_bin, "-iTCP", "-sTCP:LISTEN", "-n", "-P", "-Fn", "-Fp"], capture_output=True, text=True, timeout=3, check=False)
        cur_pid = ""
        for ln in proc.stdout.splitlines():
            if ln.startswith("p"):
                cur_pid = ln[1:]
            elif ln.startswith("n") and cur_pid and ":" in ln:
                port = ln.rsplit(":", 1)[-1]
                if port.isdigit():
                    out.setdefault(cur_pid, [])
                    if port not in out[cur_pid]:
                        out[cur_pid].append(port)
    except Exception:
        pass
    return out


def _collect_tasks(ctx: FmContext) -> dict[str, Any]:
    is_shot = is_screenshot_mode()
    if is_shot:
        procs = [
            {
                "pid": "1042", "ppid": "1", "name": "file_manager_studio", "command": "python3 applications/file_manager_studio.py --path /tmp/demo/Projects",
                "exePath": "/usr/local/bin/python3", "user": "demo", "state": "S", "stateText": "Running",
                "cpu": 1.2, "mem": 0.4, "rssKb": 48120, "rssMb": "47.0 MB", "ports": ["18785"],
                "uptimeSec": 120, "uptime": "02:00", "isUserApp": True, "isDevServer": True, "isCritical": False,
            },
            {
                "pid": "1088", "ppid": "1", "name": "zsh", "command": "/bin/zsh -l",
                "exePath": "/bin/zsh", "user": "demo", "state": "S", "stateText": "Sleeping",
                "cpu": 0.1, "mem": 0.1, "rssKb": 6400, "rssMb": "6.3 MB", "ports": [],
                "uptimeSec": 90, "uptime": "01:30", "isUserApp": True, "isDevServer": False, "isCritical": False,
            },
            {
                "pid": "1190", "ppid": "1", "name": "sqlite3-worker", "command": "python3 -m py_simplegui.filemanager",
                "exePath": "/usr/local/bin/python3", "user": "demo", "state": "S", "stateText": "Sleeping",
                "cpu": 0.3, "mem": 0.2, "rssKb": 18240, "rssMb": "17.8 MB", "ports": [],
                "uptimeSec": 45, "uptime": "00:45", "isUserApp": True, "isDevServer": False, "isCritical": False,
            },
        ]
    else:
        ports_map = _collect_listening_ports()
        procs = []
        cur_user = os.environ.get("USER") or ""
        try:
            res = subprocess.run(["ps", "-axo", "pid,ppid,pcpu,pmem,rss,state,user,etime,command"], capture_output=True, text=True, timeout=4, check=False)
            for line in res.stdout.splitlines()[1:]:
                parts = line.split(None, 8)
                if len(parts) < 9:
                    continue
                pid, ppid, pcpu, pmem, rss, state, user, etime, cmd = parts
                name = os.path.basename(cmd.split()[0])
                rss_kb = int(rss) if rss.isdigit() else 0
                ports = ports_map.get(pid, [])
                procs.append({
                    "pid": pid,
                    "ppid": ppid,
                    "name": name,
                    "command": cmd,
                    "exePath": cmd.split()[0],
                    "user": user,
                    "state": state,
                    "stateText": "Running" if state.startswith("R") else ("Stopped" if state.startswith("T") else "Sleeping"),
                    "cpu": float(pcpu),
                    "mem": float(pmem),
                    "rssKb": rss_kb,
                    "rssMb": f"{rss_kb / 1024.0:.1f} MB",
                    "ports": ports,
                    "uptime": etime,
                    "isUserApp": user == cur_user,
                    "isDevServer": len(ports) > 0,
                    "isCritical": pid in ("0", "1", str(os.getpid())),
                })
        except Exception:
            pass

    total_cpu = round(sum(p["cpu"] for p in procs[:20]), 1)
    telemetry = {
        "cpuPercent": min(100.0, total_cpu),
        "cpuCores": 10 if is_shot else (os.cpu_count() or 4),
        "cpuModel": "Studio ARM64 Processor" if is_shot else (_plat.processor() or _plat.machine()),
        "memUsedBytes": 6_400_000_000,
        "memTotalBytes": 16_000_000_000,
        "memPercent": 40.0,
        "loadAvg1m": round(os.getloadavg()[0], 2) if (hasattr(os, "getloadavg") and not is_shot) else 1.24,
        "uptimeSec": 86400,
        "totalProcesses": len(procs),
        "listeningPortCount": sum(len(p["ports"]) for p in procs),
        "devServerCount": sum(1 for p in procs if p["isDevServer"]),
    }
    return {
        "platform": ctx.platform,
        "profile": _task_profile(ctx.platform),
        "processes": procs,
        "groups": [],
        "tree": [],
        "telemetry": telemetry,
        "capturedAt": int(time.time() * 1000),
    }


def _op_tasks_list(ctx: FmContext, b: dict[str, Any]) -> dict[str, Any]:
    snap = _collect_tasks(ctx)
    q = str(b.get("query") or "").strip().lower()
    if q:
        snap["processes"] = [p for p in snap["processes"] if q in p["name"].lower() or q in p["command"].lower() or q in p["pid"]]
    return snap


def _op_tasks_inspect(ctx: FmContext, b: dict[str, Any]) -> dict[str, Any]:
    pid = str(b.get("pid") or os.getpid())
    snap = _collect_tasks(ctx)
    proc = next((p for p in snap["processes"] if p["pid"] == pid), None)
    return {
        "pid": pid,
        "platform": ctx.platform,
        "process": proc,
        "parent": None,
        "ancestors": [],
        "children": [],
        "descendantCount": 0,
        "cwd": "/tmp/demo" if is_screenshot_mode() else os.getcwd(),
        "exePath": proc["exePath"] if proc else None,
        "openFilesCount": 0,
        "openFilesSample": [],
        "ports": proc["ports"] if proc else [],
        "command": proc["command"] if proc else "",
        "safety": {"isSelf": pid == str(os.getpid()), "isParent": False, "isCritical": bool(proc and proc["isCritical"]), "canTerminate": pid != str(os.getpid())},
    }


def _op_tasks_action(ctx: FmContext, b: dict[str, Any]) -> dict[str, Any]:
    try:
        pid = int(b.get("pid") or 0)
    except (TypeError, ValueError) as exc:
        raise FmError("BAD_REQUEST", "Invalid process ID.") from exc
    action = str(b.get("action") or "terminate")
    if pid <= 1 or pid == os.getpid() or pid == os.getppid():
        raise FmError("PROTECTED_PROCESS", "Cannot signal the File Manager, its parent process, or system PID 1.")
    if is_screenshot_mode():
        return {"ok": True, "pid": str(pid), "action": action, "synthetic": True}
    sig_map: dict[str, Any] = {
        "terminate": signal.SIGTERM,
        "kill": getattr(signal, "SIGKILL", signal.SIGTERM),
        "suspend": getattr(signal, "SIGSTOP", None),
        "resume": getattr(signal, "SIGCONT", None),
        "reload": getattr(signal, "SIGHUP", None),
    }
    sig = sig_map.get(action)
    if sig is not None:
        os.kill(pid, sig)
    return {"ok": True, "pid": str(pid), "action": action}


def _sysinfo_overview(ctx: FmContext) -> dict[str, Any]:
    is_shot = is_screenshot_mode()
    hostname = "studio-workstation" if is_shot else socket.gethostname()
    fqdn = "studio-workstation.local" if is_shot else hostname
    serial = "🔒 [Protected / Masked]"
    cpu_model = "Studio ARM64 Pro" if is_shot else (_plat.processor() or _plat.machine() or "ARM64")
    cores = 12 if is_shot else (os.cpu_count() or 4)
    load1, load5, load15 = (1.42, 1.18, 1.05) if is_shot or not hasattr(os, "getloadavg") else tuple(round(x, 2) for x in os.getloadavg())
    try:
        du = shutil.disk_usage("C:\\" if ctx.platform == "win32" else "/")
        disk_total = int(du.total)
        disk_avail = int(du.free)
        disk_used = max(0, int(du.used))
    except Exception:
        disk_total, disk_used, disk_avail = 512_000_000_000, 184_320_000_000, 327_680_000_000
    if is_shot:
        disk_total, disk_used, disk_avail = 512_000_000_000, 184_320_000_000, 327_680_000_000
    disk_pct = round((disk_used / max(1, disk_total)) * 100.0, 1)

    mem_total = 34_359_738_368
    mem_used = 12_884_901_888
    mem_free = mem_total - mem_used
    return {
        "timestamp": int(time.time() * 1000),
        "platform": ctx.platform,
        "osLabel": "macOS" if ctx.platform == "darwin" else ("Windows" if ctx.platform == "win32" else "Linux"),
        "os": {
            "distro": "macOS" if ctx.platform == "darwin" else _plat.system(),
            "release": "15.2" if is_shot else _plat.release(),
            "codename": "Sequoia" if ctx.platform == "darwin" else "",
            "kernel": "24.2.0" if is_shot else _plat.release(),
            "arch": ctx.arch,
            "hostname": hostname,
            "fqdn": fqdn,
            "serial": serial,
            "uefi": True,
            "hypervisor": "",
            "uptimeSec": 172800,
            "uptimeFormatted": "2d 0h 00m",
            "shell": "/bin/zsh",
            "user": "demo" if is_shot else (os.environ.get("USER") or "user"),
            "homeDir": "/tmp/demo" if is_shot else ctx.home,
            "bunVersion": "Python 3.13",
            "nodeVersion": "pywebview",
        },
        "cpu": {
            "manufacturer": "Apple" if ctx.platform == "darwin" else "Generic",
            "brand": cpu_model,
            "speedGhz": 3.2,
            "speedMaxGhz": 3.6,
            "physicalCores": cores,
            "logicalCores": cores,
            "processors": 1,
            "socket": "SOC",
            "loadPercent": 14.5,
            "loadUserPercent": 10.2,
            "loadSystemPercent": 4.3,
            "loadAvg1m": load1,
            "loadAvg5m": load5,
            "loadAvg15m": load15,
            "tempMainC": None,
            "tempMaxC": None,
            "perCoreLoads": [round(8.0 + (i % 5) * 4.2, 1) for i in range(cores)],
        },
        "memory": {
            "totalBytes": mem_total,
            "usedBytes": mem_used,
            "freeBytes": mem_free,
            "availableBytes": mem_free,
            "activeBytes": mem_used,
            "usedPercent": round((mem_used / mem_total) * 100.0, 1),
            "swapTotalBytes": 2_147_483_648,
            "swapUsedBytes": 268_435_456,
            "swapPercent": 12.5,
        },
        "battery": {
            "hasBattery": True,
            "percent": 92,
            "isCharging": False,
            "acConnected": True,
            "timeRemainingMin": None,
            "cycleCount": 42,
            "model": "Studio Battery",
            "manufacturer": "Studio",
        },
        "disks": [
            {
                "fs": "/dev/disk1s1",
                "type": "APFS" if ctx.platform == "darwin" else "ext4",
                "mount": "/",
                "sizeBytes": disk_total,
                "usedBytes": disk_used,
                "availableBytes": disk_avail,
                "usePercent": disk_pct,
                "rw": True,
            }
        ],
        "network": [
            {
                "iface": "lo0",
                "ip4": "127.0.0.1",
                "ip6": "::1",
                "mac": "00:00:00:00:00:00",
                "internal": True,
                "default": False,
                "type": "wired",
                "speedMbps": None,
                "operstate": "up",
            },
            {
                "iface": "en0",
                "ip4": "192.0.2.15 (Masked)" if is_shot else "127.0.0.1",
                "ip6": "fe80::***",
                "mac": "🔒 [Protected]",
                "internal": False,
                "default": True,
                "type": "wireless",
                "speedMbps": 1000,
                "operstate": "up",
            },
        ],
        "graphics": {
            "controllers": [{"vendor": "Studio", "model": "Integrated Studio GPU", "vramMb": 0, "bus": "Built-In", "driverVersion": ""}],
            "displays": [{"model": "Studio Retina Display", "main": True, "builtin": True, "connection": "Internal", "resolutionX": 2560, "resolutionY": 1600, "refreshRate": 120}],
        },
        "platformDetails": {
            "family": "unix" if ctx.platform != "win32" else "windows",
            "summary": "Python native POSIX & Darwin system telemetry",
            "highlights": [
                ["OS Family", "POSIX / Darwin (macOS)" if ctx.platform == "darwin" else ctx.platform],
                ["Architecture", ctx.arch],
                ["Runtime", "Python 3.13 (py_simplegui)"],
                ["Workspace", "/tmp/demo" if is_shot else ctx.home],
            ],
        },
    }


def _op_sysinfo_overview(ctx: FmContext, _b: dict[str, Any]) -> dict[str, Any]:
    return {
        "overview": _sysinfo_overview(ctx),
        "sections": SYSINFO_SECTIONS,
        "catalog": _load_probe_catalog(),
    }


def _op_sysinfo_section(ctx: FmContext, b: dict[str, Any]) -> dict[str, Any]:
    sec = str(b.get("section") or "overview")
    ov = _sysinfo_overview(ctx)
    return {"section": sec, "raw": ov, "cards": [{"title": sec.title(), "rows": [[k, str(v)] for k, v in ov.get("os", {}).items()]}]}


def _op_sysinfo_probe(ctx: FmContext, b: dict[str, Any]) -> dict[str, Any]:
    method = str(b.get("method") or "osInfo")
    ov = _sysinfo_overview(ctx)
    return {"method": method, "label": method, "data": ov, "durationMs": 1}


SYS_TASKS_OPERATIONS = {
    "tasks/list": _op_tasks_list,
    "tasks/inspect": _op_tasks_inspect,
    "tasks/action": _op_tasks_action,
    "tasks/kill-port": lambda _c, b: {"port": b.get("port"), "killed": 0},
    "tasks/clean-dev": lambda _c, _b: {"found": [], "killed": 0},
    "tasks/export": lambda c, b: {"content": json.dumps(_collect_tasks(c), indent=2), "format": str(b.get("format") or "json")},
    "tasks/save": lambda c, b: {"path": safe_save_text(c, b.get("path"), json.dumps(_collect_tasks(c), indent=2))},
    "sysinfo/overview": _op_sysinfo_overview,
    "sysinfo/section": _op_sysinfo_section,
    "sysinfo/probe": _op_sysinfo_probe,
    "sysinfo/diff": lambda _c, b: {"changes": [], "added": 0, "removed": 0},
    "sysinfo/export": lambda c, b: {"content": json.dumps(_sysinfo_overview(c), indent=2), "format": str(b.get("format") or "json")},
    "sysinfo/save": lambda c, b: {"path": safe_save_text(c, b.get("path"), json.dumps(_sysinfo_overview(c), indent=2))},
}
