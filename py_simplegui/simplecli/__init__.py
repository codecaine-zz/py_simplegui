"""Pure-Python `simplecli` toolkit ported from `bun_rad_studio/src/simplecli`."""

from __future__ import annotations

from .ansi import Ansi, colorText, color_text, colors
from .core import SimpleCLI
from .pipeline import Pipeline
from .redis_client import NamespacedRedis
from .stdlib import Stdlib, stdlib
from .sys_utils import Sys, sys
from .types import AlertKind, ExecResult, FormFieldKind, HttpResponse, LogLevel, PathMode, TaskStatus, TreeNode


def newApp(name: str, version: str = "1.0.0") -> SimpleCLI:
    return SimpleCLI(name, version)


new_app = newApp


def createApp(name: str, version: str = "1.0.0") -> SimpleCLI:
    return SimpleCLI(name, version)


create_app = createApp


def newSimpleCLI(name: str, version_or_description: str = "1.0.0", version: str | None = None) -> SimpleCLI:
    if version is not None:
        return SimpleCLI(name, version).setDescription(version_or_description)
    return SimpleCLI(name, version_or_description)


new_simple_cli = newSimpleCLI
createCLI = newSimpleCLI
create_cli = newSimpleCLI


def initApp() -> SimpleCLI:
    return SimpleCLI.initApp()


init_app = initApp

__all__ = [
    "AlertKind",
    "Ansi",
    "ExecResult",
    "FormFieldKind",
    "HttpResponse",
    "LogLevel",
    "NamespacedRedis",
    "PathMode",
    "Pipeline",
    "SimpleCLI",
    "Stdlib",
    "Sys",
    "TaskStatus",
    "TreeNode",
    "colorText",
    "color_text",
    "colors",
    "createApp",
    "createCLI",
    "create_app",
    "create_cli",
    "initApp",
    "init_app",
    "newApp",
    "newSimpleCLI",
    "new_app",
    "new_simple_cli",
    "stdlib",
    "sys",
]
