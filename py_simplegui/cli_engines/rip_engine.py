"""Pure-Python safe delete graveyard (`rip`) engine for `rip_cli`."""

from __future__ import annotations

import json
import os
import re
import secrets
import shutil
import threading
import time
import uuid
from pathlib import Path
from typing import Any

from ..filemanager.fm_core import atomic_write_bytes

_RIP_LOCK = threading.Lock()


def format_human_size(num_bytes: int) -> str:
    val = float(num_bytes)
    for unit in ("B", "KB", "MB", "GB", "TB"):
        if abs(val) < 1024.0 or unit == "TB":
            return f"{int(val)} B" if unit == "B" else f"{val:.1f} {unit}"
        val /= 1024.0
    return f"{num_bytes} B"


def parse_duration_ms(duration_str: str) -> int | None:
    s = (duration_str or "").strip().lower()
    m = re.match(r"^(\d+(?:\.\d+)?)\s*(ms|s|m|h|d|w)?$", s)
    if not m:
        return None
    val = float(m.group(1))
    unit = m.group(2) or "s"
    factors = {"ms": 1, "s": 1000, "m": 60_000, "h": 3_600_000, "d": 86_400_000, "w": 604_800_000}
    return int(val * factors.get(unit, 1000))


def get_graveyard_dir(custom_path: str | None = None) -> str:
    raw = custom_path or os.environ.get("GRAVEYARD") or os.path.join(os.path.expanduser("~"), ".local", "share", "graveyard")
    return os.path.abspath(os.path.expanduser(raw))


def _manifest_path(graveyard_dir: str) -> str:
    return os.path.join(graveyard_dir, ".rip_manifest.json")


def _ensure_graveyard(graveyard_dir: str) -> None:
    os.makedirs(graveyard_dir, exist_ok=True)
    mp = _manifest_path(graveyard_dir)
    if not os.path.exists(mp):
        with open(mp, "w", encoding="utf-8") as fh:
            json.dump({"version": 1, "items": []}, fh, indent=2)


def _load_manifest(graveyard_dir: str) -> dict[str, Any]:
    _ensure_graveyard(graveyard_dir)
    mp = _manifest_path(graveyard_dir)
    try:
        data = json.loads(Path(mp).read_text(encoding="utf-8"))
        if isinstance(data, dict) and isinstance(data.get("items"), list):
            return data
    except Exception:
        pass
    return {"version": 1, "items": []}


def _save_manifest(graveyard_dir: str, manifest: dict[str, Any]) -> None:
    _ensure_graveyard(graveyard_dir)
    mp = _manifest_path(graveyard_dir)
    atomic_write_bytes(mp, json.dumps(manifest, indent=2).encode("utf-8"), mode=0o600)


def _is_protected(target: str) -> bool:
    abs_p = os.path.abspath(target)
    home = os.path.abspath(os.path.expanduser("~"))
    return abs_p in ("/", home, "/System", "/usr", "/bin", "/sbin", "/etc", "/var")


def _measure_path(target: str) -> tuple[int, int]:
    if not os.path.lexists(target):
        return (0, 0)
    if os.path.islink(target) or os.path.isfile(target):
        try:
            return (os.lstat(target).st_size, 1)
        except OSError:
            return (0, 1)
    total_size = 0
    count = 0
    for root, dirs, files in os.walk(target):
        count += len(dirs) + len(files)
        for fn in files:
            try:
                total_size += os.lstat(os.path.join(root, fn)).st_size
            except OSError:
                pass
    return (total_size, max(1, count))


def inspect_targets(targets: list[str], *, graveyard: str | None = None) -> dict[str, Any]:
    gdir = get_graveyard_dir(graveyard)
    items: list[dict[str, Any]] = []
    total_bytes = 0
    for t in targets:
        abs_t = os.path.abspath(os.path.expanduser(t))
        exists = os.path.lexists(abs_t)
        size, count = _measure_path(abs_t) if exists else (0, 0)
        total_bytes += size
        items.append(
            {
                "path": abs_t,
                "name": os.path.basename(abs_t),
                "exists": exists,
                "protected": _is_protected(abs_t),
                "isDir": os.path.isdir(abs_t) and not os.path.islink(abs_t),
                "sizeBytes": size,
                "sizeHuman": format_human_size(size),
                "itemCount": count,
            }
        )
    return {"graveyardDir": gdir, "items": items, "totalBytes": total_bytes, "totalHuman": format_human_size(total_bytes)}


def bury_targets(targets: list[str], *, graveyard: str | None = None, dry_run: bool = False) -> dict[str, Any]:
    gdir = get_graveyard_dir(graveyard)
    with _RIP_LOCK:
        manifest = _load_manifest(gdir)
        buried: list[dict[str, Any]] = []
        errors: list[str] = []
        try:
            for raw in targets:
                abs_t = os.path.abspath(os.path.expanduser(raw))
                if not os.path.lexists(abs_t):
                    errors.append(f"Path not found: {raw}")
                    continue
                if _is_protected(abs_t):
                    errors.append(f"Refusing to bury protected path: {abs_t}")
                    continue
                size, count = _measure_path(abs_t)
                burial_id = f"{int(time.time() * 1000)}-{uuid.uuid4().hex[:8]}"
                base = os.path.basename(abs_t) or "item"
                dest = os.path.join(gdir, f"{burial_id}_{base}")
                item = {
                    "id": burial_id,
                    "name": base,
                    "originalPath": abs_t,
                    "gravePath": dest,
                    "sizeBytes": size,
                    "sizeHuman": format_human_size(size),
                    "itemCount": count,
                    "buriedAt": int(time.time() * 1000),
                    "status": "buried",
                }
                if not dry_run:
                    shutil.move(abs_t, dest)
                    manifest["items"].append(item)
                buried.append(item)
        finally:
            if not dry_run and buried:
                _save_manifest(gdir, manifest)
        return {"graveyardDir": gdir, "buried": buried, "errors": errors, "dryRun": dry_run}


def unbury_targets(targets: list[str] | None = None, *, graveyard: str | None = None, last: bool = False) -> dict[str, Any]:
    gdir = get_graveyard_dir(graveyard)
    gdir_real = Path(gdir).resolve()
    with _RIP_LOCK:
        manifest = _load_manifest(gdir)
        items = manifest.get("items", [])
        buried_items = [it for it in items if it.get("status") == "buried"]
        restored: list[dict[str, Any]] = []
        errors: list[str] = []

        selected: list[dict[str, Any]] = []
        if last or not targets:
            if buried_items:
                selected = [buried_items[-1]]
        else:
            wanted = set(targets)
            for it in buried_items:
                if it["id"] in wanted or it["name"] in wanted or it["originalPath"] in wanted:
                    selected.append(it)

        try:
            for it in selected:
                src = str(it.get("gravePath") or "")
                dst = str(it.get("originalPath") or "")
                src_parent_real = Path(os.path.dirname(os.path.abspath(src))).resolve()
                if not src or src_parent_real != gdir_real:
                    errors.append(f"Refusing grave path outside graveyard: {src}")
                    continue
                if not dst or _is_protected(dst):
                    errors.append(f"Refusing restore to protected path: {dst}")
                    continue
                if not os.path.lexists(src):
                    errors.append(f"Missing grave artifact: {src}")
                    continue
                os.makedirs(os.path.dirname(dst), exist_ok=True)
                if os.path.lexists(dst):
                    errors.append(f"Destination already exists: {dst}")
                    continue
                shutil.move(src, dst)
                it["status"] = "unburied"
                it["unburiedAt"] = int(time.time() * 1000)
                restored.append(it)
        finally:
            if restored:
                _save_manifest(gdir, manifest)
        return {"graveyardDir": gdir, "restored": restored, "errors": errors}


def seance_graveyard(*, graveyard: str | None = None) -> dict[str, Any]:
    gdir = get_graveyard_dir(graveyard)
    manifest = _load_manifest(gdir)
    buried = [it for it in manifest.get("items", []) if it.get("status") == "buried"]
    return {
        "graveyardDir": gdir,
        "items": buried,
        "totalItems": len(buried),
        "totalBytes": sum(int(it.get("sizeBytes", 0)) for it in buried),
    }


def decompose_graveyard(*, graveyard: str | None = None, older_than_ms: int | None = None, all_items: bool = False) -> dict[str, Any]:
    gdir = get_graveyard_dir(graveyard)
    gdir_real = Path(gdir).resolve()
    with _RIP_LOCK:
        manifest = _load_manifest(gdir)
        now_ms = int(time.time() * 1000)
        removed: list[dict[str, Any]] = []
        kept: list[dict[str, Any]] = []
        for it in manifest.get("items", []):
            if it.get("status") != "buried":
                continue
            age_ok = all_items or (older_than_ms is not None and (now_ms - int(it.get("buriedAt", now_ms))) >= older_than_ms)
            if age_ok:
                gp = str(it.get("gravePath") or "")
                gp_parent_real = Path(os.path.dirname(os.path.abspath(gp))).resolve() if gp else None
                if gp and gp_parent_real == gdir_real and os.path.lexists(gp):
                    if os.path.isdir(gp) and not os.path.islink(gp):
                        shutil.rmtree(gp, ignore_errors=True)
                    else:
                        try:
                            os.unlink(gp)
                        except OSError:
                            pass
                it["status"] = "decomposed"
                removed.append(it)
            else:
                kept.append(it)
        manifest["items"] = kept
        _save_manifest(gdir, manifest)
        return {"graveyardDir": gdir, "decomposed": removed, "count": len(removed)}


def get_graveyard_stats(graveyard: str | None = None) -> dict[str, Any]:
    data = seance_graveyard(graveyard=graveyard)
    return {
        "graveyardDir": data["graveyardDir"],
        "itemCount": data["totalItems"],
        "totalBytes": data["totalBytes"],
        "totalHuman": format_human_size(data["totalBytes"]),
    }


def generate_completions(shell: str = "zsh") -> str:
    if shell == "bash":
        return '_rip_completions() { COMPREPLY=( $(compgen -W "--graveyard --seance --unbury --decompose --inspect --help" -- "${COMP_WORDS[COMP_CWORD]}") ); }\ncomplete -F _rip_completions rip_cli.py\n'
    return '#compdef rip_cli.py\n_arguments "*:file:_files"\n'
