#!/usr/bin/env python3
"""Environment Secret & Config Auditor CLI."""

from __future__ import annotations

import json
import os
import re
import sys
from pathlib import Path
from typing import Any

_ROOT = str(Path(__file__).resolve().parent.parent)
if _ROOT not in sys.path:
    sys.path.insert(0, _ROOT)

from py_simplegui.simplecli import AlertKind, Ansi, SimpleCLI, Stdlib, Sys as ScliSys, TaskStatus


def _build_app() -> SimpleCLI:
    app = SimpleCLI.newApp("env_cli", "1.0.0").setDescription(
        "Environment variable auditor, syntax validator, and .env.example diff inspector"
    )
    app.addFlagString("file", "f", ".env", "Path to .env file")
    app.addFlagString("example", "e", ".env.example", "Path to .env.example file for comparison")
    app.addFlagBool("unmask", "u", False, "Reveal raw secret values (default is masked)")
    app.addFlagBool("json", "j", False, "Output results as JSON")
    return app


def parse_env(content: str) -> dict[str, Any]:
    vars_map: dict[str, str] = {}
    errors: list[str] = []
    duplicates: list[str] = []

    for idx, line in enumerate(content.splitlines()):
        trimmed = line.strip()
        if not trimmed or trimmed.startswith("#"):
            continue
        if trimmed.startswith("export "):
            trimmed = trimmed[7:].strip()

        if "=" not in trimmed:
            errors.append(f'Line {idx + 1}: Missing \'=\' separator ("{trimmed}")')
            continue

        key, val = trimmed.split("=", 1)
        key = key.strip()
        val = val.strip()

        if not re.match(r"^[A-Za-z_][A-Za-z0-9_]*$", key):
            errors.append(f'Line {idx + 1}: Invalid variable identifier "{key}"')

        if key in vars_map:
            duplicates.append(key)

        if len(val) >= 2 and ((val[0] == '"' and val[-1] == '"') or (val[0] == "'" and val[-1] == "'")):
            val = val[1:-1]

        vars_map[key] = val

    return {"vars": vars_map, "errors": errors, "duplicates": duplicates}


def mask_secret(val: str) -> str:
    if len(val) <= 4:
        return "••••"
    return val[:2] + ("•" * max(4, len(val) - 4)) + val[-2:]


def main(argv: list[str] | None = None) -> int:
    app = _build_app()
    if not app.parseCli(argv):
        return 0

    raw_file = app.getFlagString("file")
    env_path = os.path.abspath(raw_file)
    example_path = os.path.abspath(app.getFlagString("example"))
    unmask = app.getFlagBool("unmask")
    is_json = app.getFlagBool("json")

    if not os.path.exists(env_path):
        if raw_file in (".env", "./.env") and os.path.exists(example_path):
            env_path = example_path
        else:
            if is_json:
                print(json.dumps({"error": "File Not Found", "file": env_path}, indent=2))
            else:
                app.alert(
                    AlertKind.CAUTION,
                    "File Not Found",
                    f"Target env file not found at: {env_path}",
                )
            return 1

    env_content = Path(env_path).read_text(encoding="utf-8")
    parsed = parse_env(env_content)
    vars_map: dict[str, str] = parsed["vars"]
    errors: list[str] = parsed["errors"]
    duplicates: list[str] = parsed["duplicates"]

    example_vars: dict[str, str] | None = None
    missing_from_env: list[str] = []
    extra_in_env: list[str] = []

    if os.path.exists(example_path):
        ex_content = Path(example_path).read_text(encoding="utf-8")
        example_vars = parse_env(ex_content)["vars"]
        missing_from_env = [k for k in example_vars if k not in vars_map]
        extra_in_env = [k for k in vars_map if k not in example_vars]

    if is_json:
        app.output(
            {
                "file": env_path,
                "totalVariables": len(vars_map),
                "syntaxErrors": errors,
                "duplicateKeys": duplicates,
                "missingFromExample": missing_from_env,
                "variables": vars_map if unmask else {k: mask_secret(v) for k, v in vars_map.items()},
            },
            format="json",
        )
        return 0

    app.banner("Environment Secret & Config Auditor", f"Inspecting {raw_file}")

    rows: list[list[str]] = []
    for key, val in vars_map.items():
        is_secret = bool(re.search(r"(pass|secret|key|token|auth|pwd|cred|cert|private)", key, re.I))
        display_val = val if unmask else (mask_secret(val) if is_secret else val)
        status = Ansi.yellow("SECRET") if is_secret else Ansi.green("CONFIG")
        rows.append([key, status, display_val])

    app.table(["Variable Name", "Type", "Value"], rows)

    if errors:
        app.println(f"\n{Ansi.bold(Ansi.red('⚠️ Syntax Errors Detected:'))}")
        for err in errors:
            app.println(f"  {Ansi.red('✖')} {err}")

    if duplicates:
        app.println(f"\n{Ansi.bold(Ansi.yellow('⚠️ Duplicate Variables Defined:'))}")
        for dup in duplicates:
            app.println(f"  {Ansi.yellow('!')} {dup}")

    if example_vars is not None:
        missing_line = (
            f"{Ansi.red(f'Missing in .env ({len(missing_from_env)}):')} {', '.join(missing_from_env)}"
            if missing_from_env
            else Ansi.green("✔ All example variables defined in .env")
        )
        extra_line = (
            f"{Ansi.cyan(f'Additional in .env ({len(extra_in_env)}):')} {', '.join(extra_in_env)}"
            if extra_in_env
            else "No extra variables"
        )
        app.panel(
            "Comparison against .env.example",
            "\n".join(
                [
                    f"Total Example Variables: {len(example_vars)}",
                    missing_line,
                    extra_line,
                ]
            ),
        )
    else:
        app.println(f"\n{Ansi.dim(f'ℹ No .env.example found for comparison at {example_path}')}")

    return 0


if __name__ == "__main__":
    raise SystemExit(main())
