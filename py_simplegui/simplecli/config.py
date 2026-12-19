"""Zero-dependency persistent JSON configuration & dot-path key-value store."""

from __future__ import annotations

import json
import os
import platform
import re
import secrets
from pathlib import Path
from typing import Any

_UNSAFE_KEYS = frozenset({"__proto__", "constructor", "prototype", "__class__", "__dict__", "__globals__"})
_MISSING = object()


class ConfigStore:
    """Persistent JSON configuration and dot-path key-value store."""

    def __init__(self, app_name: str = "simplecli", custom_path: str | Path | None = None) -> None:
        self.app_name = re.sub(r"[^a-zA-Z0-9_-]", "_", str(app_name or "simplecli")).lower()
        self.appName = self.app_name
        if custom_path is not None:
            self.config_path = Path(os.path.expanduser(str(custom_path))).resolve()
        else:
            self.config_path = self._resolve_default_config_path(self.app_name)
        self.configPath = str(self.config_path)
        self._data: dict[str, Any] = {}
        self.load()

    @staticmethod
    def _resolve_default_config_path(name: str) -> Path:
        if platform.system().lower() == "windows":
            app_data = os.environ.get("APPDATA") or str(Path.home() / "AppData" / "Roaming")
            return Path(app_data).resolve() / name / "config.json"
        xdg = os.environ.get("XDG_CONFIG_HOME") or str(Path.home() / ".config")
        return Path(xdg).resolve() / name / "config.json"

    @property
    def path(self) -> str:
        return str(self.config_path)

    def load(self) -> dict[str, Any]:
        if not self.config_path.exists():
            self._data = {}
            return self._data
        try:
            parsed = json.loads(self.config_path.read_text(encoding="utf-8"))
            self._data = parsed if isinstance(parsed, dict) else {}
        except Exception:
            self._data = {}
        return self._data

    def save(self) -> None:
        parent = self.config_path.parent
        parent.mkdir(parents=True, exist_ok=True)
        try:
            os.chmod(parent, 0o700)
        except OSError:
            pass
        tmp = parent / f".{self.config_path.name}.{secrets.token_hex(6)}.tmp"
        payload = json.dumps(self._data, indent=2, default=str)
        fd = os.open(str(tmp), os.O_WRONLY | os.O_CREAT | os.O_TRUNC, 0o600)
        try:
            with os.fdopen(fd, "w", encoding="utf-8") as fh:
                fh.write(payload)
            try:
                os.chmod(tmp, 0o600)
            except OSError:
                pass
            os.replace(tmp, self.config_path)
            try:
                os.chmod(self.config_path, 0o600)
            except OSError:
                pass
        except Exception:
            try:
                tmp.unlink(missing_ok=True)
            except OSError:
                pass
            raise

    @staticmethod
    def _is_safe_parts(parts: list[str]) -> bool:
        return bool(parts) and all(p and p not in _UNSAFE_KEYS for p in parts)

    def get(self, key: str, default_val: Any = None) -> Any:
        key_s = str(key)
        if "." in key_s:
            parts = key_s.split(".")
            if not self._is_safe_parts(parts):
                return default_val
            curr: Any = self._data
            for p in parts:
                if not isinstance(curr, dict) or p not in curr:
                    return default_val
                curr = curr[p]
            return curr
        if key_s in _UNSAFE_KEYS:
            return default_val
        return self._data.get(key_s, default_val)

    def set(self, key: str, value: Any) -> "ConfigStore":
        key_s = str(key)
        if "." in key_s:
            parts = key_s.split(".")
            if not self._is_safe_parts(parts):
                return self
            curr: dict[str, Any] = self._data
            for p in parts[:-1]:
                nxt = curr.get(p)
                if not isinstance(nxt, dict):
                    nxt = {}
                    curr[p] = nxt
                curr = nxt
            curr[parts[-1]] = value
        else:
            if not key_s or key_s in _UNSAFE_KEYS:
                return self
            self._data[key_s] = value
        self.save()
        return self

    def has(self, key: str) -> bool:
        return self.get(key, _MISSING) is not _MISSING

    def delete(self, key: str) -> bool:
        key_s = str(key)
        if "." in key_s:
            parts = key_s.split(".")
            if not self._is_safe_parts(parts):
                return False
            curr: Any = self._data
            for p in parts[:-1]:
                if not isinstance(curr, dict) or p not in curr:
                    return False
                curr = curr[p]
            if not isinstance(curr, dict) or parts[-1] not in curr:
                return False
            del curr[parts[-1]]
        else:
            if key_s in _UNSAFE_KEYS or key_s not in self._data:
                return False
            del self._data[key_s]
        self.save()
        return True

    def clear(self) -> "ConfigStore":
        self._data = {}
        if self.config_path.exists():
            try:
                self.config_path.unlink()
            except OSError:
                self.save()
        return self

    def all(self) -> dict[str, Any]:
        return dict(self._data)
