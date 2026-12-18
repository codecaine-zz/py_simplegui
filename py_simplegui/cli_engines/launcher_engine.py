"""Application launcher & discovery engine (`launcher_cli`, `codecaine_suite_cli`)."""

from __future__ import annotations

import json
import os
import subprocess
import sys
from dataclasses import dataclass, field
from pathlib import Path
from typing import Any


@dataclass
class DetectedApp:
    id: str
    name: str
    path: str
    source: str  # "rad_studio" | "cli_tool" | "rad_demo"
    category: str = "Utility"
    description: str = ""
    favorite: bool = False
    extra: dict[str, Any] = field(default_factory=dict)


def _favorites_file() -> Path:
    base = Path.home() / ".py_simplegui"
    base.mkdir(parents=True, exist_ok=True)
    return base / "launcher_favorites.json"


def _load_favorites() -> set[str]:
    fp = _favorites_file()
    if fp.exists():
        try:
            data = json.loads(fp.read_text(encoding="utf-8"))
            if isinstance(data, list):
                return set(str(x) for x in data)
        except Exception:
            pass
    return set()


def toggle_favorite(app_id: str) -> bool:
    favs = _load_favorites()
    if app_id in favs:
        favs.remove(app_id)
        is_fav = False
    else:
        favs.add(app_id)
        is_fav = True
    from ..filemanager.fm_core import atomic_write_bytes

    atomic_write_bytes(str(_favorites_file()), json.dumps(sorted(favs), indent=2).encode("utf-8"), mode=0o600)
    return is_fav


def _resolve_root(root_override: str | None = None) -> Path:
    if root_override:
        return Path(root_override).resolve()
    here = Path(__file__).resolve().parent.parent.parent
    if (here / "pyproject.toml").exists():
        return here
    return Path.cwd().resolve()


def scan_all_applications(root_override: str | None = None) -> dict[str, Any]:
    root = _resolve_root(root_override)
    favs = _load_favorites()
    apps: list[DetectedApp] = []

    mapping = [
        ("applications", "rad_studio", "Desktop Studio"),
        ("cli_apps", "cli_tool", "CLI Utility"),
        ("demos", "rad_demo", "Demo Showcase"),
    ]
    for folder, source, cat in mapping:
        d = root / folder
        if not d.is_dir():
            continue
        for p in sorted(d.glob("*.py")):
            if p.name.startswith("_"):
                continue
            stem = p.stem
            app_id = f"{source}:{stem}"
            title = stem.replace("_", " ").title()
            apps.append(
                DetectedApp(
                    id=app_id,
                    name=title,
                    path=str(p),
                    source=source,
                    category=cat,
                    description=f"{cat}: {p.name}",
                    favorite=app_id in favs or stem in favs,
                )
            )
    return {"root": str(root), "apps": apps}


def launch_application(app_or_path: DetectedApp | str, args: list[str] | None = None) -> dict[str, Any]:
    target = app_or_path.path if isinstance(app_or_path, DetectedApp) else str(app_or_path)
    p = Path(target)
    if not p.is_file():
        return {"ok": False, "error": f"Application not found: {target}"}
    safe_args = [str(a) for a in (args or []) if "\0" not in str(a)]
    cmd = [sys.executable, str(p), *safe_args]
    proc = subprocess.Popen(cmd, stdin=subprocess.DEVNULL, start_new_session=True)
    return {"ok": True, "pid": proc.pid, "path": str(p)}
