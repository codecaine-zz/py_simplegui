"""Pure-Python cross-platform system telemetry, filesystem, and process utilities."""

from __future__ import annotations

import asyncio
import concurrent.futures
import gzip as _gzip
import hashlib
import http.server
import inspect
import json
import mimetypes
import os
import platform
import re
import secrets
import shutil
import signal
import socket
import subprocess
import tempfile
import threading
import time
import urllib.parse
import urllib.request
import zlib
from pathlib import Path
from typing import Any, Callable, Sequence

from .types import ExecResult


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


class _SysMeta(type):
    def __getattr__(cls, name: str) -> Any:
        parts = name.split("_")
        camel = parts[0] + "".join(p.capitalize() for p in parts[1:])
        if camel != name and camel in cls.__dict__:
            return getattr(cls, camel)
        raise AttributeError(f"{cls.__name__!r} has no attribute {name!r}")


class SimpleServerRequest:
    """Request wrapper passed to `Sys.serveJson` / `Sys.serve` handlers."""

    def __init__(
        self,
        method: str,
        path: str,
        url: str,
        headers: dict[str, str],
        query: dict[str, str],
        body: bytes,
    ) -> None:
        self.method = method
        self.path = path
        self.url = url
        self.headers = headers
        self.query = query
        self.body = body

    def text(self) -> str:
        return self.body.decode("utf-8", errors="replace")

    def json(self) -> Any:
        return json.loads(self.text()) if self.body else None


class _SimpleHttpServerHandle:
    """Handle for a daemon-threaded `ThreadingHTTPServer` returned by `Sys.serve*`."""

    def __init__(self, httpd: http.server.ThreadingHTTPServer, hostname: str) -> None:
        self._httpd = httpd
        self.hostname = hostname
        self.port = int(httpd.server_address[1])
        self.url = f"http://{hostname}:{self.port}"
        self._thread = threading.Thread(target=httpd.serve_forever, daemon=True)
        self._thread.start()

    def stop(self) -> None:
        try:
            self._httpd.shutdown()
            self._httpd.server_close()
        except Exception:
            pass

    close = stop

    def __enter__(self) -> "_SimpleHttpServerHandle":
        return self

    def __exit__(self, *_: Any) -> None:
        self.stop()


def _parse_semver(v: str) -> tuple[int, int, int, str]:
    clean = str(v or "").strip().lstrip("vV")
    base = clean.split("+", 1)[0]
    if "-" in base:
        core, pre = base.split("-", 1)
    else:
        core, pre = base, ""
    nums = (core.split(".") + ["0", "0", "0"])[:3]
    try:
        return int(nums[0]), int(nums[1]), int(nums[2]), pre
    except ValueError:
        return 0, 0, 0, pre


def _match_route_pattern(pattern: str, req_path: str) -> dict[str, str] | None:
    if pattern == "*":
        return {}
    p_parts = [x for x in pattern.strip("/").split("/") if x]
    r_parts = [x for x in req_path.strip("/").split("/") if x]
    if len(p_parts) != len(r_parts):
        return None
    params: dict[str, str] = {}
    for pp, rp in zip(p_parts, r_parts):
        if pp.startswith(":"):
            params[pp[1:]] = urllib.parse.unquote(rp)
        elif pp != rp:
            return None
    return params


def _invoke_route_handler(fn: Callable[..., Any], req: SimpleServerRequest, params: dict[str, str]) -> Any:
    try:
        sig = inspect.signature(fn)
        n = len([
            p for p in sig.parameters.values()
            if p.kind in (inspect.Parameter.POSITIONAL_ONLY, inspect.Parameter.POSITIONAL_OR_KEYWORD)
        ])
        has_varargs = any(p.kind == inspect.Parameter.VAR_POSITIONAL for p in sig.parameters.values())
    except (ValueError, TypeError):
        n, has_varargs = 2, False
    if has_varargs or n >= 2:
        res = fn(req, params)
    elif n == 1:
        res = fn(req)
    else:
        res = fn()
    if inspect.isawaitable(res):
        res = asyncio.run(res)
    return res


class Sys(metaclass=_SysMeta):
    """Cross-platform OS, hardware, network, server, and process helper class."""

    _mem_cache: tuple[float, _AttrDict] | None = None

    @staticmethod
    def exec(command: str, cwd: str | None = None, timeout: float | None = 30.0) -> ExecResult:
        t0 = time.perf_counter()
        try:
            res = subprocess.run(
                command,
                shell=True,
                cwd=cwd or os.getcwd(),
                capture_output=True,
                text=True,
                timeout=timeout,
            )
            dur = round((time.perf_counter() - t0) * 1000.0, 2)
            stdout_s = (res.stdout or "").strip()
            stderr_s = (res.stderr or "").strip()
            out = stdout_s or stderr_s
            return ExecResult(
                output=out,
                exit_code=int(res.returncode),
                stdout=res.stdout or "",
                stderr=res.stderr or "",
                duration_ms=dur,
                timed_out=False,
                attempts=1,
            )
        except subprocess.TimeoutExpired as exc:
            dur = round((time.perf_counter() - t0) * 1000.0, 2)
            return ExecResult(
                output=f"Command timed out after {timeout}s",
                exit_code=124,
                stdout=(exc.stdout or "") if isinstance(exc.stdout, str) else "",
                stderr=(exc.stderr or "") if isinstance(exc.stderr, str) else "",
                duration_ms=dur,
                timed_out=True,
                attempts=1,
            )
        except Exception as exc:
            dur = round((time.perf_counter() - t0) * 1000.0, 2)
            return ExecResult(output=str(exc), exit_code=1, stdout="", stderr=str(exc), duration_ms=dur)

    @staticmethod
    def execOr(command: str, fallback: str = "", cwd: str | None = None) -> str:
        res = Sys.exec(command, cwd=cwd)
        return res.output if res.exit_code == 0 and res.output else fallback

    exec_or = execOr

    @staticmethod
    def execBg(command: str, cwd: str | None = None) -> subprocess.Popen[Any]:
        return subprocess.Popen(
            command,
            shell=True,
            cwd=cwd or os.getcwd(),
            stdin=subprocess.DEVNULL,
            stdout=subprocess.DEVNULL,
            stderr=subprocess.DEVNULL,
            start_new_session=True,
        )

    @staticmethod
    def execInDir(dir_path: str, command: str, timeout: float | None = 30.0) -> ExecResult:
        return Sys.exec(command, cwd=Sys.expandTilde(dir_path), timeout=timeout)

    @staticmethod
    def execTimeout(command: str, timeout_ms: float = 5000.0, cwd: str | None = None) -> ExecResult:
        return Sys.exec(command, cwd=cwd, timeout=max(0.05, float(timeout_ms) / 1000.0))

    @staticmethod
    def execRetry(
        command: str,
        retries: int = 3,
        delay_ms: float = 250.0,
        cwd: str | None = None,
    ) -> ExecResult:
        attempts = max(1, int(retries))
        last: ExecResult | None = None
        for idx in range(1, attempts + 1):
            res = Sys.exec(command, cwd=cwd)
            res.attempts = idx
            last = res
            if res.exit_code == 0:
                return res
            if idx < attempts:
                time.sleep(max(0.01, float(delay_ms) / 1000.0))
        return last or ExecResult(output="", exit_code=1, attempts=attempts)

    @staticmethod
    def execParallel(commands: Sequence[str], max_workers: int = 4, cwd: str | None = None) -> list[ExecResult]:
        if not commands:
            return []
        workers = max(1, min(int(max_workers), len(commands)))
        with concurrent.futures.ThreadPoolExecutor(max_workers=workers) as pool:
            return list(pool.map(lambda c: Sys.exec(c, cwd=cwd), commands))

    @staticmethod
    def killProcess(pid: int, sig: int = signal.SIGTERM) -> bool:
        try:
            os.kill(int(pid), sig)
            return True
        except OSError:
            return False

    @staticmethod
    def which(binary: str) -> str | None:
        return shutil.which(binary)

    @staticmethod
    def hasBinary(binary: str) -> bool:
        return shutil.which(binary) is not None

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

    # ------------------------------------------------------------------
    # Memory, Power, OS, Filesystem & Env Helpers
    # ------------------------------------------------------------------

    @staticmethod
    def ramTotal() -> int:
        return int(Sys.memoryInfo().get("total", 0))

    @staticmethod
    def ramFree() -> int:
        return int(Sys.memoryInfo().get("free", 0))

    @staticmethod
    def ramUsed() -> int:
        return int(Sys.memoryInfo().get("used", 0))

    @staticmethod
    def ramPercent() -> float:
        return float(Sys.memoryInfo().get("percent", 0.0))

    @staticmethod
    def osTmpdir() -> str:
        return tempfile.gettempdir()

    @staticmethod
    def isCharging() -> bool:
        if Sys.osPlatform() == "darwin":
            out = Sys.execOr("pmset -g batt", "")
            return "AC Power" in out or "charging" in out.lower()
        return True

    @staticmethod
    def pythonVersion() -> str:
        return platform.python_version()

    @staticmethod
    def tempFile(prefix: str = "scli_", suffix: str = ".tmp") -> str:
        fd, path = tempfile.mkstemp(prefix=prefix, suffix=suffix)
        os.close(fd)
        return path

    @staticmethod
    def tempDir(prefix: str = "scli_") -> str:
        return tempfile.mkdtemp(prefix=prefix)

    @staticmethod
    def touch(file_path: str) -> str:
        p = Path(Sys.expandTilde(file_path))
        p.parent.mkdir(parents=True, exist_ok=True)
        p.touch(exist_ok=True)
        return str(p)

    @staticmethod
    def chmod(file_path: str, mode: int | str) -> None:
        m = int(mode, 8) if isinstance(mode, str) else int(mode)
        os.chmod(Sys.expandTilde(file_path), m)

    @staticmethod
    def readText(file_path: str) -> str:
        return Path(Sys.expandTilde(file_path)).read_text(encoding="utf-8")

    readTextSync = readText

    @staticmethod
    def readBytes(file_path: str) -> bytes:
        return Path(Sys.expandTilde(file_path)).read_bytes()

    @staticmethod
    def readJson(file_path: str, fallback: Any = None) -> Any:
        p = Path(Sys.expandTilde(file_path))
        if not p.exists():
            return fallback
        try:
            return json.loads(p.read_text(encoding="utf-8"))
        except Exception:
            if fallback is not None:
                return fallback
            raise

    readJsonSync = readJson

    @staticmethod
    def write(file_path: str, data: str | bytes | bytearray) -> str:
        p = Path(Sys.expandTilde(file_path))
        p.parent.mkdir(parents=True, exist_ok=True)
        tmp = p.parent / f".{p.name}.{secrets.token_hex(6)}.tmp"
        try:
            if isinstance(data, (bytes, bytearray)):
                tmp.write_bytes(bytes(data))
            else:
                tmp.write_text(str(data), encoding="utf-8")
            os.replace(tmp, p)
        except Exception:
            try:
                tmp.unlink(missing_ok=True)
            except OSError:
                pass
            raise
        return str(p)

    writeSync = write

    @staticmethod
    def writeJson(file_path: str, data: Any, indent: int = 2) -> str:
        return Sys.write(file_path, json.dumps(data, indent=indent, default=str))

    @staticmethod
    def append(file_path: str, data: str | bytes | bytearray) -> str:
        p = Path(Sys.expandTilde(file_path))
        p.parent.mkdir(parents=True, exist_ok=True)
        if isinstance(data, (bytes, bytearray)):
            with open(p, "ab") as fh:
                fh.write(bytes(data))
        else:
            with open(p, "a", encoding="utf-8") as fh:
                fh.write(str(data))
        return str(p)

    @staticmethod
    def fileExists(file_path: str) -> bool:
        return os.path.exists(Sys.expandTilde(file_path))

    @staticmethod
    def fileSize(file_path: str) -> int:
        try:
            return int(os.path.getsize(Sys.expandTilde(file_path)))
        except OSError:
            return 0

    @staticmethod
    def fileMime(file_path: str) -> str:
        mime, _ = mimetypes.guess_type(str(file_path))
        return mime or "application/octet-stream"

    @staticmethod
    def deleteFile(file_path: str) -> bool:
        try:
            os.unlink(Sys.expandTilde(file_path))
            return True
        except OSError:
            return False

    @staticmethod
    def ensureDir(dir_path: str) -> str:
        p = Path(Sys.expandTilde(dir_path))
        p.mkdir(parents=True, exist_ok=True)
        return str(p)

    @staticmethod
    def getEnv(key: str, default_val: str = "") -> str:
        return os.environ.get(str(key), default_val)

    @staticmethod
    def setEnv(key: str, value: str) -> None:
        os.environ[str(key)] = str(value)

    @staticmethod
    def requireEnv(key: str) -> str:
        val = os.environ.get(str(key))
        if val is None or val == "":
            raise RuntimeError(f"Missing required environment variable: {key}")
        return val

    # ------------------------------------------------------------------
    # Timing, Hashing, Compression & Semver
    # ------------------------------------------------------------------

    @staticmethod
    def sleep(ms: float) -> None:
        time.sleep(max(0.0, float(ms) / 1000.0))

    @staticmethod
    def nanoseconds() -> int:
        return time.perf_counter_ns()

    @staticmethod
    def measure(fn: Callable[[], Any]) -> _AttrDict:
        t0 = time.perf_counter_ns()
        res = fn()
        dur_ns = time.perf_counter_ns() - t0
        return _AttrDict(result=res, durationMs=round(dur_ns / 1_000_000.0, 3), durationNs=dur_ns)

    @staticmethod
    def measureAsync(fn: Callable[[], Any]) -> _AttrDict:
        t0 = time.perf_counter_ns()
        res = fn()
        if inspect.isawaitable(res):
            res = asyncio.run(res)
        dur_ns = time.perf_counter_ns() - t0
        return _AttrDict(result=res, durationMs=round(dur_ns / 1_000_000.0, 3), durationNs=dur_ns)

    @staticmethod
    def fastHash(data: str | bytes | bytearray, seed: int = 0) -> str:
        raw = bytes(data) if isinstance(data, (bytes, bytearray)) else str(data).encode("utf-8")
        person = str(int(seed)).encode("ascii")[:16]
        return hashlib.blake2b(raw, digest_size=16, person=person).hexdigest()

    @staticmethod
    def crc32(data: str | bytes | bytearray) -> int:
        raw = bytes(data) if isinstance(data, (bytes, bytearray)) else str(data).encode("utf-8")
        return zlib.crc32(raw) & 0xFFFFFFFF

    @staticmethod
    def adler32(data: str | bytes | bytearray) -> int:
        raw = bytes(data) if isinstance(data, (bytes, bytearray)) else str(data).encode("utf-8")
        return zlib.adler32(raw) & 0xFFFFFFFF

    @staticmethod
    def gzip(data: str | bytes | bytearray) -> bytes:
        raw = bytes(data) if isinstance(data, (bytes, bytearray)) else str(data).encode("utf-8")
        return _gzip.compress(raw)

    @staticmethod
    def gunzip(data: bytes | bytearray) -> bytes:
        return _gzip.decompress(bytes(data))

    @staticmethod
    def deflate(data: str | bytes | bytearray) -> bytes:
        raw = bytes(data) if isinstance(data, (bytes, bytearray)) else str(data).encode("utf-8")
        return zlib.compress(raw)

    @staticmethod
    def inflate(data: bytes | bytearray) -> bytes:
        return zlib.decompress(bytes(data))

    @staticmethod
    def semverCompare(v1: str, v2: str) -> int:
        a = _parse_semver(v1)
        b = _parse_semver(v2)
        if a[:3] != b[:3]:
            return -1 if a[:3] < b[:3] else 1
        if a[3] == b[3]:
            return 0
        if not a[3]:
            return 1
        if not b[3]:
            return -1
        return -1 if a[3] < b[3] else 1

    @staticmethod
    def semverSatisfies(version: str, range_expr: str) -> bool:
        expr = str(range_expr or "").strip()
        if not expr or expr == "*":
            return True
        for part in expr.split():
            p = part.strip()
            if p.startswith("^"):
                target = _parse_semver(p[1:])
                cur = _parse_semver(version)
                if cur[0] != target[0] or Sys.semverCompare(version, p[1:]) < 0:
                    return False
            elif p.startswith("~"):
                target = _parse_semver(p[1:])
                cur = _parse_semver(version)
                if cur[:2] != target[:2] or Sys.semverCompare(version, p[1:]) < 0:
                    return False
            elif p.startswith(">="):
                if Sys.semverCompare(version, p[2:]) < 0:
                    return False
            elif p.startswith("<="):
                if Sys.semverCompare(version, p[2:]) > 0:
                    return False
            elif p.startswith(">"):
                if Sys.semverCompare(version, p[1:]) <= 0:
                    return False
            elif p.startswith("<"):
                if Sys.semverCompare(version, p[1:]) >= 0:
                    return False
            elif p.startswith("="):
                if Sys.semverCompare(version, p[1:]) != 0:
                    return False
            else:
                if Sys.semverCompare(version, p) != 0:
                    return False
        return True

    # ------------------------------------------------------------------
    # Network, Desktop & Stdlib HTTP Servers
    # ------------------------------------------------------------------

    @staticmethod
    def dnsLookup(hostname: str) -> list[str]:
        try:
            infos = socket.getaddrinfo(str(hostname).strip(), None)
            seen: list[str] = []
            for item in infos:
                addr = str(item[4][0])
                if addr not in seen:
                    seen.append(addr)
            return seen
        except OSError:
            return []

    @staticmethod
    def waitForPort(host: str, port: int, timeout_ms: float = 10_000.0, interval_ms: float = 150.0) -> bool:
        deadline = time.monotonic() + max(0.05, float(timeout_ms) / 1000.0)
        step = max(0.02, float(interval_ms) / 1000.0)
        while time.monotonic() < deadline:
            if Sys.checkPort(host, port, timeout_ms=min(500, int(timeout_ms))):
                return True
            time.sleep(step)
        return False

    @staticmethod
    def waitForHttp(url: str, timeout_ms: float = 10_000.0, interval_ms: float = 200.0) -> bool:
        parsed = urllib.parse.urlparse(str(url or "").strip())
        if parsed.scheme.lower() not in ("http", "https") or not parsed.hostname:
            raise ValueError("Only http:// and https:// URLs are supported by waitForHttp")
        deadline = time.monotonic() + max(0.05, float(timeout_ms) / 1000.0)
        step = max(0.02, float(interval_ms) / 1000.0)
        while time.monotonic() < deadline:
            try:
                with urllib.request.urlopen(parsed.geturl(), timeout=2.0) as resp:
                    if 200 <= resp.status < 400:
                        return True
            except Exception:
                pass
            time.sleep(step)
        return False

    @staticmethod
    def beep() -> None:
        print("\a", end="", flush=True)

    @staticmethod
    def clipboardCopy(text: str) -> bool:
        try:
            from ..system import copy_to_clipboard

            return bool(copy_to_clipboard(str(text)))
        except Exception:
            return False

    @staticmethod
    def clipboardPaste() -> str:
        try:
            from ..system import read_clipboard_text

            return str(read_clipboard_text() or "")
        except Exception:
            return ""

    @staticmethod
    def openUrl(url_or_path: str) -> bool:
        try:
            from ..system import open_external

            return bool(open_external(str(url_or_path)))
        except Exception:
            return False

    @staticmethod
    def serve(
        handler: Callable[[SimpleServerRequest], Any],
        port: int = 0,
        hostname: str = "127.0.0.1",
    ) -> _SimpleHttpServerHandle:
        class _Handler(http.server.BaseHTTPRequestHandler):
            def log_message(self, format: str, *args: Any) -> None:  # noqa: A002
                return

            def _handle(self) -> None:
                parsed = urllib.parse.urlparse(self.path)
                length = int(self.headers.get("Content-Length") or 0)
                body = self.rfile.read(length) if length > 0 else b""
                hdrs = {k.lower(): v for k, v in self.headers.items()}
                query = {k: v[-1] if v else "" for k, v in urllib.parse.parse_qs(parsed.query).items()}
                req = SimpleServerRequest(
                    method=self.command,
                    path=parsed.path or "/",
                    url=f"http://{hostname}:{self.server.server_address[1]}{self.path}",
                    headers=hdrs,
                    query=query,
                    body=body,
                )
                try:
                    out = handler(req)
                    if inspect.isawaitable(out):
                        out = asyncio.run(out)
                except Exception as exc:
                    data = json.dumps({"error": str(exc)}).encode("utf-8")
                    self.send_response(500)
                    self.send_header("Content-Type", "application/json")
                    self.send_header("Content-Length", str(len(data)))
                    self.end_headers()
                    self.wfile.write(data)
                    return

                status = 200
                extra_headers: dict[str, str] = {}
                payload: Any = out
                if isinstance(out, tuple):
                    if len(out) >= 2:
                        status, payload = int(out[0]), out[1]
                    if len(out) >= 3 and isinstance(out[2], dict):
                        extra_headers = {str(k): str(v) for k, v in out[2].items()}

                if isinstance(payload, (bytes, bytearray)):
                    raw = bytes(payload)
                    ctype = extra_headers.pop("Content-Type", extra_headers.pop("content-type", "application/octet-stream"))
                elif isinstance(payload, (dict, list)):
                    raw = json.dumps(payload, default=str).encode("utf-8")
                    ctype = extra_headers.pop("Content-Type", extra_headers.pop("content-type", "application/json"))
                else:
                    raw = str("" if payload is None else payload).encode("utf-8")
                    ctype = extra_headers.pop("Content-Type", extra_headers.pop("content-type", "text/plain; charset=utf-8"))

                self.send_response(status)
                self.send_header("Content-Type", ctype)
                for hk, hv in extra_headers.items():
                    self.send_header(hk, hv)
                self.send_header("Content-Length", str(len(raw)))
                self.end_headers()
                if self.command != "HEAD":
                    self.wfile.write(raw)

            do_GET = do_POST = do_PUT = do_PATCH = do_DELETE = do_HEAD = do_OPTIONS = _handle

        httpd = http.server.ThreadingHTTPServer((hostname, int(port)), _Handler)
        return _SimpleHttpServerHandle(httpd, hostname)

    @staticmethod
    def serveStatic(directory: str, port: int = 0, hostname: str = "127.0.0.1") -> _SimpleHttpServerHandle:
        root = Path(Sys.expandTilde(directory)).resolve()

        def _handler(req: SimpleServerRequest):
            rel = urllib.parse.unquote(req.path).lstrip("/")
            if not rel:
                rel = "index.html"
            target = (root / rel).resolve()
            try:
                target.relative_to(root)
            except ValueError:
                return 403, {"error": "Forbidden"}, {}
            if not target.is_file():
                return 404, {"error": "Not found"}, {}
            ctype, _ = mimetypes.guess_type(target.name)
            return 200, target.read_bytes(), {"Content-Type": ctype or "application/octet-stream"}

        return Sys.serve(_handler, port=port, hostname=hostname)

    @staticmethod
    def serveJson(
        routes_or_handler: dict[str, Any] | Callable[..., Any],
        port: int = 0,
        hostname: str = "127.0.0.1",
    ) -> _SimpleHttpServerHandle:
        if callable(routes_or_handler):
            return Sys.serve(routes_or_handler, port=port, hostname=hostname)

        routes = dict(routes_or_handler)

        def _handler(req: SimpleServerRequest):
            for key, target in routes.items():
                parts = str(key).strip().split(None, 1)
                if len(parts) == 2 and parts[0].isupper():
                    r_method, r_pat = parts[0], parts[1]
                    if r_method != req.method:
                        continue
                else:
                    r_pat = str(key).strip()
                params = _match_route_pattern(r_pat, req.path)
                if params is None:
                    continue
                if callable(target):
                    return _invoke_route_handler(target, req, params)
                return 200, target
            return 404, {"error": "Not found", "path": req.path}

        return Sys.serve(_handler, port=port, hostname=hostname)


sys = Sys
