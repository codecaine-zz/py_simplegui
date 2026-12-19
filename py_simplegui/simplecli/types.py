"""Core type definitions for `py_simplegui.simplecli`."""

from __future__ import annotations

import json
from dataclasses import dataclass, field
from enum import Enum
from typing import Any, Callable, Iterator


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
    EMAIL = "email"
    URL = "url"
    PATH = "path"


class PathMode(str, Enum):
    ANY = "any"
    MUST_EXIST = "must_exist"
    MUST_NOT_EXIST = "must_not_exist"
    FILE_ONLY = "file_only"
    DIR_ONLY = "dir_only"


@dataclass
class FormField:
    key: str
    label: str
    kind: FormFieldKind | str = FormFieldKind.TEXT
    default_val: Any = ""
    choices: list[str] | None = None
    required: bool = False
    validator: Callable[[str], bool | str] | None = None

    @property
    def defaultVal(self) -> Any:
        return self.default_val


@dataclass
class FilePickerOptions:
    start_dir: str = "."
    extensions: list[str] | None = None
    show_hidden: bool = False
    select_directories: bool = False

    @property
    def startDir(self) -> str:
        return self.start_dir

    @property
    def showHidden(self) -> bool:
        return self.show_hidden

    @property
    def selectDirectories(self) -> bool:
        return self.select_directories


@dataclass
class TreeNode:
    label: str
    children: list["TreeNode"] = field(default_factory=list)

    def addChild(self, node: "TreeNode | str") -> "TreeNode":
        child = TreeNode(node) if isinstance(node, str) else node
        self.children.append(child)
        return child

    add_child = addChild

    def addNode(self, child: "TreeNode") -> "TreeNode":
        self.children.append(child)
        return child

    add_node = addNode


@dataclass
class ExecResult:
    output: str
    exit_code: int
    stdout: str = ""
    stderr: str = ""
    duration_ms: float = 0.0
    timed_out: bool = False
    attempts: int = 1

    @property
    def exitCode(self) -> int:
        return self.exit_code

    @property
    def durationMs(self) -> float:
        return self.duration_ms

    @property
    def timedOut(self) -> bool:
        return self.timed_out

    def __iter__(self) -> Iterator[Any]:
        yield self.output
        yield self.exit_code

    def __getitem__(self, index: int) -> Any:
        if index == 0:
            return self.output
        if index == 1:
            return self.exit_code
        raise IndexError(index)

    def __len__(self) -> int:
        return 2


@dataclass
class DiskStats:
    total_bytes: int
    free_bytes: int
    used_bytes: int
    percent: float

    @property
    def totalBytes(self) -> int:
        return self.total_bytes

    @property
    def freeBytes(self) -> int:
        return self.free_bytes

    @property
    def usedBytes(self) -> int:
        return self.used_bytes


@dataclass
class FileMetadata:
    path: str
    name: str
    size_bytes: int
    is_dir: bool
    is_link: bool
    is_readable: bool
    is_writable: bool
    created_time: float
    modified_time: float

    @property
    def sizeBytes(self) -> int:
        return self.size_bytes

    @property
    def isDir(self) -> bool:
        return self.is_dir

    @property
    def isLink(self) -> bool:
        return self.is_link

    @property
    def isReadable(self) -> bool:
        return self.is_readable

    @property
    def isWritable(self) -> bool:
        return self.is_writable

    @property
    def createdTime(self) -> float:
        return self.created_time

    @property
    def modifiedTime(self) -> float:
        return self.modified_time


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
    attempts: int = 1
    cached: bool = False
    raw_bytes: bytes = b""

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

    @property
    def rawBytes(self) -> bytes:
        return self.raw_bytes

    def json(self) -> Any:
        if isinstance(self.data, (dict, list, int, float, bool)) or self.data is None:
            if self.data is not None or self.body.strip() == "null":
                return self.data
        return json.loads(self.body)

    def text(self) -> str:
        return self.body

    def header(self, name: str) -> str | None:
        target = str(name).lower()
        for k, v in self.headers.items():
            if k.lower() == target:
                return v
        return None


SimpleHttpResponse = HttpResponse
BackendResponse = HttpResponse


@dataclass
class BackendRequestContext:
    method: str
    url: str
    headers: dict[str, str] = field(default_factory=dict)
    body: Any = None
    attempt: int = 1


@dataclass
class SafeApiResult:
    ok: bool
    data: Any = None
    error: str | None = None
    status_code: int = 0
    duration_ms: float = 0.0
    response: BackendResponse | None = None

    @property
    def statusCode(self) -> int:
        return self.status_code

    @property
    def durationMs(self) -> float:
        return self.duration_ms


@dataclass
class GraphQLErrorItem:
    message: str
    locations: Any = None
    path: Any = None
    extensions: Any = None


@dataclass
class GraphQLResult:
    ok: bool
    data: Any = None
    errors: list[GraphQLErrorItem] = field(default_factory=list)
    status_code: int = 0
    duration_ms: float = 0.0
    headers: dict[str, str] = field(default_factory=dict)

    @property
    def statusCode(self) -> int:
        return self.status_code

    @property
    def durationMs(self) -> float:
        return self.duration_ms


@dataclass
class SseEvent:
    event: str = "message"
    data: str = ""
    id: str = ""
    retry: int | None = None

    def json(self) -> Any:
        try:
            return json.loads(self.data)
        except Exception:
            return None


@dataclass
class HealthCheckResult:
    healthy: bool
    status_code: int
    latency_ms: float
    url: str
    data: Any = None
    error: str | None = None

    @property
    def statusCode(self) -> int:
        return self.status_code

    @property
    def latencyMs(self) -> float:
        return self.latency_ms


@dataclass
class EndpointProbeResult:
    url: str
    ok: bool
    status_code: int
    latency_ms: float
    error: str | None = None

    @property
    def statusCode(self) -> int:
        return self.status_code

    @property
    def latencyMs(self) -> float:
        return self.latency_ms


@dataclass
class BenchmarkStats:
    url: str
    method: str
    requests: int
    successful: int
    failed: int
    success_rate: float
    total_ms: float
    min_ms: float
    avg_ms: float
    p50_ms: float
    p95_ms: float
    p99_ms: float
    max_ms: float
    rps: float

    @property
    def successRate(self) -> float:
        return self.success_rate

    @property
    def totalMs(self) -> float:
        return self.total_ms

    @property
    def minMs(self) -> float:
        return self.min_ms

    @property
    def avgMs(self) -> float:
        return self.avg_ms

    @property
    def p50Ms(self) -> float:
        return self.p50_ms

    @property
    def p95Ms(self) -> float:
        return self.p95_ms

    @property
    def p99Ms(self) -> float:
        return self.p99_ms

    @property
    def maxMs(self) -> float:
        return self.max_ms


@dataclass
class SimpleURL:
    raw: str
    scheme: str
    host: str
    port: int
    path: str
    query: str
    fragment: str
    username: str = ""
    password: str = ""


@dataclass
class ParsedCurlClientRequest:
    method: str
    url: str
    headers: dict[str, str] = field(default_factory=dict)
    body: Any = None
    query: dict[str, str] = field(default_factory=dict)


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
