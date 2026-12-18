#!/usr/bin/env python3
"""High-Performance HTTP API Benchmark & Latency Stress Tester."""

from __future__ import annotations

import concurrent.futures
import json
import sys
import threading
import time
import urllib.error
import urllib.request
from dataclasses import dataclass
from pathlib import Path

_ROOT = str(Path(__file__).resolve().parent.parent)
if _ROOT not in sys.path:
    sys.path.insert(0, _ROOT)

from py_simplegui.simplecli import SimpleCLI, Stdlib


@dataclass
class RequestResult:
    duration_ms: float
    status_code: int
    is_success: bool
    error_msg: str


def _execute_one(url: str, method: str, body: str) -> RequestResult:
    data_bytes = None
    headers: dict[str, str] = {}
    if method not in ("GET", "HEAD") and body:
        data_bytes = body.encode("utf-8")
        headers["Content-Type"] = "application/json"

    if not Stdlib.isUrl(url):
        return RequestResult(duration_ms=0.0, status_code=0, is_success=False, error_msg="Only http:// and https:// URLs are allowed")
    req = urllib.request.Request(url, data=data_bytes, headers=headers, method=method)
    t0 = time.perf_counter()
    try:
        with urllib.request.urlopen(req, timeout=20.0) as resp:
            resp.read(4 * 1024 * 1024)
            duration_ms = (time.perf_counter() - t0) * 1000.0
            code = int(resp.status)
            return RequestResult(
                duration_ms=duration_ms,
                status_code=code,
                is_success=200 <= code < 400,
                error_msg="",
            )
    except urllib.error.HTTPError as err:
        if err.fp:
            err.read(1024 * 1024)
        duration_ms = (time.perf_counter() - t0) * 1000.0
        code = int(err.code)
        return RequestResult(
            duration_ms=duration_ms,
            status_code=code,
            is_success=200 <= code < 400,
            error_msg=str(err.reason or err),
        )
    except Exception as exc:
        duration_ms = (time.perf_counter() - t0) * 1000.0
        return RequestResult(
            duration_ms=duration_ms,
            status_code=0,
            is_success=False,
            error_msg=str(exc),
        )


def main(argv: list[str] | None = None) -> int:
    app = SimpleCLI.newApp("API-Stress-Bench", "1.0.0").setDescription(
        "High-Performance HTTP API Benchmark & Latency Stress Tester"
    )
    app.addFlagString("url", "u", "https://httpbin.org/get", "Target URL to benchmark")
    app.addFlagString("method", "m", "GET", "HTTP method (GET, POST, PUT, DELETE, HEAD)")
    app.addFlagString("body", "b", "", "Request payload string for POST/PUT")
    app.addFlagInt("requests", "n", 20, "Total number of requests to execute")
    app.addFlagInt("concurrency", "c", 4, "Number of concurrent worker threads")
    app.addFlagString("export", "e", "", "Export benchmark results to JSON file")

    if not app.parseCli(argv):
        return 0

    app.banner("API Stress Bench & Latency Analyzer", "v1.0.0 - High-Throughput HTTP Engine")

    target_url = app.getFlagString("url")
    method = app.getFlagString("method").upper()
    body = app.getFlagString("body")
    total_reqs = min(10_000, max(1, app.getFlagInt("requests")))
    concurrency = min(64, max(1, app.getFlagInt("concurrency")))
    export_path = app.getFlagString("export")

    if not Stdlib.isUrl(target_url):
        app.error(f'Invalid URL format: "{target_url}". Must start with http:// or https://')
        return 1

    app.printKv(
        {
            "Target URL": target_url,
            "HTTP Method": method,
            "Total Count": f"{total_reqs} requests",
            "Concurrency": f"{concurrency} worker threads",
        }
    )

    app.step(1, "Executing high-concurrency benchmark run")

    all_results: list[RequestResult] = []
    lock = threading.Lock()
    reqs_done = 0
    start_bench = time.perf_counter()

    def _run_batch(count: int) -> None:
        nonlocal reqs_done
        for _ in range(count):
            res = _execute_one(target_url, method, body)
            with lock:
                all_results.append(res)
                reqs_done += 1
                app.progressBar(reqs_done, total_reqs, "Requests Dispatched")

    reqs_per_worker = total_reqs // concurrency
    remainder = total_reqs % concurrency

    with concurrent.futures.ThreadPoolExecutor(max_workers=concurrency) as executor:
        futures = []
        for w in range(concurrency):
            count = reqs_per_worker + (remainder if w == 0 else 0)
            if count > 0:
                futures.append(executor.submit(_run_batch, count))
        for fut in concurrent.futures.as_completed(futures):
            fut.result()

    total_duration_sec = time.perf_counter() - start_bench
    throughput_rps = len(all_results) / total_duration_sec if total_duration_sec > 0 else 0.0

    app.step(2, "Computing Statistical Metrics & Latency Distribution")

    latencies = [r.duration_ms for r in all_results]
    status_counts: dict[int, int] = {}
    successes = 0
    failures = 0

    for r in all_results:
        status_counts[r.status_code] = status_counts.get(r.status_code, 0) + 1
        if r.is_success:
            successes += 1
        else:
            failures += 1

    mean_lat = Stdlib.mean(latencies)
    median_lat = Stdlib.median(latencies)
    stddev_lat = Stdlib.stddev(latencies)
    rms_lat = Stdlib.rms(latencies)
    min_lat = Stdlib.min(latencies)
    max_lat = Stdlib.max(latencies)
    p95_lat = Stdlib.percentile(latencies, 95)

    fail_display = app.red(str(failures)) if failures > 0 else "0"
    app.printKv(
        {
            "Total Duration": f"{total_duration_sec:.2f} seconds",
            "Throughput": f"{throughput_rps:.1f} req/sec",
            "Success / Fail": f"{app.green(str(successes))} success / {fail_display} errors",
            "Fastest (Min)": f"{min_lat:.2f} ms",
            "Slowest (Max)": f"{max_lat:.2f} ms",
            "Average (Mean)": f"{mean_lat:.2f} ms",
            "Median (p50)": f"{median_lat:.2f} ms",
            "p95 Latency": f"{p95_lat:.2f} ms",
            "Std Deviation": f"±{stddev_lat:.2f} ms",
            "Root Mean Sq": f"{rms_lat:.2f} ms",
            "Latency Sparkline": app.sparkline(latencies[:30]),
        }
    )

    app.step(3, "HTTP Status Code Distribution Breakdown")
    status_rows: list[list[str | int]] = []
    for code, count in status_counts.items():
        code_label = "Network Error / Timeout" if code == 0 else str(code)
        pct = f"{(count / len(all_results)) * 100:.1f}%"
        status_rows.append([code_label, count, pct])
    app.table(["HTTP Status Code", "Response Count", "Percentage"], status_rows)

    if export_path:
        app.step(4, "Exporting Benchmark Metrics to JSON")
        report = {
            "target_url": target_url,
            "method": method,
            "total_requests": len(all_results),
            "concurrency": concurrency,
            "duration_sec": total_duration_sec,
            "throughput_rps": throughput_rps,
            "latency_mean_ms": mean_lat,
            "latency_median_ms": median_lat,
            "latency_min_ms": min_lat,
            "latency_max_ms": max_lat,
            "latency_std_dev_ms": stddev_lat,
            "latency_p95_ms": p95_lat,
        }
        Path(export_path).write_text(json.dumps(report, indent=2), encoding="utf-8")
        app.success(f"Report saved to: {export_path}")

    app.divider("─", 64)
    app.success(f"API benchmark completed in {app.elapsedMs()} ms.")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
