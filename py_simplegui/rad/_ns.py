"""Core namespace hub and dual `snake_case`/`camelCase` module wrapper for `py_simplegui.rad`."""

from __future__ import annotations

import re
from typing import Any, Iterator

_CAMEL_RE_1 = re.compile(r"(.)([A-Z][a-z]+)")
_CAMEL_RE_2 = re.compile(r"([a-z0-9])([A-Z])")


def camel_to_snake(name: str) -> str:
    s1 = _CAMEL_RE_1.sub(r"\1_\2", name)
    return _CAMEL_RE_2.sub(r"\1_\2", s1).lower()


def snake_to_camel(name: str) -> str:
    parts = name.split("_")
    if not parts:
        return name
    return parts[0] + "".join(p.capitalize() for p in parts[1:])


class _RadModule:
    """Wrapper exposing helper functions/classes under both `snake_case` and `camelCase`."""

    def __init__(
        self,
        name: str,
        members: dict[str, Any],
        *,
        category: str = "General",
        description: str = "",
        stdlib_modules: tuple[str, ...] = (),
    ) -> None:
        object.__setattr__(self, "name", name)
        object.__setattr__(self, "category", category)
        object.__setattr__(self, "description", description)
        object.__setattr__(self, "stdlib_modules", tuple(stdlib_modules))
        object.__setattr__(self, "_members", dict(members))

    def list_helpers(self) -> list[str]:
        return sorted(self._members.keys())

    listHelpers = list_helpers

    def __getattr__(self, key: str) -> Any:
        members: dict[str, Any] = object.__getattribute__(self, "_members")
        if key in members:
            return members[key]
        snake = camel_to_snake(key)
        if snake in members:
            return members[snake]
        camel = snake_to_camel(key)
        if camel in members:
            return members[camel]
        raise AttributeError(f"RAD module {self.name!r} has no helper {key!r}")

    def __getitem__(self, key: str) -> Any:
        return getattr(self, key)

    def __dir__(self) -> list[str]:
        base = set(object.__dir__(self))
        base.update(self._members.keys())
        return sorted(base)

    def __repr__(self) -> str:
        return f"<RadModule {self.name!r} ({len(self._members)} helpers)>"


class _RadHub:
    """Unified hub of all `py_simplegui.rad` utility & Python Stdlib Bible helper modules."""

    def __init__(self) -> None:
        object.__setattr__(self, "_modules", {})

    def register(self, mod: _RadModule) -> _RadModule:
        self._modules[mod.name] = mod
        return mod

    def register_alias(self, alias: str, target_name: str) -> _RadModule:
        target = self._modules[target_name]
        self._modules[alias] = target
        return target

    def modules(self) -> list[str]:
        return sorted(self._modules.keys())

    def categories(self) -> list[str]:
        seen: list[str] = []
        for mod in self._modules.values():
            if mod.category not in seen:
                seen.append(mod.category)
        return seen

    def catalog(self) -> list[dict[str, Any]]:
        out: list[dict[str, Any]] = []
        for name in sorted(self._modules.keys()):
            mod = self._modules[name]
            out.append({
                "name": name,
                "category": mod.category,
                "description": mod.description,
                "stdlib_modules": list(mod.stdlib_modules),
                "helper_count": len(mod._members),
            })
        return out

    def search(self, query: str) -> list[dict[str, Any]]:
        q = str(query or "").strip().lower()
        hits: list[dict[str, Any]] = []
        for name in sorted(self._modules.keys()):
            mod = self._modules[name]
            if not q:
                hits.append({"name": name, "category": mod.category, "description": mod.description, "matches": []})
                continue
            matched_helpers = [h for h in mod.list_helpers() if q in h.lower()]
            in_meta = (
                q in name.lower()
                or q in mod.category.lower()
                or q in mod.description.lower()
                or any(q in s.lower() for s in mod.stdlib_modules)
            )
            if in_meta or matched_helpers:
                hits.append({
                    "name": name,
                    "category": mod.category,
                    "description": mod.description,
                    "stdlib_modules": list(mod.stdlib_modules),
                    "matches": matched_helpers[:20],
                })
        return hits

    def __getattr__(self, name: str) -> Any:
        mods: dict[str, _RadModule] = object.__getattribute__(self, "_modules")
        if name in mods:
            return mods[name]
        raise AttributeError(f"rad has no module {name!r}")

    def __getitem__(self, name: str) -> _RadModule:
        mods: dict[str, _RadModule] = object.__getattribute__(self, "_modules")
        if name in mods:
            return mods[name]
        raise KeyError(name)

    def __contains__(self, name: object) -> bool:
        return name in self._modules

    def __iter__(self) -> Iterator[str]:
        return iter(sorted(self._modules.keys()))

    def __len__(self) -> int:
        return len(self._modules)

    def __dir__(self) -> list[str]:
        return sorted(set(object.__dir__(self)) | set(self._modules.keys()))

    def __repr__(self) -> str:
        return f"<RadHub ({len(self._modules)} modules)>"
