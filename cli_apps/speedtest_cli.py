#!/usr/bin/env python3
"""Network Speed & Latency Benchmarker CLI."""

from __future__ import annotations

import sys
import time
import urllib.request
from pathlib import Path
from typing import Any

_ROOT = str(Path(__file__).resolve().parent.parent)
if _ROOT not in sys.path:
    sys.path.insert(0, _ROOT)

from py_simplegui.simplecli import Ansi, SimpleCLI

_PING_TARGETS = [
    {"name": "Cloudflare DNS", "url": "https://1.1.1.1"},
    {"name": "Google DNS", "url": "https://8.8.8.8"},
    {"name": "Fastly CDN", "url": "https://www.fastly.com"},
]


def _measure_ping(url: str) -> int:
    t0 = time.perf_counter()
    try:
        req = urllib.request.Request(url, method="HEAD", headers={"User-Agent": "py_simplegui/1.0"})
        with urllib.request.urlopen(req, timeout=3.0) as resp:
            resp.read(65536)
        return round((time.perf_counter() - t0) * 1000.0)
    except Exception:
        return -1


def _measure_download(app: SimpleCLI, as_json: bool, size_mb: int = 10) -> dict[str, Any]:
    size_mb = min(50, max(1, int(size_mb)))
    test_url = f"https://speed.cloudflare.com/__down?bytes={size_mb * 1024 * 1024}"
    t0 = time.perf_counter()
    try:
        req = urllib.request.Request(test_url, headers={"User-Agent": "py_simplegui/1.0"})
        with urllib.request.urlopen(req, timeout=10.0) as resp:
            if not (200 <= resp.status < 300):
                raise RuntimeError(f"HTTP {resp.status}")
            received_bytes = 0
            total_bytes = size_mb * 1024 * 1024
            while True:
                chunk = resp.read(65536)
                if not chunk:
                    break
                received_bytes += len(chunk)
                if received_bytes > total_bytes:
                    break
                if not as_json and sys.stdout.isatty():
                    app.progressBar(received_bytes, total_bytes, "Downloading payload")

        duration_sec = max(1e-6, time.perf_counter() - t0)
        mbps = round((received_bytes * 8) / (duration_sec * 1024 * 1024), 2)
        return {
            "mbps": mbps,
            "durationMs": round(duration_sec * 1000),
            "bytes": received_bytes,
        }
    except Exception:
        small_start = time.perf_counter()
        fallback_url = "https://cdnjs.cloudflare.com/ajax/libs/react/18.2.0/umd/react.production.min.js"
        try:
            req = urllib.request.Request(fallback_url, headers={"User-Agent": "py_simplegui/1.0"})
            with urllib.request.urlopen(req, timeout=10.0) as resp:
                data = resp.read(16 * 1024 * 1024)
            duration_sec = max(1e-6, time.perf_counter() - small_start)
            mbps = round((len(data) * 8) / (duration_sec * 1024 * 1024), 2)
            return {
                "mbps": mbps,
                "durationMs": round(duration_sec * 1000),
                "bytes": len(data),
            }
        except Exception:
            return {"mbps": 0.0, "durationMs": 0, "bytes": 0}


def main(argv: list[str] | None = None) -> int:
    app = SimpleCLI.newApp("speedtest_cli", "1.0.0").setDescription(
        "Fast network latency and download bandwidth benchmarker"
    )
    app.addFlagInt("samples", "s", 5, "Number of ping samples to collect")
    app.addFlagBool("json", "j", False, "Output results as JSON")

    if not app.parseCli(argv):
        return 0

    samples = app.getFlagInt("samples") or 5
    as_json = app.getFlagBool("json")

    if not as_json:
        app.banner(
            "Network Speed & Latency Benchmarker",
            "Zero-Dependency Bandwidth & RTT Sentinel",
        )

    ping_results: list[dict[str, Any]] = []
    for target in _PING_TARGETS:
        pings: list[int] = []
        for _ in range(samples):
            p = _measure_ping(target["url"])
            if p > 0:
                pings.append(p)
        avg = round(sum(pings) / len(pings)) if pings else 0
        ping_results.append({"target": target["name"], "pings": pings, "avg": avg})

    if not as_json:
        app.println(f"\n{Ansi.bold('📡 Latency Distribution:')}")
        rows = [
            [
                r["target"],
                f"{r['avg']} ms",
                f"{min(r['pings'])} ms" if r["pings"] else "-",
                f"{max(r['pings'])} ms" if r["pings"] else "-",
                app.sparkline(r["pings"]),
            ]
            for r in ping_results
        ]
        app.table(["Endpoint", "Avg Latency", "Min", "Max", "Sparkline"], rows)
        app.println(f"\n{Ansi.bold('🚀 Testing Download Bandwidth...')}")

    dl = _measure_download(app, as_json, 10)

    if as_json:
        app.output(
            {
                "pingResults": ping_results,
                "download": {
                    "mbps": dl["mbps"],
                    "bytes": dl["bytes"],
                    "durationMs": dl["durationMs"],
                },
            },
            format="json",
        )
        return 0

    app.println("")
    primary_avg = ping_results[0]["avg"] if ping_results else 0
    primary_target = ping_results[0]["target"] if ping_results else "-"
    mbps = dl["mbps"]
    mb_per_sec = mbps / 8
    mb_total = dl["bytes"] / (1024 * 1024)
    dur_sec = dl["durationMs"] / 1000
    app.panel(
        "Speed Benchmark Results",
        "\n".join(
            [
                f"Download Throughput : {Ansi.bold(Ansi.green(f'{mbps} Mbps'))} ({mb_per_sec:.2f} MB/s)",
                f"Transferred Payload : {mb_total:.2f} MB in {dur_sec:.2f}s",
                f"Primary Latency RTT : {Ansi.cyan(f'{primary_avg} ms')} ({primary_target})",
            ]
        ),
    )
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
