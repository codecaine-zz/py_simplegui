"""Core type definitions for `py_simplegui.simplecli`."""

from __future__ import annotations

from dataclasses import dataclass, field
from enum import Enum
from typing import Any, Callable


class LogLevel(int, Enum):
    TRACE = 0
    DEBUG = 1
    INFO = 2
    WARN = 3
    ERROR = 4
    SILENT = 5


class AlertKind(str, Enum):
    INFO = "info"
    SUCCESS = "success"
    WARNING = "warning"
    CAUTION = "caution"
    TIP = "tip"
    NOTE = "note"


class TaskStatus(str, Enum):
    PENDING = "pending"
    RUNNING = "running"
    DONE = "done"
    FAILED = "failed"
    SKIPPED = "skipped"


class FormFieldKind(str, Enum):
    TEXT = "text"
    NUMBER = "number"
    BOOLEAN = "boolean"
    PASSWORD = "password"
    SELECT = "select"


class PathMode(str, Enum):
    ANY = "any"
    MUST_EXIST = "must_exist"
    MUST_NOT_EXIST = "must_not_exist"
    FILE_ONLY = "file_only"
    DIR_ONLY = "dir_only"


@dataclass
class TreeNode:
    label: str
    children: list["TreeNode"] = field(default_factory=list)

    def addChild(self, node: "TreeNode | str") -> "TreeNode":
        child = TreeNode(node) if isinstance(node, str) else node
        self.children.append(child)
        return child

    add_child = addChild


@dataclass
class ExecResult:
    output: str
    exit_code: int
    stdout: str = ""
    stderr: str = ""

    @property
    def exitCode(self) -> int:
        return self.exit_code


@dataclass
class HttpResponse:
    status_code: int
    body: str
    url: str
    headers: dict[str, str] = field(default_factory=dict)
    ok: bool = False
    status_text: str = ""
    data: Any = None
    duration_ms: float = 0.0

    @property
    def statusCode(self) -> int:
        return self.status_code

    @property
    def status(self) -> int:
        return self.status_code

    @property
    def statusText(self) -> str:
        return self.status_text

    @property
    def durationMs(self) -> float:
        return self.duration_ms


@dataclass
class FlagOption:
    name: str
    short: str = ""
    kind: str = "string"
    default_val: Any = ""
    desc: str = ""
    choices: list[str] | None = None


@dataclass
class PipelineStep:
    name: str
    step_fn: Callable[[], Any]
