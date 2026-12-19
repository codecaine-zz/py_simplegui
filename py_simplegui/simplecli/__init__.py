"""Pure-Python `simplecli` toolkit ported from `bun_rad_studio/src/simplecli` (100% stdlib)."""

from __future__ import annotations

from .ansi import Ansi, colorText, color_text, colors
from .client import (
    ApiClient,
    BackendApiError,
    BackendClient,
    ResourceClient,
    buildQueryString,
    build_query_string,
    createApiClient,
    createBackendClient,
    create_api_client,
    create_backend_client,
    interpolateVars,
    interpolate_vars,
    parseLinkNextHeader,
    parseQueryString,
    parse_link_next_header,
    parse_query_string,
)
from .config import ConfigStore
from .core import SimpleCLI
from .logger import Logger
from .pipeline import Pipeline
from .prompts import Prompts
from .redis_client import InMemoryRedisClient, NamespacedRedis, createRedisNamespace, create_redis_namespace
from .stdlib import (
    LRUCache,
    MinHeap,
    PriorityQueue,
    Queue,
    RingBuffer,
    SetCollection,
    Stack,
    Stdlib,
    stdlib,
)
from .sys_utils import SimpleServerRequest, Sys, sys
from .types import (
    AlertKind,
    BackendRequestContext,
    BackendResponse,
    BenchmarkStats,
    DiskStats,
    EndpointProbeResult,
    ExecResult,
    FileMetadata,
    FilePickerOptions,
    FlagOption,
    FormField,
    FormFieldKind,
    GraphQLErrorItem,
    GraphQLResult,
    HealthCheckResult,
    HttpResponse,
    LogLevel,
    ParsedCurlClientRequest,
    PathMode,
    PipelineStep,
    SafeApiResult,
    SimpleHttpResponse,
    SimpleURL,
    SseEvent,
    TaskStatus,
    TreeNode,
)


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
    "ApiClient",
    "BackendApiError",
    "BackendClient",
    "BackendRequestContext",
    "BackendResponse",
    "BenchmarkStats",
    "ConfigStore",
    "DiskStats",
    "EndpointProbeResult",
    "ExecResult",
    "FileMetadata",
    "FilePickerOptions",
    "FlagOption",
    "FormField",
    "FormFieldKind",
    "GraphQLErrorItem",
    "GraphQLResult",
    "HealthCheckResult",
    "HttpResponse",
    "InMemoryRedisClient",
    "LRUCache",
    "LogLevel",
    "Logger",
    "MinHeap",
    "NamespacedRedis",
    "ParsedCurlClientRequest",
    "PathMode",
    "Pipeline",
    "PipelineStep",
    "PriorityQueue",
    "Prompts",
    "Queue",
    "ResourceClient",
    "RingBuffer",
    "SafeApiResult",
    "SetCollection",
    "SimpleCLI",
    "SimpleHttpResponse",
    "SimpleServerRequest",
    "SimpleURL",
    "SseEvent",
    "Stack",
    "Stdlib",
    "Sys",
    "TaskStatus",
    "TreeNode",
    "buildQueryString",
    "build_query_string",
    "colorText",
    "color_text",
    "colors",
    "createApiClient",
    "createApp",
    "createBackendClient",
    "createCLI",
    "createRedisNamespace",
    "create_api_client",
    "create_app",
    "create_backend_client",
    "create_cli",
    "create_redis_namespace",
    "initApp",
    "init_app",
    "interpolateVars",
    "interpolate_vars",
    "newApp",
    "newSimpleCLI",
    "new_app",
    "new_simple_cli",
    "parseLinkNextHeader",
    "parseQueryString",
    "parse_link_next_header",
    "parse_query_string",
    "rad",
    "stdlib",
    "sys",
]


def __getattr__(name: str):
    if name == "rad":
        from ..rad import rad as _rad

        return _rad
    raise AttributeError(f"module {__name__!r} has no attribute {name!r}")
