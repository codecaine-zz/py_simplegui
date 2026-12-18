#!/usr/bin/env python3
"""Namespaced Redis Explorer & Multi-Tenant Manager CLI."""

from __future__ import annotations

import datetime
import json
import sys
from pathlib import Path

_ROOT = str(Path(__file__).resolve().parent.parent)
if _ROOT not in sys.path:
    sys.path.insert(0, _ROOT)

from py_simplegui.simplecli import AlertKind, Ansi, NamespacedRedis, SimpleCLI


def main(argv: list[str] | None = None) -> int:
    app = SimpleCLI.newApp("redis_cli", "1.0.0").setDescription(
        "Zero-dependency Namespaced Redis Explorer & Multi-Tenant Manager"
    )
    app.addFlagString("namespace", "n", "default", "Target application or tenant namespace")
    app.addFlagString("url", "u", "redis://localhost:6379", "Redis connection URL")
    app.addFlagString("get", "g", "", "Get value for key within namespace")
    app.addFlagString("set", "s", "", "Set value for key within namespace (used with --val)")
    app.addFlagString("val", "v", "", "Value payload to set")
    app.addFlagString("del", "d", "", "Delete key within namespace")
    app.addFlagBool("keys", "k", False, "List all keys in the target namespace")
    app.addFlagBool("flush", "f", False, "Safely flush only the target namespace")
    app.addFlagBool("json", "j", False, "Output results as JSON")

    if not app.parseCli(argv):
        return 0

    namespace = app.getFlagString("namespace")
    url = app.getFlagString("url")
    r = NamespacedRedis(namespace=namespace, url=url)

    try:
        ping = r.ping()
        if ping != "PONG" and not ping.startswith("PONG"):
            raise RuntimeError(f"Unexpected ping response: {ping}")
    except Exception as exc:
        app.alert(
            AlertKind.CAUTION,
            "Connection Failed",
            f"Could not connect to Redis at {url}: {exc}",
        )
        return 1

    get_key = app.getFlagString("get")
    set_key = app.getFlagString("set")
    del_key = app.getFlagString("del")
    list_keys = app.getFlagBool("keys")
    do_flush = app.getFlagBool("flush")
    as_json = app.getFlagBool("json")

    if get_key:
        val = r.get(get_key)
        ttl = r.ttl(get_key)
        if as_json:
            app.output({"namespace": namespace, "key": get_key, "value": val, "ttl": ttl}, format="json")
        else:
            app.banner(f"Redis [{namespace}]", f"Key: {get_key}")
            app.println(f"  Value : {Ansi.green(val) if val is not None else Ansi.dim('(nil)')}")
            ttl_desc = (
                f"{ttl}s"
                if ttl >= 0
                else "No expiration (persist)"
                if ttl == -1
                else "Key does not exist"
            )
            app.println(f"  TTL   : {ttl_desc}")
        return 0

    if set_key:
        val = app.getFlagString("val")
        r.set(set_key, val)
        if as_json:
            app.output({"status": "OK", "namespace": namespace, "key": set_key, "value": val}, format="json")
        else:
            app.alert(
                AlertKind.SUCCESS,
                "Key Set",
                f'Successfully set key "{set_key}" in namespace "{namespace}"',
            )
        return 0

    if del_key:
        count = r.delete(del_key)
        if as_json:
            app.output({"deleted": count > 0, "namespace": namespace, "key": del_key}, format="json")
        else:
            if count > 0:
                app.alert(
                    AlertKind.SUCCESS,
                    "Key Deleted",
                    f'Deleted "{del_key}" from namespace "{namespace}"',
                )
            else:
                app.alert(
                    AlertKind.WARNING,
                    "Key Not Found",
                    f'Key "{del_key}" not found in namespace "{namespace}"',
                )
        return 0

    if do_flush:
        count = r.flushNamespace()
        if as_json:
            app.output({"flushed": True, "namespace": namespace, "keysDeleted": count}, format="json")
        else:
            app.alert(
                AlertKind.SUCCESS,
                "Namespace Flushed",
                f'Deleted {count} keys belonging exclusively to namespace "{namespace}"',
            )
        return 0

    if list_keys:
        keys = r.keys("*")
        if as_json:
            app.output({"namespace": namespace, "totalKeys": len(keys), "keys": keys}, format="json")
        else:
            app.banner(f'Namespaced Keys for "{namespace}"', f"Total: {len(keys)} keys")
            if not keys:
                app.println(Ansi.dim("  (no keys found in this namespace)"))
            else:
                for k in keys:
                    app.println(f"  • {Ansi.cyan(k)} {Ansi.dim(f'(full: {r.key(k)})')}")
        return 0

    app.banner(
        "Namespaced Redis Explorer",
        f"Namespace: {Ansi.cyan(namespace)} | Server: {Ansi.dim(url)}",
    )

    keys = r.keys("*")
    app.println(f'Found {Ansi.bold(str(len(keys)))} keys in namespace "{namespace}".\n')

    if not keys:
        create_sample = app.confirm(
            "Namespace is currently empty. Would you like to seed sample keys?",
            True,
        )
        if create_sample:
            now_iso = datetime.datetime.now(datetime.timezone.utc).isoformat()
            r.set("session:admin", json.dumps({"user": "admin", "loginTime": now_iso}), ex=3600)
            r.set("config:rate_limit", "1000")
            r.set("meta", json.dumps({"version": "1.0.0", "env": "production"}))
            app.println(
                f'\n{Ansi.green("✔")} Seeded sample keys in namespace "{namespace}". Rerun redis_cli to inspect.'
            )
        return 0

    rows: list[list[str]] = []
    for k in keys[:20]:
        val = r.get(k)
        ttl = r.ttl(k)
        if val:
            preview = f"{val[:40]}..." if len(val) > 40 else val
        else:
            preview = "(complex/hash)"
        ttl_str = f"{ttl}s" if ttl > 0 else "persist" if ttl == -1 else "-"
        rows.append([k, preview, ttl_str])

    app.table(["Key (Unprefixed)", "Value Preview", "TTL"], rows)

    if len(keys) > 20:
        app.println(Ansi.dim(f"  ... and {len(keys) - 20} more keys."))

    if not sys.stdin.isatty():
        return 0

    actions = [
        "View specific key details",
        "Add / update key",
        "Flush this namespace",
        "Exit",
    ]
    action_idx = app.select("Select an action:", actions, 3)

    if action_idx == 0:
        chosen_key = app.fuzzySelect("Select key to inspect:", keys)
        if chosen_key:
            raw_val = r.get(chosen_key)
            ttl = r.ttl(chosen_key)
            body_val = (
                app.jsonHighlight(raw_val)
                if raw_val and (raw_val.startswith("{") or raw_val.startswith("["))
                else (raw_val or "(nil)")
            )
            app.panel(
                f"Key: {chosen_key} (Full: {r.key(chosen_key)})",
                "\n".join(
                    [
                        f"TTL: {f'{ttl} seconds' if ttl >= 0 else 'Persistent'}",
                        "Value:",
                        body_val,
                    ]
                ),
            )
    elif action_idx == 1:
        k = app.prompt("Key name:")
        v = app.prompt("Value:")
        if k and v:
            r.set(k, v)
            app.println(f'{Ansi.green("✔")} Saved key "{k}" in namespace "{namespace}"')
    elif action_idx == 2:
        confirmed = app.confirm(
            f'Are you sure you want to delete ALL keys in "{namespace}"?',
            False,
        )
        if confirmed:
            deleted = r.flushNamespace()
            app.println(f'{Ansi.green("✔")} Deleted {deleted} keys from namespace "{namespace}".')

    return 0


if __name__ == "__main__":
    raise SystemExit(main())
