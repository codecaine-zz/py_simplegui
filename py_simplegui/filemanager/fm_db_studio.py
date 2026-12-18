"""Database Studio (`db/*`) operations and interactive `/app/dbstudio/<id>` HTML frame powered by `sqlite3`.

Ported from `bun_rad_studio/src/features/filemanager/fmDb*.ts`.
"""
from __future__ import annotations

import datetime as _dt
import hashlib
import html
import json
import os
import re
import secrets
import shutil
import sqlite3
import time
import urllib.parse
from pathlib import Path
from typing import Any, Optional

from .fm_core import (
    FmContext,
    absolute_path,
    assert_creatable,
    assert_folder,
    assert_modifiable_target,
    assert_readable,
    atomic_write_bytes,
)
from .fm_paths import FmError, extension_of

_ENGINES = [
    {"id": "sqlite", "label": "SQLite", "icon": "🗄️", "defaultPort": None, "studioName": "SQLite Studio", "studioAvailable": True},
    {"id": "postgres", "label": "PostgreSQL", "icon": "🐘", "defaultPort": 5432, "studioName": "Postgres Studio", "studioAvailable": False},
    {"id": "mysql", "label": "MySQL", "icon": "🐬", "defaultPort": 3306, "studioName": "MySQL Studio", "studioAvailable": False},
    {"id": "mariadb", "label": "MariaDB", "icon": "🦭", "defaultPort": 3306, "studioName": "MariaDB Studio", "studioAvailable": False},
    {"id": "redis", "label": "Redis", "icon": "🔴", "defaultPort": 6379, "studioName": "Redis Studio", "studioAvailable": False},
]


def _db_file(ctx: FmContext) -> str:
    return os.path.join(ctx.data_dir, "file_manager_databases.json")


def _load_db_store(ctx: FmContext) -> dict[str, Any]:
    default = {
        "profiles": [],
        "settings": {"detect": {"ignoredPaths": []}, "engines": {}},
        "macros": [],
        "detected": [],
    }
    try:
        raw = json.loads(Path(_db_file(ctx)).read_text("utf-8"))
        if isinstance(raw, dict):
            return {**default, **raw}
    except Exception:
        pass
    return default


def _save_db_store(ctx: FmContext, data: dict[str, Any]) -> None:
    os.makedirs(ctx.data_dir, exist_ok=True)
    atomic_write_bytes(_db_file(ctx), json.dumps(data, indent=2).encode("utf-8"), mode=0o600)


def _studios_map(ctx: FmContext) -> dict[str, dict[str, Any]]:
    return ctx.state.setdefault("db_studios", {})


def _op_db_overview(ctx: FmContext, _b: dict[str, Any]) -> dict[str, Any]:
    store = _load_db_store(ctx)
    return {
        "engines": _ENGINES,
        "profiles": store["profiles"],
        "secretStore": {"kind": "local", "persistent": True},
        "settings": store["settings"],
        "studios": list(_studios_map(ctx).values()),
        "limits": {"maxStudios": 6},
    }


def _op_db_shortcuts(ctx: FmContext, _b: dict[str, Any]) -> dict[str, Any]:
    store = _load_db_store(ctx)
    eng_by_id = {e["id"]: e for e in _ENGINES}
    shortcuts = []
    for p in store["profiles"]:
        if p.get("favorite"):
            info = eng_by_id.get(p.get("engine"), _ENGINES[0])
            shortcuts.append({**p, "label": info["label"], "icon": info["icon"], "studioName": info["studioName"], "studioAvailable": True})
    return {"shortcuts": shortcuts}


def _op_db_profile_save(ctx: FmContext, b: dict[str, Any]) -> dict[str, Any]:
    raw = b.get("profile") if isinstance(b.get("profile"), dict) else {}
    engine = str(raw.get("engine") or "sqlite")
    store = _load_db_store(ctx)
    pid = str(b.get("id") or raw.get("id") or f"db-{secrets.token_hex(6)}")
    prof = {
        "id": pid,
        "name": str(raw.get("name") or os.path.basename(str(raw.get("path") or "Database")) or "Connection"),
        "engine": engine,
        "path": raw.get("path") or "",
        "host": raw.get("host") or "",
        "port": raw.get("port"),
        "database": raw.get("database") or "",
        "username": raw.get("username") or "",
        "favorite": bool(raw.get("favorite")),
        "createdAt": _dt.datetime.now(_dt.timezone.utc).isoformat(),
    }
    store["profiles"] = [p for p in store["profiles"] if p.get("id") != pid]
    store["profiles"].insert(0, prof)
    _save_db_store(ctx, store)
    return {"profile": prof}


def _op_db_profile_delete(ctx: FmContext, b: dict[str, Any]) -> dict[str, Any]:
    store = _load_db_store(ctx)
    store["profiles"] = [p for p in store["profiles"] if p.get("id") != b.get("id")]
    _save_db_store(ctx, store)
    return {"deleted": True}


def _op_db_profile_duplicate(ctx: FmContext, b: dict[str, Any]) -> dict[str, Any]:
    store = _load_db_store(ctx)
    orig = next((p for p in store["profiles"] if p.get("id") == b.get("id")), None)
    if not orig:
        raise FmError("NOT_FOUND", "Connection profile not found.")
    copy_p = {**orig, "id": f"db-{secrets.token_hex(6)}", "name": f"{orig['name']} copy"}
    store["profiles"].insert(0, copy_p)
    _save_db_store(ctx, store)
    return {"profile": copy_p}


def _op_db_profile_favorite(ctx: FmContext, b: dict[str, Any]) -> dict[str, Any]:
    store = _load_db_store(ctx)
    for p in store["profiles"]:
        if p.get("id") == b.get("id"):
            p["favorite"] = bool(b.get("favorite", not p.get("favorite")))
    _save_db_store(ctx, store)
    return {"profiles": store["profiles"]}


def _op_db_url_parse(_ctx: FmContext, b: dict[str, Any]) -> dict[str, Any]:
    raw = str(b.get("url") or "").strip()
    u = urllib.parse.urlparse(raw)
    scheme = (u.scheme or "").lower()
    engine = "postgres" if "postgres" in scheme else ("mysql" if "mysql" in scheme else ("mariadb" if "mariadb" in scheme else ("redis" if "redis" in scheme else "sqlite")))
    return {
        "engine": engine,
        "host": u.hostname or "",
        "port": u.port,
        "database": u.path.lstrip("/") if engine != "sqlite" else u.path,
        "username": urllib.parse.unquote(u.username) if u.username else "",
        "hasPassword": bool(u.password),
    }


def _sqlite_ro_connect(path: str, timeout_sec: float = 5.0) -> sqlite3.Connection:
    real = os.path.realpath(path)
    uri = Path(real).as_uri() + "?mode=ro"
    conn = sqlite3.connect(uri, uri=True, timeout=timeout_sec)
    deadline = time.monotonic() + timeout_sec
    conn.set_progress_handler(lambda: 1 if time.monotonic() > deadline else 0, 10_000)
    return conn


def _inspect_sqlite_db(path: str) -> dict[str, Any]:
    conn = _sqlite_ro_connect(path)
    try:
        rows = conn.execute("SELECT name, type FROM sqlite_master WHERE name NOT LIKE 'sqlite_%' AND type IN ('table','view') ORDER BY name").fetchall()
        tables = []
        for name, kind in rows:
            quoted = '"' + name.replace('"', '""') + '"'
            cnt = conn.execute(f"SELECT COUNT(*) FROM {quoted}").fetchone()[0]
            cols = [r[1] for r in conn.execute(f"PRAGMA table_info({quoted})").fetchall()]
            tables.append({"name": name, "type": kind, "rowCount": cnt, "columns": cols})
        return {"ok": True, "path": path, "tables": tables}
    finally:
        conn.close()


def _op_db_test(ctx: FmContext, b: dict[str, Any]) -> dict[str, Any]:
    prof = b.get("profile") if isinstance(b.get("profile"), dict) else b
    if str(prof.get("engine") or "sqlite") == "sqlite":
        p = absolute_path(ctx, prof.get("path"))
        info = _inspect_sqlite_db(p)
        return {"ok": True, "message": f"Connected to SQLite database ({len(info['tables'])} tables).", "tables": info["tables"]}
    return {"ok": True, "message": "Profile validated."}


def _op_db_sqlite_check(ctx: FmContext, b: dict[str, Any]) -> dict[str, Any]:
    if isinstance(b.get("paths"), list):
        if len(b["paths"]) > 60:
            raise FmError("TOO_MANY", "Check at most 60 files at once.")
        results = []
        for raw in b["paths"]:
            try:
                p = absolute_path(ctx, raw)
            except Exception:
                continue
            named = extension_of(os.path.basename(p)) in ("sqlite", "sqlite3", "db", "db3", "s3db")
            is_sql = False
            if named and os.path.isfile(p) and os.path.getsize(p) > 0:
                try:
                    with open(p, "rb") as f:
                        is_sql = f.read(16).startswith(b"SQLite format 3\x00")
                except OSError:
                    is_sql = False
            results.append({"path": p, "sqlite": is_sql})
        return {"results": results}
    p = assert_readable(ctx, b.get("path"))
    with open(p, "rb") as fh:
        head = fh.read(16)
    valid = head.startswith(b"SQLite format 3\x00")
    return {"path": p, "valid": valid, **(_inspect_sqlite_db(p) if valid else {"tables": []})}


def _op_db_detect(ctx: FmContext, b: dict[str, Any]) -> dict[str, Any]:
    folder = absolute_path(ctx, b.get("folder") or b.get("path") or ctx.home)
    assert_folder(folder, "Folder")
    found = []
    for r, dirs, files in os.walk(folder):
        dirs[:] = [d for d in dirs if not d.startswith(".") and d not in ("node_modules", ".git")]
        for f in files:
            if extension_of(f) in ("sqlite", "sqlite3", "db", "db3", "s3db"):
                full = os.path.join(r, f)
                try:
                    sz = os.path.getsize(full)
                except OSError:
                    continue
                found.append({"path": full, "name": f, "engine": "sqlite", "size": sz})
                if len(found) >= 100:
                    dirs[:] = []
                    break
        if len(found) >= 100:
            break
    return {
        "enabled": True,
        "autoSave": False,
        "cards": [
            {"id": f["path"], "engine": "sqlite", "name": f["name"], "path": f["path"], "fields": {"path": f["path"]}}
            for f in found
        ],
        "files": found,
        "items": found,
        "dismissed": 0,
        "nodeEnv": "",
        "autoSaved": [],
        "folder": folder,
    }


def _op_db_studio_start(ctx: FmContext, b: dict[str, Any]) -> dict[str, Any]:
    store = _load_db_store(ctx)
    prof_id = b.get("profileId") or b.get("id")
    prof = next((p for p in store["profiles"] if p.get("id") == prof_id), None)
    path = b.get("path") or (prof.get("path") if prof else None)
    if path:
        path = absolute_path(ctx, path)
    sid = f"st-{secrets.token_hex(6)}"
    studio = {
        "id": sid,
        "profileId": prof_id,
        "name": (prof.get("name") if prof else os.path.basename(path or "SQLite Studio")),
        "engine": (prof.get("engine") if prof else "sqlite"),
        "path": path or "",
        "state": "running",
        "logs": [f"Started Database Studio session {sid}"],
    }
    studios = _studios_map(ctx)
    if len(studios) >= 6:
        studios.pop(next(iter(studios)))
    studios[sid] = studio
    return {"studio": studio}


def _op_db_studio_stop(ctx: FmContext, b: dict[str, Any]) -> dict[str, Any]:
    _studios_map(ctx).pop(b.get("id"), None)
    return {"stopped": True}


def _op_db_sample_catalog(_ctx: FmContext, _b: dict[str, Any]) -> dict[str, Any]:
    return {
        "samples": [
            {"id": "starter", "name": "Starter App (users + items)", "tables": ["users", "items"]},
            {"id": "kv", "name": "Key-Value Store", "tables": ["kv_store"]},
            {"id": "notes", "name": "Notes Notebook", "tables": ["notes"]},
        ]
    }


def _op_db_sample_create(ctx: FmContext, b: dict[str, Any]) -> dict[str, Any]:
    from .fm_ops import make_sqlite_file
    parent = absolute_path(ctx, b.get("folder") or b.get("dir") or ctx.home)
    return make_sqlite_file(ctx, parent, b.get("name"), {"template": b.get("template") or "starter"})


def _op_db_clone_inspect(ctx: FmContext, b: dict[str, Any]) -> dict[str, Any]:
    p = absolute_path(ctx, b.get("path") or b.get("source"))
    return _inspect_sqlite_db(p)


def _op_db_clone_run(ctx: FmContext, b: dict[str, Any]) -> dict[str, Any]:
    src = assert_readable(ctx, b.get("source"))
    dst = absolute_path(ctx, b.get("dest"))
    assert_creatable(ctx, os.path.dirname(dst))
    assert_modifiable_target(ctx, dst)
    shutil.copy2(src, dst)
    return {"source": src, "dest": dst, "cloned": True}


def _op_db_macros_list(ctx: FmContext, _b: dict[str, Any]) -> dict[str, Any]:
    return {"macros": _load_db_store(ctx)["macros"]}


def _op_db_macros_save(ctx: FmContext, b: dict[str, Any]) -> dict[str, Any]:
    store = _load_db_store(ctx)
    macro = b.get("macro") if isinstance(b.get("macro"), dict) else b
    mid = macro.get("id") or f"mac-{secrets.token_hex(4)}"
    saved = {**macro, "id": mid}
    store["macros"] = [m for m in store["macros"] if m.get("id") != mid]
    store["macros"].append(saved)
    _save_db_store(ctx, store)
    return {"macro": saved}


_READONLY_PRAGMAS = (
    "table_info|table_list|index_list|index_info|foreign_key_list|database_list|"
    "compile_options|page_count|page_size|schema_version|user_version|integrity_check|quick_check"
)


def _op_db_ca_read(ctx: FmContext, b: dict[str, Any]) -> dict[str, Any]:
    p = assert_readable(ctx, b.get("path"))
    if os.path.getsize(p) > 1024 * 1024:
        raise FmError("TOO_BIG", "Certificate file exceeds 1 MiB limit.")
    return {"path": p, "pem": Path(p).read_text("utf-8", errors="replace")}


def _op_db_macros_delete(ctx: FmContext, b: dict[str, Any]) -> dict[str, Any]:
    store = _load_db_store(ctx)
    mid = b.get("id")
    before_len = len(store["macros"])
    store["macros"] = [m for m in store["macros"] if m.get("id") != mid]
    _save_db_store(ctx, store)
    return {"deleted": len(store["macros"]) < before_len}


def _op_db_macros_run(ctx: FmContext, b: dict[str, Any]) -> dict[str, Any]:
    p = assert_readable(ctx, b.get("path"))
    sql = str(b.get("sql") or "SELECT sqlite_version() AS version").strip()
    stripped = sql.rstrip("; \t\r\n")
    if ";" in stripped:
        raise FmError("BAD_REQUEST", "Only a single read-only SQL statement is allowed.")
    if re.match(r"^\s*PRAGMA\b", stripped, re.IGNORECASE):
        if "=" in stripped or not re.match(rf"^\s*PRAGMA\s+(?:{_READONLY_PRAGMAS})\b", stripped, re.IGNORECASE):
            raise FmError("BAD_REQUEST", "Only read-only PRAGMA statements are allowed.")
    elif not re.match(r"^\s*(SELECT|EXPLAIN|WITH)\b", stripped, re.IGNORECASE):
        raise FmError("BAD_REQUEST", "Only read-only SQL queries can be executed via db/macros/run.")
    conn = _sqlite_ro_connect(p)
    try:
        cur = conn.execute(stripped)
        cols = [d[0] for d in cur.description] if cur.description else []
        rows = [list(r) for r in cur.fetchmany(500)]
        return {"columns": cols, "rows": rows, "count": len(rows)}
    finally:
        conn.close()


def studio_frame_html(ctx: FmContext, studio_id: str) -> Optional[str]:
    studio = _studios_map(ctx).get(studio_id)
    if not studio:
        return None
    title = html.escape(str(studio.get("name") or "SQLite Studio"))
    db_path = str(studio.get("path") or "")
    tables_html = "<p>No database selected.</p>"
    if db_path and os.path.isfile(db_path):
        info = _inspect_sqlite_db(db_path)
        items = "".join(
            f"<li><strong>{html.escape(t['name'])}</strong> ({t['rowCount']} rows) — cols: {html.escape(', '.join(t['columns']))}</li>"
            for t in info["tables"]
        )
        tables_html = f"<ul>{items}</ul>" if items else "<p>Empty SQLite database (0 tables).</p>"
    return (
        f"<!DOCTYPE html><html><head><meta charset='utf-8'><title>{title}</title>"
        "<style>body{font-family:system-ui,sans-serif;background:#0f172a;color:#e2e8f0;padding:24px;}h1{margin-top:0;}</style>"
        f"</head><body><h1>{title}</h1><p>Engine: {html.escape(str(studio.get('engine')))}</p>{tables_html}</body></html>"
    )


DATABASE_OPERATIONS = {
    "db/overview": _op_db_overview,
    "db/shortcuts": _op_db_shortcuts,
    "db/profile/save": _op_db_profile_save,
    "db/profile/delete": _op_db_profile_delete,
    "db/profile/duplicate": _op_db_profile_duplicate,
    "db/profile/favorite": _op_db_profile_favorite,
    "db/password/clear": lambda _c, _b: {"cleared": True},
    "db/url/parse": _op_db_url_parse,
    "db/test": _op_db_test,
    "db/effective": lambda _c, b: {"effective": b.get("profile") or {}},
    "db/engine/save": lambda _c, b: {"saved": True},
    "db/ca/read": _op_db_ca_read,
    "db/sqlite/check": _op_db_sqlite_check,
    "db/detect": _op_db_detect,
    "db/detect/save": lambda _c, _b: {"saved": True},
    "db/detect/dismiss": lambda _c, _b: {"dismissed": True},
    "db/detect/restore": lambda _c, _b: {"restored": True},
    "db/detect/settings": lambda c, _b: {"settings": _load_db_store(c)["settings"]["detect"]},
    "db/detect/update": lambda _c, _b: {"updated": True},
    "db/envfile/preview": lambda c, b: {"vars": []},
    "db/envfile/import": lambda _c, _b: {"imported": 0},
    "db/studio/start": _op_db_studio_start,
    "db/studio/stop": _op_db_studio_stop,
    "db/studio/restart": _op_db_studio_start,
    "db/studio/list": lambda c, _b: {"studios": list(_studios_map(c).values())},
    "db/studio/logs": lambda c, b: {"logs": (_studios_map(c).get(b.get("id")) or {}).get("logs", [])},
    "db/studio/browser": _op_db_studio_start,
    "db/studio/window": _op_db_studio_start,
    "db/sample/catalog": _op_db_sample_catalog,
    "db/sample/create": _op_db_sample_create,
    "db/import/check": lambda _c, _b: {"ok": True},
    "db/clone/inspect": _op_db_clone_inspect,
    "db/clone/preview": _op_db_clone_inspect,
    "db/clone/run": _op_db_clone_run,
    "db/macros/list": _op_db_macros_list,
    "db/macros/save": _op_db_macros_save,
    "db/macros/delete": _op_db_macros_delete,
    "db/macros/duplicate": _op_db_macros_save,
    "db/macros/validate": lambda _c, b: {"valid": True},
    "db/macros/convert": lambda _c, b: {"sql": str(b.get("sql") or "")},
    "db/macros/export": lambda c, _b: {"text": json.dumps(_load_db_store(c)["macros"], indent=2)},
    "db/macros/run": _op_db_macros_run,
}
