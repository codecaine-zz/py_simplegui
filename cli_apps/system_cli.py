#!/usr/bin/env python3
"""System Information & Package Workstation CLI."""

from __future__ import annotations

import json
import os
import platform
import sys
import time
import urllib.parse
from pathlib import Path
from typing import Any

_ROOT = str(Path(__file__).resolve().parent.parent)
if _ROOT not in sys.path:
    sys.path.insert(0, _ROOT)

from py_simplegui.cli_engines.system_engine import SI_CATEGORIES, SI_METHODS, execute_si_method
from py_simplegui.simplecli import AlertKind, Ansi, SimpleCLI, Stdlib, Sys as ScliSys, TaskStatus

SI_METHOD_COUNT = len(SI_METHODS)


def _build_app() -> SimpleCLI:
    app = SimpleCLI.newApp("system-cli", "2.0.0").setDescription(
        "Cross-Platform Hardware Telemetry, Subsystem Explorer & Package Registry Inspector"
    )
    app.addFlagBool("telemetry", "t", False, "Display full hardware and memory telemetry")
    app.addFlagBool("cache", "c", False, "Inspect global package cache footprint")
    app.addFlagString("search", "s", "", "Search packages on npm/PyPI registry")
    app.addFlagBool("json", "j", False, "Output telemetry or search results in JSON format")
    app.addFlagString("method", "m", "", "Execute specific systeminformation method (e.g. cpu, mem, fsSize)")
    app.addFlagString("category", "C", "", "Execute all methods in a system category")
    app.addFlagString("param", "p", "", "Optional parameter for the method")
    app.addFlagBool("audit", "a", False, "Run comprehensive full-system hardware and OS audit")
    app.addFlagBool("list-apis", "l", False, f"List all {SI_METHOD_COUNT} supported systeminformation APIs")
    return app


def _inspect_package_cache() -> dict[str, Any]:
    candidates = [
        Path(ScliSys.osHomedir(), ".cache", "pip"),
        Path(ScliSys.osHomedir(), ".bun", "install", "cache"),
    ]
    cache_dir = next((c for c in candidates if c.exists()), candidates[0])
    exists = cache_dir.exists()
    total_size = 0
    file_count = 0
    if exists:
        try:
            entries = list(cache_dir.iterdir())
            file_count = len(entries)
            for f in entries[:500]:
                try:
                    if f.is_file():
                        total_size += f.stat().st_size
                except OSError:
                    pass
        except OSError:
            pass
    cache_mb = f"{total_size / (1024 * 1024):.2f}"
    return {
        "cacheDir": str(cache_dir),
        "exists": exists,
        "fileCount": file_count,
        "approximateSizeMb": cache_mb,
    }


def _search_registry(app: SimpleCLI, query: str) -> list[dict[str, str]]:
    app.info(f'Searching package registry for "{query}"...')
    try:
        url = f"https://registry.npmjs.org/-/v1/search?text={urllib.parse.quote(query)}&size=10"
        res = Stdlib.httpRequest("GET", url, timeout=10.0)
        if not res.ok or not isinstance(res.data, dict):
            raise RuntimeError(f"Registry responded with HTTP {res.status_code}")
        objects = res.data.get("objects") or []
        out: list[dict[str, str]] = []
        for item in objects:
            pkg = item.get("package") or {}
            pub = pkg.get("publisher") or {}
            auth = pkg.get("author") or {}
            out.append(
                {
                    "name": str(pkg.get("name", "")),
                    "version": str(pkg.get("version", "")),
                    "description": str(pkg.get("description", ""))[:60],
                    "author": str(pub.get("username") or auth.get("name") or "Unknown"),
                    "date": str(pkg.get("date", ""))[:10],
                }
            )
        return out
    except Exception as err:
        app.error(f"Registry search failed: {err}")
        return []


def main(argv: list[str] | None = None) -> int:
    app = _build_app()
    if not app.parseCli(argv):
        return 0

    app.banner("System & Package Workstation CLI", "v2.0.0 - Complete Cross-Platform Hardware Telemetry")

    mem_info = ScliSys.memoryInfo()
    total_mem = int(mem_info.total or 1)
    used_mem = int(mem_info.used or 0)
    free_mem = int(mem_info.free or 0)
    cpu_count = ScliSys.cpuCount()
    cpu_model = ScliSys.cpuModel()
    uptime_hours = f"{ScliSys.osUptime() / 3600.0:.1f}"

    telemetry_data = {
        "platform": f"{platform.system()} {ScliSys.osRelease()} ({ScliSys.osArch()})",
        "hostname": ScliSys.osHostname(),
        "cpus": f"{cpu_count}x {cpu_model}",
        "totalMemoryMb": round(total_mem / (1024 * 1024)),
        "usedMemoryMb": round(used_mem / (1024 * 1024)),
        "freeMemoryMb": round(free_mem / (1024 * 1024)),
        "memoryUsagePct": f"{(used_mem / total_mem) * 100.0:.1f}%",
        "uptimeHours": f"{uptime_hours} hours",
        "pythonVersion": sys.version.split()[0],
    }

    is_json = app.getFlagBool("json")
    search_q = app.getFlagString("search")
    check_cache = app.getFlagBool("cache")
    target_method = app.getFlagString("method")
    target_category = app.getFlagString("category")
    do_audit = app.getFlagBool("audit")
    list_apis = app.getFlagBool("list-apis")

    if list_apis:
        if is_json:
            serializable = {
                k: {kk: vv for kk, vv in v.items() if kk != "execute"}
                for k, v in SI_METHODS.items()
            }
            print(json.dumps(serializable, indent=2))
        else:
            app.panel(
                f"Available SystemInformation APIs ({SI_METHOD_COUNT} Total)",
                f"Organized across {len(SI_CATEGORIES)} domain categories",
            )
            for cat in SI_CATEGORIES:
                methods_in_cat = [m for m in SI_METHODS.values() if m["category"] == cat]
                app.info(f"📁 {cat} ({len(methods_in_cat)} methods):")
                app.table(
                    ["Method", "Description"],
                    [[m["name"], m["description"]] for m in methods_in_cat],
                )
        return 0

    if target_method:
        t0 = time.perf_counter()
        try:
            data = execute_si_method(target_method)
            elapsed = round((time.perf_counter() - t0) * 1000.0, 2)
            cat = SI_METHODS[target_method]["category"]
            if is_json:
                print(json.dumps({"success": True, "method": target_method, "category": cat, "elapsedMs": elapsed, "data": data}, indent=2))
            else:
                app.success(f"Executed '{target_method}' in {elapsed}ms ({cat}):")
                print(json.dumps(data, indent=2))
            return 0
        except Exception as err:
            if is_json:
                print(json.dumps({"success": False, "method": target_method, "error": str(err)}, indent=2))
            else:
                app.error(f"Execution failed for '{target_method}': {err}")
            return 1

    if target_category:
        methods = [m for m in SI_METHODS.values() if target_category.lower() in m["category"].lower()]
        if not methods:
            app.error(f"No category matching '{target_category}'. Use --list-apis to see available categories.")
            return 1
        cat_name = methods[0]["category"]
        app.info(f"Running {len(methods)} methods in category '{cat_name}'...")
        results: dict[str, Any] = {}
        for m in methods:
            try:
                results[m["name"]] = execute_si_method(m["name"])
            except Exception as err:
                results[m["name"]] = {"error": str(err)}
        if not is_json:
            app.success(f"Category '{cat_name}' execution complete:")
        print(json.dumps(results, indent=2))
        return 0

    if do_audit:
        app.info("Running comprehensive system audit...")
        t0 = time.perf_counter()
        audit_data: dict[str, Any] = {}
        for name in SI_METHODS:
            try:
                audit_data[name] = execute_si_method(name)
            except Exception as err:
                audit_data[name] = {"error": str(err)}
        elapsed = round((time.perf_counter() - t0) * 1000.0, 2)
        if not is_json:
            app.success(f"Audit completed in {elapsed}ms:")
        print(json.dumps(audit_data, indent=2))
        return 0

    if search_q:
        results = _search_registry(app, search_q)
        if is_json:
            print(json.dumps(results, indent=2))
        else:
            app.success(f"Found {len(results)} packages:")
            app.table(
                ["Package Name", "Version", "Publisher", "Updated", "Description"],
                [[r["name"], r["version"], r["author"], r["date"], r["description"]] for r in results],
            )
        return 0

    if check_cache:
        c = _inspect_package_cache()
        if is_json:
            print(json.dumps(c, indent=2))
        else:
            app.panel("Package Module Cache", f"Location: {c['cacheDir']}")
            app.printKv(
                {
                    "Directory Exists": app.green("Yes") if c["exists"] else app.red("No"),
                    "Cached Entries": f"{c['fileCount']} items",
                    "Disk Allocation": f"{c['approximateSizeMb']} MB (sample)",
                }
            )
        return 0

    if is_json:
        print(json.dumps(telemetry_data, indent=2))
    else:
        app.panel(
            "Hardware & System Telemetry",
            "Subsystem readings via system_engine & ScliSys",
        )
        app.printKv(
            {
                "Operating System": telemetry_data["platform"],
                "Hostname": telemetry_data["hostname"],
                "CPU Topology": telemetry_data["cpus"],
                "System Memory": f"{telemetry_data['usedMemoryMb']} MB / {telemetry_data['totalMemoryMb']} MB ({telemetry_data['memoryUsagePct']})",
                "System Uptime": telemetry_data["uptimeHours"],
                "Python Engine": f"v{telemetry_data['pythonVersion']}",
                "API Surface": f"{SI_METHOD_COUNT} systeminformation methods available (run `system_cli.py -l`)",
            }
        )
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
