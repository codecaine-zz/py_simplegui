"""Pure-Python system information registry (`system_cli`)."""

from __future__ import annotations

import os
import platform
import socket
import sys as _py_sys
from typing import Any, Callable

from ..simplecli.sys_utils import Sys

SI_CATEGORIES = (
    "Hardware & Baseboard",
    "OS & Software Environment",
    "CPU, Load & Thermals",
    "Memory & Power / Battery",
    "Disks & Filesystems",
    "Network, Sockets & Wi-Fi",
)


def _si_os_info() -> dict[str, Any]:
    return {
        "platform": Sys.osPlatform(),
        "distro": platform.system(),
        "release": Sys.osRelease(),
        "arch": Sys.osArch(),
        "hostname": Sys.osHostname(),
        "uptimeSeconds": round(Sys.osUptime(), 1),
    }


def _si_cpu() -> dict[str, Any]:
    return {
        "model": Sys.cpuModel(),
        "cores": Sys.cpuCount(),
        "loadAvg": Sys.cpuLoad(),
    }


def _si_mem() -> dict[str, Any]:
    return dict(Sys.memoryInfo())


def _si_fs() -> dict[str, Any]:
    return dict(Sys.diskStats("/"))


def _si_battery() -> dict[str, Any]:
    return {"percent": Sys.batteryPercent()}


def _si_network() -> dict[str, Any]:
    return {
        "localIp": Sys.localIp(),
        "macAddress": Sys.macAddress(),
        "wifiSsid": Sys.wifiSsid(),
        "interfaces": Sys.networkInterfaces(),
    }


def _si_versions() -> dict[str, Any]:
    return {
        "python": _py_sys.version.split()[0],
        "implementation": platform.python_implementation(),
        "machine": platform.machine(),
        "pid": os.getpid(),
    }


SI_METHODS: dict[str, dict[str, Any]] = {
    "osInfo": {
        "name": "osInfo",
        "category": "OS & Software Environment",
        "description": "Operating system platform, release, arch, and hostname",
        "execute": _si_os_info,
    },
    "versions": {
        "name": "versions",
        "category": "OS & Software Environment",
        "description": "Python runtime and platform versions",
        "execute": _si_versions,
    },
    "cpu": {
        "name": "cpu",
        "category": "CPU, Load & Thermals",
        "description": "CPU model, logical cores, and load averages",
        "execute": _si_cpu,
    },
    "mem": {
        "name": "mem",
        "category": "Memory & Power / Battery",
        "description": "Detailed memory breakdown (total, used, free, active, wired)",
        "execute": _si_mem,
    },
    "battery": {
        "name": "battery",
        "category": "Memory & Power / Battery",
        "description": "Battery charge percentage",
        "execute": _si_battery,
    },
    "fsSize": {
        "name": "fsSize",
        "category": "Disks & Filesystems",
        "description": "Root filesystem capacity and usage",
        "execute": _si_fs,
    },
    "networkInterfaces": {
        "name": "networkInterfaces",
        "category": "Network, Sockets & Wi-Fi",
        "description": "Network interfaces, local IP, MAC, and Wi-Fi SSID",
        "execute": _si_network,
    },
    "system": {
        "name": "system",
        "category": "Hardware & Baseboard",
        "description": "Host system summary",
        "execute": lambda: {"hostname": socket.gethostname(), "arch": Sys.osArch(), "cores": Sys.cpuCount()},
    },
}


def execute_si_method(method_name: str) -> Any:
    meta = SI_METHODS.get(method_name)
    if meta is None:
        raise KeyError(f"Unknown SI method: {method_name}")
    fn: Callable[[], Any] = meta["execute"]
    return fn()
