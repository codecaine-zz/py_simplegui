"""Pure-Python cross-platform system telemetry, filesystem, and process utilities."""

from __future__ import annotations

import concurrent.futures
import os
import platform
import re
import shutil
import socket
import subprocess
import time
from pathlib import Path
from typing import Any


class _AttrDict(dict):
    """Dictionary whose keys are also accessible as attributes."""

    def __getattr__(self, key: str) -> Any:
        try:
            return self[key]
        except KeyError as exc:
            raise AttributeError(key) from exc

    def __setattr__(self, key: str, value: Any) -> None:
        self[key] = value


_BOOT_MONOTONIC_FALLBACK = time.time()


class Sys:
    """Cross-platform OS, hardware, network, and process helper class."""

    _mem_cache: tuple[float, _AttrDict] | None = None

    @staticmethod
    def exec(command: str, cwd: str | None = None, timeout: float | None = 30.0) -> tuple[str, int]:
        try:
            res = subprocess.run(
                command,
                shell=True,
                cwd=cwd or os.getcwd(),
                capture_output=True,
                text=True,
                timeout=timeout,
            )
            out = (res.stdout or "").strip() or (res.stderr or "").strip()
            return out, int(res.returncode)
        except subprocess.TimeoutExpired:
            return f"Command timed out after {timeout}s", 124
        except Exception as exc:
            return str(exc), 1

    @staticmethod
    def execOr(command: str, fallback: str = "", cwd: str | None = None) -> str:
        out, code = Sys.exec(command, cwd=cwd)
        return out if code == 0 and out else fallback

    exec_or = execOr

    @staticmethod
    def which(binary: str) -> str | None:
        return shutil.which(binary)

    @staticmethod
    def expandTilde(file_path: str) -> str:
        return str(Path(os.path.expanduser(file_path)).resolve())

    expand_tilde = expandTilde

    @staticmethod
    def osPlatform() -> str:
        sys_name = platform.system().lower()
        if sys_name == "windows":
            return "win32"
        return sys_name

    os_platform = osPlatform

    @staticmethod
    def osArch() -> str:
        m = platform.machine().lower()
        if m in ("x86_64", "amd64"):
            return "x64"
        if m in ("aarch64", "arm64"):
            return "arm64"
        return m or "unknown"

    os_arch = osArch

    @staticmethod
    def osRelease() -> str:
        return platform.release()

    os_release = osRelease

    @staticmethod
    def osHostname() -> str:
        if os.environ.get("SCREENSHOT_MODE") == "1":
            return "studio-workstation"
        return socket.gethostname()

    os_hostname = osHostname

    @staticmethod
    def osHomedir() -> str:
        if os.environ.get("SCREENSHOT_MODE") == "1":
            return "/Users/developer"
        return str(Path.home())

    os_homedir = osHomedir

    @staticmethod
    def osUptime() -> float:
        p = Sys.osPlatform()
        if p == "linux":
            try:
                raw = Path("/proc/uptime").read_text(encoding="utf-8")
                return float(raw.split()[0])
            except Exception:
                pass
        elif p == "darwin":
            out = Sys.execOr("sysctl -n kern.boottime", "")
            m = re.search(r"sec\s*=\s*(\d+)", out)
            if m:
                return max(0.0, time.time() - float(m.group(1)))
        elif p == "win32":
            try:
                import ctypes

                return float(ctypes.windll.kernel32.GetTickCount64() / 1000.0)
            except Exception:
                pass
        return max(1.0, time.time() - _BOOT_MONOTONIC_FALLBACK)

    os_uptime = osUptime

    @staticmethod
    def cpuCount() -> int:
        return os.cpu_count() or 1

    cpu_count = cpuCount

    @staticmethod
    def cpuModel() -> str:
        p = Sys.osPlatform()
        if p == "darwin":
            brand = Sys.execOr("sysctl -n machdep.cpu.brand_string", "")
            if brand:
                return brand
        elif p == "linux":
            try:
                for line in Path("/proc/cpuinfo").read_text(encoding="utf-8").splitlines():
                    if line.lower().startswith("model name"):
                        return line.split(":", 1)[1].strip()
            except Exception:
                pass
        return platform.processor() or platform.machine() or "Unknown CPU"

    cpu_model = cpuModel

    @staticmethod
    def cpuLoad() -> tuple[float, float, float]:
        try:
            l1, l5, l15 = os.getloadavg()
            return (round(l1, 2), round(l5, 2), round(l15, 2))
        except (AttributeError, OSError):
            return (0.0, 0.0, 0.0)

    cpu_load = cpuLoad

    @staticmethod
    def memoryInfo(force_refresh: bool = False) -> _AttrDict:
        now = time.time()
        if not force_refresh and Sys._mem_cache and (now - Sys._mem_cache[0]) < 0.5:
            return Sys._mem_cache[1]

        p = Sys.osPlatform()
        total = 0
        used = 0
        free = 0
        raw_free = 0
        active = 0
        wired = 0
        compressed = 0
        cached = 0

        if p == "darwin":
            out_mem = Sys.execOr("sysctl -n hw.memsize", "")
            if out_mem.isdigit():
                total = int(out_mem)
            vm_out = Sys.execOr("vm_stat", "")
            if vm_out:
                ps_match = re.search(r"page size of\s+(\d+)\s+bytes", vm_out, re.I)
                page_size = int(ps_match.group(1)) if ps_match else (16384 if Sys.osArch() == "arm64" else 4096)
                pages: dict[str, int] = {}
                for line in vm_out.splitlines():
                    m = re.match(r'^"?([^":]+)"?:\s+(\d+)', line)
                    if m:
                        pages[m.group(1).strip().lower()] = int(m.group(2))
                free_p = pages.get("pages free", 0)
                active_p = pages.get("pages active", 0)
                inactive_p = pages.get("pages inactive", 0)
                spec_p = pages.get("pages speculative", 0)
                wired_p = pages.get("pages wired down", 0)
                purge_p = pages.get("pages purgeable", 0)
                anon_p = pages.get("anonymous pages", pages.get("pages anonymous", 0))
                file_p = pages.get("file-backed pages", 0)
                comp_p = pages.get("pages occupied by compressor", 0)
                app_p = max(0, (anon_p if anon_p > 0 else active_p) - purge_p)
                used_p = app_p + wired_p + comp_p
                raw_free = free_p * page_size
                active = app_p * page_size
                wired = wired_p * page_size
                compressed = comp_p * page_size
                cached = (file_p + purge_p if file_p > 0 else inactive_p + spec_p + purge_p) * page_size
                used = min(total, used_p * page_size) if total else used_p * page_size
                free = max(0, total - used) if total else raw_free
        elif p == "linux":
            try:
                kb: dict[str, int] = {}
                for line in Path("/proc/meminfo").read_text(encoding="utf-8").splitlines():
                    m = re.match(r"^([A-Za-z_()]+):\s+(\d+)", line)
                    if m:
                        kb[m.group(1)] = int(m.group(2))
                total = kb.get("MemTotal", 0) * 1024
                raw_free = kb.get("MemFree", 0) * 1024
                cached = (kb.get("Buffers", 0) + kb.get("Cached", 0) + kb.get("SReclaimable", 0)) * 1024
                avail = kb["MemAvailable"] * 1024 if "MemAvailable" in kb else min(total, raw_free + cached)
                used = max(0, total - avail)
                free = avail
                active = kb.get("Active", 0) * 1024 or used
                wired = kb.get("KernelStack", 0) * 1024
                compressed = kb.get("Zswap", 0) * 1024
            except Exception:
                pass

        if total == 0:
            try:
                pages = os.sysconf("SC_PHYS_PAGES")
                psize = os.sysconf("SC_PAGE_SIZE")
                total = int(pages) * int(psize)
                av_pages = os.sysconf("SC_AVPHYS_PAGES")
                free = int(av_pages) * int(psize)
                used = max(0, total - free)
                raw_free = free
                active = used
            except Exception:
                total = 8 * 1024**3
                used = 4 * 1024**3
                free = 4 * 1024**3
                raw_free = free
                active = used

        pct = round((used / total) * 100.0, 1) if total > 0 else 0.0
        res = _AttrDict(
            total=total,
            used=used,
            free=free,
            rawFree=raw_free,
            raw_free=raw_free,
            active=active,
            wired=wired,
            compressed=compressed,
            cached=cached,
            percent=pct,
        )
        Sys._mem_cache = (now, res)
        return res

    memory_info = memoryInfo

    @staticmethod
    def diskStats(target_path: str = "/") -> _AttrDict:
        try:
            usage = shutil.disk_usage(target_path)
            pct = round((usage.used / usage.total) * 100.0, 1) if usage.total > 0 else 0.0
            return _AttrDict(
                totalBytes=usage.total,
                total_bytes=usage.total,
                usedBytes=usage.used,
                used_bytes=usage.used,
                freeBytes=usage.free,
                free_bytes=usage.free,
                percent=pct,
            )
        except Exception:
            total = 100 * 1024**3
            used = 40 * 1024**3
            free = 60 * 1024**3
            return _AttrDict(
                totalBytes=total,
                total_bytes=total,
                usedBytes=used,
                used_bytes=used,
                freeBytes=free,
                free_bytes=free,
                percent=40.0,
            )

    disk_stats = diskStats

    @staticmethod
    def batteryPercent() -> int:
        p = Sys.osPlatform()
        if p == "darwin":
            out = Sys.execOr("pmset -g batt", "")
            m = re.search(r"(\d+)%", out)
            if m:
                return int(m.group(1))
        elif p == "linux":
            for bat in ("BAT0", "BAT1", "CMB0"):
                try:
                    val = Path(f"/sys/class/power_supply/{bat}/capacity").read_text(encoding="utf-8").strip()
                    return int(val)
                except Exception:
                    pass
        return 100

    battery_percent = batteryPercent

    @staticmethod
    def fileMetadata(file_path: str) -> _AttrDict | None:
        full = Sys.expandTilde(file_path)
        try:
            st = os.lstat(full)
            created_ms = round(getattr(st, "st_birthtime", st.st_ctime) * 1000)
            return _AttrDict(
                path=full,
                name=os.path.basename(full),
                sizeBytes=st.st_size,
                size_bytes=st.st_size,
                isDir=os.path.isdir(full),
                is_dir=os.path.isdir(full),
                isLink=os.path.islink(full),
                is_link=os.path.islink(full),
                isReadable=os.access(full, os.R_OK),
                is_readable=os.access(full, os.R_OK),
                isWritable=os.access(full, os.W_OK),
                is_writable=os.access(full, os.W_OK),
                createdTime=created_ms,
                created_time=created_ms,
                modifiedTime=round(st.st_mtime * 1000),
                modified_time=round(st.st_mtime * 1000),
            )
        except Exception:
            return None

    file_metadata = fileMetadata

    @staticmethod
    def findFiles(root_dir: str, pattern: str | re.Pattern[str] | None = None, *, max_results: int = 50_000) -> list[str]:
        root = Sys.expandTilde(root_dir)
        if not os.path.exists(root):
            return []
        try:
            rx = re.compile(pattern) if isinstance(pattern, str) else pattern
        except re.error as exc:
            raise ValueError(f"Invalid pattern regex: {exc}") from exc
        results: list[str] = []
        for dirpath, _, filenames in os.walk(root):
            for fn in filenames:
                full = os.path.join(dirpath, fn)
                if rx is None or rx.search(fn) or rx.search(full):
                    results.append(full)
                    if len(results) >= max_results:
                        return results
        return results

    find_files = findFiles

    @staticmethod
    def networkInterfaces() -> dict[str, list[str]]:
        if os.environ.get("SCREENSHOT_MODE") == "1":
            return {"lo0": ["127.0.0.1"], "en0": ["192.168.1.100"]}
        result: dict[str, list[str]] = {}
        p = Sys.osPlatform()
        if p in ("darwin", "linux"):
            out = Sys.execOr("ifconfig" if p == "darwin" else "ip -o addr show", "")
            if p == "darwin":
                cur = None
                for line in out.splitlines():
                    m_iface = re.match(r"^([A-Za-z0-9_.:-]+):\s+", line)
                    if m_iface:
                        cur = m_iface.group(1)
                        result.setdefault(cur, [])
                    elif cur:
                        m_ip = re.search(r"\binet6?\s+([0-9a-fA-F.:]+)", line)
                        if m_ip:
                            addr = m_ip.group(1).split("%")[0]
                            result[cur].append(addr)
            else:
                for line in out.splitlines():
                    m = re.match(r"^\d+:\s+([^\s:]+)\s+inet6?\s+([^\s/]+)", line)
                    if m:
                        result.setdefault(m.group(1), []).append(m.group(2))
        if not result:
            result["lo0"] = ["127.0.0.1"]
        return {k: v for k, v in result.items() if v}

    network_interfaces = networkInterfaces

    @staticmethod
    def localIp() -> str:
        if os.environ.get("SCREENSHOT_MODE") == "1":
            return "192.168.1.100"
        for iface, addrs in Sys.networkInterfaces().items():
            if iface.startswith("lo"):
                continue
            for a in addrs:
                if "." in a and not a.startswith("127."):
                    return a
        try:
            s = socket.socket(socket.AF_INET, socket.SOCK_DGRAM)
            s.settimeout(0.2)
            s.connect(("8.8.8.8", 80))
            ip = s.getsockname()[0]
            s.close()
            return ip
        except Exception:
            return "127.0.0.1"

    local_ip = localIp

    @staticmethod
    def macAddress() -> str:
        if os.environ.get("SCREENSHOT_MODE") == "1":
            return "02:00:00:00:00:01"
        import uuid

        node = uuid.getnode()
        mac = ":".join(f"{(node >> ele) & 0xFF:02x}" for ele in range(40, -1, -8))
        return mac

    mac_address = macAddress

    @staticmethod
    def wifiSsid() -> str:
        if os.environ.get("SCREENSHOT_MODE") == "1":
            return "Studio-Mesh-5G"
        p = Sys.osPlatform()
        if p == "darwin":
            out = Sys.execOr("networksetup -getairportnetwork en0", "")
            m = re.search(r"Current Wi-Fi Network:\s*(.+)", out)
            if m:
                return m.group(1).strip()
        elif p == "linux":
            out = Sys.execOr("iwgetid -r", "")
            if out:
                return out
        return "Wi-Fi Connected"

    wifi_ssid = wifiSsid

    @staticmethod
    def pingCheck(host: str = "8.8.8.8", timeout_ms: int = 2000) -> bool:
        clean = str(host or "").strip()
        if not clean or clean.startswith("-") or not re.match(r"^[a-zA-Z0-9.:_-]+$", clean):
            return False
        p = Sys.osPlatform()
        sec = str(max(1, round(timeout_ms / 1000)))
        ms_str = str(max(100, round(timeout_ms)))
        args = (
            ["ping", "-n", "1", "-w", ms_str, clean]
            if p == "win32"
            else ["ping", "-c", "1", "-W", ms_str if p == "darwin" else sec, clean]
        )
        try:
            res = subprocess.run(args, capture_output=True, timeout=max(2.0, timeout_ms / 1000 + 1))
            return res.returncode == 0
        except Exception:
            return False

    ping_check = pingCheck

    @staticmethod
    def checkPort(host: str, port: int, timeout_ms: int = 600) -> bool:
        try:
            with socket.create_connection((host, int(port)), timeout=max(0.05, timeout_ms / 1000.0)):
                return True
        except Exception:
            return False

    check_port = checkPort

    @staticmethod
    def portScan(host: str, start_port: int, end_port: int, timeout_ms: int = 600) -> list[int]:
        s_p = max(1, min(65535, int(start_port)))
        e_p = max(s_p, min(65535, int(end_port)))
        if e_p - s_p > 2048:
            e_p = s_p + 2048
        ports = list(range(s_p, e_p + 1))
        open_ports: list[int] = []
        with concurrent.futures.ThreadPoolExecutor(max_workers=20) as pool:
            futs = {pool.submit(Sys.checkPort, host, p, timeout_ms): p for p in ports}
            for fut in concurrent.futures.as_completed(futs):
                p = futs[fut]
                try:
                    if fut.result():
                        open_ports.append(p)
                except Exception:
                    pass
        return sorted(open_ports)

    port_scan = portScan

    @staticmethod
    def notify(title: str, message: str, sound: bool = True) -> None:
        p = Sys.osPlatform()
        if p == "darwin":
            if sound:
                script = 'on run argv\ndisplay notification (item 2 of argv) with title (item 1 of argv) sound name "default"\nend run'
            else:
                script = 'on run argv\ndisplay notification (item 2 of argv) with title (item 1 of argv)\nend run'
            try:
                subprocess.run(["osascript", "-e", script, str(title), str(message)], capture_output=True, timeout=3)
            except Exception:
                pass
        elif p == "linux":
            try:
                subprocess.run(["notify-send", "--", str(title), str(message)], capture_output=True, timeout=3)
            except Exception:
                pass

    @staticmethod
    def say(text: str, voice: str | None = None, rate: int | None = None) -> None:
        clean = str(text or "")
        if not clean:
            return
        p = Sys.osPlatform()
        if p == "darwin":
            args = ["say"]
            if voice and re.match(r"^[a-zA-Z0-9 _-]+$", voice):
                args.extend(["-v", voice])
            if rate and rate > 0:
                args.extend(["-r", str(round(rate))])
            args.extend(["--", clean])
            try:
                subprocess.Popen(
                    args,
                    stdin=subprocess.DEVNULL,
                    stdout=subprocess.DEVNULL,
                    stderr=subprocess.DEVNULL,
                    start_new_session=True,
                )
            except Exception:
                pass
        elif p == "linux":
            bin_name = "spd-say" if shutil.which("spd-say") else "espeak"
            try:
                subprocess.Popen(
                    [bin_name, "--", clean],
                    stdin=subprocess.DEVNULL,
                    stdout=subprocess.DEVNULL,
                    stderr=subprocess.DEVNULL,
                    start_new_session=True,
                )
            except Exception:
                pass


sys = Sys
