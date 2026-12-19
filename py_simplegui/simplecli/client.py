"""Zero-dependency Backend & REST/GraphQL/SSE API Client for `py_simplegui.simplecli`."""

from __future__ import annotations

import base64
import concurrent.futures
import copy
import datetime as _dt
import http.client
import json
import math
import mimetypes
import os
import random
import re
import secrets
import shlex
import threading
import time
import urllib.error
import urllib.parse
import urllib.request
import uuid
from collections import OrderedDict, deque
from pathlib import Path
from typing import Any, Callable, Iterator, Sequence

from .types import (
    BackendRequestContext,
    BackendResponse,
    BenchmarkStats,
    EndpointProbeResult,
    GraphQLErrorItem,
    GraphQLResult,
    HealthCheckResult,
    ParsedCurlClientRequest,
    SafeApiResult,
    SseEvent,
)

_DEFAULT_RETRY_STATUS_CODES = [408, 425, 429, 500, 502, 503, 504]
_SENSITIVE_HEADER_RE = re.compile(
    r"^(authorization|x-api-key|api-key|x-auth-token|cookie|set-cookie|proxy-authorization)$",
    re.IGNORECASE,
)
_UNSAFE_KEYS = frozenset({"__proto__", "constructor", "prototype", "__class__"})
_MAX_RESPONSE_BYTES = 32 * 1024 * 1024
_MAX_DOWNLOAD_BYTES = 512 * 1024 * 1024
_VAR_RE = re.compile(r"\{\{\s*([$A-Za-z_][\w.$-]*)\s*\}\}")
_LINK_NEXT_RE = re.compile(r'<([^>]+)>\s*;\s*rel\s*=\s*"?next"?', re.IGNORECASE)


def _camel_to_snake(name: str) -> str:
    s1 = re.sub(r"(.)([A-Z][a-z]+)", r"\1_\2", name)
    return re.sub(r"([a-z0-9])([A-Z])", r"\1_\2", s1).lower()


def _extract_origin(url_str: str) -> str | None:
    if not url_str:
        return None
    try:
        u = urllib.parse.urlparse(url_str)
        if u.scheme.lower() not in ("http", "https") or not u.hostname:
            return None
        port = u.port or (443 if u.scheme.lower() == "https" else 80)
        return f"{u.scheme.lower()}://{u.hostname.lower()}:{port}"
    except Exception:
        return None


def _validate_http_url(url: str) -> str:
    s = str(url or "").strip()
    parsed = urllib.parse.urlparse(s)
    if parsed.scheme.lower() not in ("http", "https") or not parsed.hostname:
        raise ValueError(f"Only http:// and https:// URLs are supported (got {s!r})")
    return parsed.geturl()


def _strip_sensitive_headers(headers: dict[str, str]) -> dict[str, str]:
    return {k: v for k, v in headers.items() if not _SENSITIVE_HEADER_RE.match(k)}


def _shell_quote(value: str) -> str:
    return shlex.quote(str(value))


def buildQueryString(params: dict[str, Any] | None = None) -> str:
    if not params:
        return ""
    parts: list[str] = []
    for key, val in params.items():
        if val is None:
            continue
        ek = urllib.parse.quote(str(key), safe="")
        if isinstance(val, (list, tuple)):
            for item in val:
                if item is None:
                    continue
                parts.append(f"{ek}={urllib.parse.quote(str(item), safe='')}")
        elif isinstance(val, dict):
            parts.append(f"{ek}={urllib.parse.quote(json.dumps(val), safe='')}")
        elif isinstance(val, bool):
            parts.append(f"{ek}={'true' if val else 'false'}")
        else:
            parts.append(f"{ek}={urllib.parse.quote(str(val), safe='')}")
    return f"?{'&'.join(parts)}" if parts else ""


build_query_string = buildQueryString


def parseQueryString(query_str: str) -> dict[str, str]:
    raw = str(query_str or "").strip()
    if "?" in raw:
        clean = raw.split("?", 1)[1].split("#", 1)[0]
    else:
        clean = raw.lstrip("?").split("#", 1)[0]
    if not clean:
        return {}
    out: dict[str, str] = {}
    for pair in clean.split("&"):
        if not pair:
            continue
        if "=" in pair:
            rk, rv = pair.split("=", 1)
        else:
            rk, rv = pair, ""
        key = urllib.parse.unquote_plus(rk)
        if not key or key in _UNSAFE_KEYS:
            continue
        out[key] = urllib.parse.unquote_plus(rv)
    return out


parse_query_string = parseQueryString


def interpolateVars(input_str: str, vars_dict: dict[str, str] | None = None) -> str:
    if not input_str or "{{" not in input_str:
        return input_str
    mapping = vars_dict or {}
    now = _dt.datetime.now(_dt.timezone.utc)

    def _repl(m: re.Match[str]) -> str:
        name = m.group(1)
        if name in _UNSAFE_KEYS:
            return m.group(0)
        if name == "$timestamp":
            return str(int(now.timestamp()))
        if name == "$isoTimestamp":
            return now.isoformat().replace("+00:00", "Z")
        if name == "$uuid":
            return str(uuid.uuid4())
        if name == "$randomInt":
            return str(random.randint(0, 1000))
        if name in mapping:
            return str(mapping[name])
        return m.group(0)

    return _VAR_RE.sub(_repl, input_str)


interpolate_vars = interpolateVars


def parseLinkNextHeader(link_header: str | None) -> str | None:
    if not link_header:
        return None
    m = _LINK_NEXT_RE.search(str(link_header))
    return m.group(1).strip() if m else None


parse_link_next_header = parseLinkNextHeader


class _SafeRedirectHandler(urllib.request.HTTPRedirectHandler):
    """Strips sensitive auth headers when following cross-origin redirects."""

    def __init__(self, base_origin: str | None, allow_cross_origin_auth: bool) -> None:
        super().__init__()
        self._base_origin = base_origin
        self._allow_cross_origin_auth = allow_cross_origin_auth

    def redirect_request(self, req, fp, code, msg, headers, newurl):
        _validate_http_url(newurl)
        new_req = super().redirect_request(req, fp, code, msg, headers, newurl)
        if new_req is None:
            return None
        if not self._allow_cross_origin_auth:
            new_origin = _extract_origin(newurl)
            if self._base_origin and new_origin and new_origin != self._base_origin:
                for hdr in list(new_req.headers.keys()):
                    if _SENSITIVE_HEADER_RE.match(hdr):
                        new_req.headers.pop(hdr, None)
                for hdr in list(new_req.unredirected_hdrs.keys()):
                    if _SENSITIVE_HEADER_RE.match(hdr):
                        new_req.unredirected_hdrs.pop(hdr, None)
        return new_req


class BackendApiError(Exception):
    """Error raised by `BackendClient` when `throw_on_error=True` and a request fails."""

    def __init__(
        self,
        message: str,
        *,
        status_code: int = 0,
        status_text: str = "",
        url: str = "",
        method: str = "GET",
        data: Any = None,
        body: str = "",
        headers: dict[str, str] | None = None,
    ) -> None:
        super().__init__(message)
        self.status_code = status_code
        self.statusCode = status_code
        self.status = status_code
        self.status_text = status_text
        self.statusText = status_text
        self.url = url
        self.method = method
        self.data = data
        self.body = body
        self.headers = dict(headers or {})


class ResourceClient:
    """Typed CRUD helper bound to a REST resource path."""

    def __init__(self, client: "BackendClient", resource_path: str) -> None:
        self._client = client
        self.resource_path = "/" + str(resource_path).strip("/")
        self.resourcePath = self.resource_path

    def _item_path(self, item_id: Any) -> str:
        safe_id = urllib.parse.quote(str(item_id), safe="")
        return f"{self.resource_path}/{safe_id}"

    def list(self, query: dict[str, Any] | None = None, **opts: Any) -> Any:
        merged = dict(opts)
        if query is not None:
            merged["query"] = query
        return self._client.getJson(self.resource_path, **merged)

    def get(self, item_id: Any, **opts: Any) -> Any:
        return self._client.getJson(self._item_path(item_id), **opts)

    def create(self, payload: Any, **opts: Any) -> Any:
        return self._client.postJson(self.resource_path, payload, **opts)

    def update(self, item_id: Any, payload: Any, **opts: Any) -> Any:
        return self._client.putJson(self._item_path(item_id), payload, **opts)

    def patch(self, item_id: Any, payload: Any, **opts: Any) -> Any:
        return self._client.patchJson(self._item_path(item_id), payload, **opts)

    def remove(self, item_id: Any, **opts: Any) -> bool:
        res = self._client.delete(self._item_path(item_id), **opts)
        return bool(res.ok)

    def action(
        self,
        item_id_or_action: Any,
        action_or_body: Any = None,
        body: Any = None,
        method: str = "POST",
        **opts: Any,
    ) -> Any:
        if isinstance(action_or_body, str) and action_or_body.strip():
            path = f"{self._item_path(item_id_or_action)}/{action_or_body.strip().lstrip('/')}"
            payload = body
        else:
            path = f"{self.resource_path}/{str(item_id_or_action).strip().lstrip('/')}"
            payload = action_or_body if body is None else body
        res = self._client.request(method, path, body=payload, **opts)
        return res.data


def _encode_multipart(
    files: dict[str, Any] | list[tuple[str, Any]],
    fields: dict[str, Any] | None = None,
) -> tuple[bytes, str]:
    boundary = f"----SimpleCLIBoundary{secrets.token_hex(16)}"
    chunks: list[bytes] = []

    for k, v in (fields or {}).items():
        if v is None:
            continue
        safe_k = str(k).replace('"', "%22").replace("\r", "").replace("\n", "")
        chunks.append(f"--{boundary}\r\n".encode("ascii"))
        chunks.append(f'Content-Disposition: form-data; name="{safe_k}"\r\n\r\n'.encode("utf-8"))
        chunks.append(str(v).encode("utf-8"))
        chunks.append(b"\r\n")

    items = list(files.items()) if isinstance(files, dict) else list(files)
    for field_name, spec in items:
        safe_field = str(field_name).replace('"', "%22").replace("\r", "").replace("\n", "")
        content_type = "application/octet-stream"
        filename = "file.bin"
        content: bytes = b""
        if isinstance(spec, (str, Path)):
            p = Path(os.path.expanduser(str(spec))).resolve()
            filename = p.name
            content = p.read_bytes()
            guessed, _ = mimetypes.guess_type(filename)
            if guessed:
                content_type = guessed
        elif isinstance(spec, tuple):
            if len(spec) >= 2:
                filename = str(spec[0])
                raw = spec[1]
                content = bytes(raw) if isinstance(raw, (bytes, bytearray)) else str(raw).encode("utf-8")
            if len(spec) >= 3 and spec[2]:
                content_type = str(spec[2])
            else:
                guessed, _ = mimetypes.guess_type(filename)
                if guessed:
                    content_type = guessed
        elif isinstance(spec, dict):
            filename = str(spec.get("filename", spec.get("name", "file.bin")))
            raw = spec.get("data", spec.get("content", b""))
            content = bytes(raw) if isinstance(raw, (bytes, bytearray)) else str(raw).encode("utf-8")
            content_type = str(spec.get("content_type", spec.get("contentType", "application/octet-stream")))
        elif isinstance(spec, (bytes, bytearray)):
            content = bytes(spec)
        else:
            content = str(spec).encode("utf-8")

        safe_fn = filename.replace('"', "%22").replace("\r", "").replace("\n", "")
        safe_ct = content_type.replace("\r", "").replace("\n", "")
        chunks.append(f"--{boundary}\r\n".encode("ascii"))
        chunks.append(
            f'Content-Disposition: form-data; name="{safe_field}"; filename="{safe_fn}"\r\n'.encode("utf-8")
        )
        chunks.append(f"Content-Type: {safe_ct}\r\n\r\n".encode("ascii"))
        chunks.append(content)
        chunks.append(b"\r\n")

    chunks.append(f"--{boundary}--\r\n".encode("ascii"))
    return b"".join(chunks), f"multipart/form-data; boundary={boundary}"


def _extract_nested_path(obj: Any, dotted: str) -> Any:
    curr = obj
    for part in str(dotted).split("."):
        if isinstance(curr, dict) and part in curr:
            curr = curr[part]
        else:
            return None
    return curr


class BackendClient:
    """Pure-stdlib HTTP/REST/GraphQL/SSE client mirroring `bun_rad_studio`'s `BackendClient` / `ApiClient`."""

    def __init__(self, base_url_or_options: str | dict[str, Any] = "", **kwargs: Any) -> None:
        opts: dict[str, Any] = {}
        if isinstance(base_url_or_options, dict):
            opts.update(base_url_or_options)
            opts.update(kwargs)
            base_url = str(opts.get("base_url", opts.get("baseUrl", "")))
        else:
            opts.update(kwargs)
            base_url = str(base_url_or_options or opts.get("base_url", opts.get("baseUrl", "")))

        self.base_url: str = base_url.rstrip("/")
        self.baseUrl: str = self.base_url
        self.default_headers: dict[str, str] = dict(opts.get("headers") or opts.get("defaultHeaders") or {})
        self.default_query: dict[str, Any] = dict(opts.get("query") or opts.get("defaultQuery") or {})
        self.timeout_ms: float = float(opts.get("timeout_ms", opts.get("timeoutMs", opts.get("timeout", 30_000))))
        self.retries: int = int(opts.get("retries", 0))
        self.retry_backoff_ms: float = float(opts.get("retry_backoff_ms", opts.get("retryBackoffMs", 200)))
        self.retry_status_codes: list[int] = list(
            opts.get("retry_status_codes", opts.get("retryStatusCodes", _DEFAULT_RETRY_STATUS_CODES))
        )
        self.throw_on_error: bool = bool(opts.get("throw_on_error", opts.get("throwOnError", False)))
        self.allow_cross_origin_auth: bool = bool(
            opts.get("allow_cross_origin_auth", opts.get("allowCrossOriginAuth", False))
        )
        self.vars: dict[str, str] = dict(opts.get("vars") or {})

        self._cache_enabled: bool = False
        self._cache_ttl_ms: float = 60_000.0
        self._cache_max: int = 256
        self._cache: OrderedDict[str, tuple[float, BackendResponse]] = OrderedDict()
        self._cache_lock = threading.Lock()

        self._rate_limit_max: int = 0
        self._rate_limit_window_ms: float = 1000.0
        self._rate_timestamps: deque[float] = deque()
        self._rate_lock = threading.Lock()

        self._req_interceptors: list[Callable[[BackendRequestContext], Any]] = []
        self._resp_interceptors: list[Callable[[BackendResponse, BackendRequestContext], Any]] = []
        self._err_interceptors: list[Callable[[Exception, BackendRequestContext], Any]] = []

        if opts.get("bearer_token") or opts.get("bearerToken"):
            self.setBearerToken(str(opts.get("bearer_token") or opts.get("bearerToken")))
        if opts.get("api_key") or opts.get("apiKey"):
            self.setApiKey(
                str(opts.get("api_key") or opts.get("apiKey")),
                str(opts.get("api_key_header", opts.get("apiKeyHeader", "X-API-Key"))),
            )
        if opts.get("cache_ttl_ms") or opts.get("cacheTtlMs"):
            self.enableCache(float(opts.get("cache_ttl_ms") or opts.get("cacheTtlMs")))

    @staticmethod
    def new(base_url_or_options: str | dict[str, Any] = "", **kwargs: Any) -> "BackendClient":
        return BackendClient(base_url_or_options, **kwargs)

    def _clone(self) -> "BackendClient":
        cloned = BackendClient(
            base_url=self.base_url,
            headers=dict(self.default_headers),
            query=dict(self.default_query),
            timeout_ms=self.timeout_ms,
            retries=self.retries,
            retry_backoff_ms=self.retry_backoff_ms,
            retry_status_codes=list(self.retry_status_codes),
            throw_on_error=self.throw_on_error,
            allow_cross_origin_auth=self.allow_cross_origin_auth,
            vars=dict(self.vars),
        )
        cloned._cache_enabled = self._cache_enabled
        cloned._cache_ttl_ms = self._cache_ttl_ms
        cloned._cache_max = self._cache_max
        cloned._rate_limit_max = self._rate_limit_max
        cloned._rate_limit_window_ms = self._rate_limit_window_ms
        cloned._req_interceptors = list(self._req_interceptors)
        cloned._resp_interceptors = list(self._resp_interceptors)
        cloned._err_interceptors = list(self._err_interceptors)
        return cloned

    # ------------------------------------------------------------------
    # Fluent Configuration
    # ------------------------------------------------------------------

    def setBaseUrl(self, url: str) -> "BackendClient":
        self.base_url = str(url or "").rstrip("/")
        self.baseUrl = self.base_url
        return self

    def setBearerToken(self, token: str) -> "BackendClient":
        return self.setHeader("Authorization", f"Bearer {token}")

    def withBearer(self, token: str) -> "BackendClient":
        return self._clone().setBearerToken(token)

    def setBasicAuth(self, username_or_combo: str, password: str | None = None) -> "BackendClient":
        raw = f"{username_or_combo}:{password}" if password is not None else str(username_or_combo)
        encoded = base64.b64encode(raw.encode("utf-8")).decode("ascii")
        return self.setHeader("Authorization", f"Basic {encoded}")

    def withBasicAuth(self, username_or_combo: str, password: str | None = None) -> "BackendClient":
        return self._clone().setBasicAuth(username_or_combo, password)

    def setApiKey(self, key: str, header_name: str = "X-API-Key") -> "BackendClient":
        return self.setHeader(header_name, key)

    def withApiKey(self, key: str, header_name: str = "X-API-Key") -> "BackendClient":
        return self._clone().setApiKey(key, header_name)

    def setHeader(self, name: str, value: str) -> "BackendClient":
        self.default_headers[str(name)] = str(value)
        return self

    def setHeaders(self, headers: dict[str, str]) -> "BackendClient":
        for k, v in (headers or {}).items():
            self.setHeader(k, v)
        return self

    def removeHeader(self, name: str) -> "BackendClient":
        target = str(name).lower()
        for k in list(self.default_headers.keys()):
            if k.lower() == target:
                del self.default_headers[k]
        return self

    def setQueryParam(self, key: str, value: Any) -> "BackendClient":
        self.default_query[str(key)] = value
        return self

    def setQueryParams(self, params: dict[str, Any]) -> "BackendClient":
        for k, v in (params or {}).items():
            self.setQueryParam(k, v)
        return self

    def setTimeout(self, timeout_ms: float) -> "BackendClient":
        self.timeout_ms = max(100.0, float(timeout_ms))
        return self

    def setRetries(
        self,
        retries: int,
        backoff_ms: float = 200.0,
        status_codes: list[int] | None = None,
    ) -> "BackendClient":
        self.retries = max(0, int(retries))
        self.retry_backoff_ms = max(0.0, float(backoff_ms))
        if status_codes is not None:
            self.retry_status_codes = list(status_codes)
        return self

    def setThrowOnError(self, throw_on_error: bool = True) -> "BackendClient":
        self.throw_on_error = bool(throw_on_error)
        return self

    def setVar(self, key: str, value: str) -> "BackendClient":
        self.vars[str(key)] = str(value)
        return self

    def setVars(self, vars_dict: dict[str, str]) -> "BackendClient":
        for k, v in (vars_dict or {}).items():
            self.setVar(k, v)
        return self

    def enableCache(self, ttl_ms: float = 60_000.0, max_entries: int = 256) -> "BackendClient":
        self._cache_enabled = True
        self._cache_ttl_ms = max(1.0, float(ttl_ms))
        self._cache_max = max(1, int(max_entries))
        return self

    def disableCache(self) -> "BackendClient":
        self._cache_enabled = False
        return self

    def clearCache(self) -> "BackendClient":
        with self._cache_lock:
            self._cache.clear()
        return self

    def setRateLimit(self, max_requests: int, window_ms: float = 1000.0) -> "BackendClient":
        self._rate_limit_max = max(0, int(max_requests))
        self._rate_limit_window_ms = max(1.0, float(window_ms))
        return self

    def useRequestInterceptor(self, fn: Callable[[BackendRequestContext], Any]) -> "BackendClient":
        self._req_interceptors.append(fn)
        return self

    def useResponseInterceptor(self, fn: Callable[[BackendResponse, BackendRequestContext], Any]) -> "BackendClient":
        self._resp_interceptors.append(fn)
        return self

    def onError(self, fn: Callable[[Exception, BackendRequestContext], Any]) -> "BackendClient":
        self._err_interceptors.append(fn)
        return self

    def scope(self, path_prefix: str = "", **overrides: Any) -> "BackendClient":
        sub = self._clone()
        prefix = str(path_prefix or "").strip("/")
        if prefix:
            sub.setBaseUrl(f"{self.base_url}/{prefix}" if self.base_url else f"/{prefix}")
        if "headers" in overrides and isinstance(overrides["headers"], dict):
            sub.setHeaders(overrides["headers"])
        if "query" in overrides and isinstance(overrides["query"], dict):
            sub.setQueryParams(overrides["query"])
        if "vars" in overrides and isinstance(overrides["vars"], dict):
            sub.setVars(overrides["vars"])
        if "timeout_ms" in overrides or "timeoutMs" in overrides:
            sub.setTimeout(overrides.get("timeout_ms", overrides.get("timeoutMs")))
        if "retries" in overrides:
            sub.setRetries(int(overrides["retries"]))
        if "throw_on_error" in overrides or "throwOnError" in overrides:
            sub.setThrowOnError(bool(overrides.get("throw_on_error", overrides.get("throwOnError"))))
        return sub

    # ------------------------------------------------------------------
    # URL & Rate Limit Helpers
    # ------------------------------------------------------------------

    def resolveUrl(
        self,
        path_or_url: str,
        query: dict[str, Any] | None = None,
        vars_dict: dict[str, str] | None = None,
    ) -> str:
        merged_vars = {**self.vars, **(vars_dict or {})}
        raw = interpolateVars(str(path_or_url or ""), merged_vars)
        if re.match(r"^[a-zA-Z][a-zA-Z0-9+.-]*://", raw):
            full = raw
        elif self.base_url:
            if not raw:
                full = self.base_url
            elif raw.startswith("/"):
                full = f"{self.base_url}{raw}"
            else:
                full = f"{self.base_url}/{raw}"
        else:
            full = raw

        full = _validate_http_url(full)
        merged_query = dict(self.default_query)
        if query:
            merged_query.update(query)
        if merged_query:
            parsed = urllib.parse.urlparse(full)
            existing_q = parseQueryString(parsed.query)
            existing_q.update({k: v for k, v in merged_query.items() if v is not None})
            qs = buildQueryString(existing_q).lstrip("?")
            full = urllib.parse.urlunparse(parsed._replace(query=qs))
        return full

    def _wait_rate_limit(self) -> None:
        if self._rate_limit_max <= 0:
            return
        win_sec = self._rate_limit_window_ms / 1000.0
        while True:
            sleep_for = 0.0
            with self._rate_lock:
                now = time.monotonic()
                while self._rate_timestamps and (now - self._rate_timestamps[0]) >= win_sec:
                    self._rate_timestamps.popleft()
                if len(self._rate_timestamps) < self._rate_limit_max:
                    self._rate_timestamps.append(now)
                    return
                sleep_for = max(0.005, win_sec - (now - self._rate_timestamps[0]))
            time.sleep(sleep_for)

    def _build_opener(self, base_origin: str | None) -> urllib.request.OpenerDirector:
        return urllib.request.build_opener(
            _SafeRedirectHandler(base_origin, self.allow_cross_origin_auth)
        )

    def _prepare_body(self, body: Any, headers: dict[str, str]) -> bytes | None:
        if body is None:
            return None
        if isinstance(body, (bytes, bytearray)):
            return bytes(body)
        if isinstance(body, (dict, list)):
            if not any(k.lower() == "content-type" for k in headers):
                headers["Content-Type"] = "application/json"
            return json.dumps(body).encode("utf-8")
        text = interpolateVars(str(body), self.vars)
        return text.encode("utf-8")

    # ------------------------------------------------------------------
    # Core Request Execution
    # ------------------------------------------------------------------

    def request(
        self,
        method: str,
        path_or_url: str,
        *,
        body: Any = None,
        headers: dict[str, str] | None = None,
        query: dict[str, Any] | None = None,
        params: dict[str, Any] | None = None,
        timeout_ms: float | None = None,
        retries: int | None = None,
        throw_on_error: bool | None = None,
        use_cache: bool | None = None,
        vars_dict: dict[str, str] | None = None,
        opts: dict[str, Any] | None = None,
    ) -> BackendResponse:
        if opts:
            body = opts.get("body", body)
            headers = opts.get("headers", headers)
            query = opts.get("query", opts.get("params", query))
            params = opts.get("params", params)
            timeout_ms = opts.get("timeout_ms", opts.get("timeoutMs", timeout_ms))
            retries = opts.get("retries", retries)
            throw_on_error = opts.get("throw_on_error", opts.get("throwOnError", throw_on_error))
            use_cache = opts.get("cache", opts.get("use_cache", use_cache))

        verb = str(method or "GET").upper()
        merged_vars = {**self.vars, **(vars_dict or {})}
        url = self.resolveUrl(path_or_url, query=query or params, vars_dict=merged_vars)

        req_headers = {k: interpolateVars(str(v), merged_vars) for k, v in self.default_headers.items()}
        for k, v in (headers or {}).items():
            req_headers[str(k)] = interpolateVars(str(v), merged_vars)

        base_origin = _extract_origin(self.base_url) if self.base_url else _extract_origin(url)
        target_origin = _extract_origin(url)
        if not self.allow_cross_origin_auth and base_origin and target_origin and target_origin != base_origin:
            req_headers = _strip_sensitive_headers(req_headers)

        cache_allowed = (self._cache_enabled if use_cache is None else bool(use_cache)) and verb == "GET"
        cache_key = f"{verb}:{url}:{json.dumps(sorted(req_headers.items()))}"
        if cache_allowed:
            with self._cache_lock:
                entry = self._cache.get(cache_key)
                if entry is not None:
                    exp_ts, cached_resp = entry
                    if time.monotonic() < exp_ts:
                        self._cache.move_to_end(cache_key)
                        cloned = copy.copy(cached_resp)
                        cloned.cached = True
                        return cloned
                    del self._cache[cache_key]

        max_retries = self.retries if retries is None else max(0, int(retries))
        eff_timeout_sec = (self.timeout_ms if timeout_ms is None else max(100.0, float(timeout_ms))) / 1000.0
        should_throw = self.throw_on_error if throw_on_error is None else bool(throw_on_error)

        last_err: Exception | None = None
        last_resp: BackendResponse | None = None

        for attempt in range(1, max_retries + 2):
            self._wait_rate_limit()
            attempt_headers = dict(req_headers)
            ctx = BackendRequestContext(method=verb, url=url, headers=attempt_headers, body=body, attempt=attempt)
            for fn in self._req_interceptors:
                fn(ctx)
            data_bytes = self._prepare_body(ctx.body, ctx.headers)
            _validate_http_url(ctx.url)

            t0 = time.perf_counter()
            try:
                req_obj = urllib.request.Request(ctx.url, data=data_bytes, headers=ctx.headers, method=ctx.method)
                opener = self._build_opener(base_origin)
                with opener.open(req_obj, timeout=eff_timeout_sec) as resp:
                    raw_bytes = resp.read(_MAX_RESPONSE_BYTES + 1)
                    if len(raw_bytes) > _MAX_RESPONSE_BYTES:
                        raise ValueError("HTTP response exceeded 32 MiB limit")
                    raw_text = raw_bytes.decode("utf-8", errors="replace")
                    dur = round((time.perf_counter() - t0) * 1000.0, 2)
                    hdrs = {k.lower(): v for k, v in resp.headers.items()}
                    parsed_data: Any = raw_text
                    ctype = hdrs.get("content-type", "")
                    if raw_text and ("json" in ctype or raw_text.lstrip()[:1] in ("{", "[")):
                        try:
                            parsed_data = json.loads(raw_text)
                        except Exception:
                            parsed_data = raw_text
                    res_obj = BackendResponse(
                        status_code=int(resp.status),
                        body=raw_text,
                        url=resp.geturl(),
                        headers=hdrs,
                        ok=200 <= int(resp.status) < 300,
                        status_text=str(getattr(resp, "reason", "OK") or "OK"),
                        data=parsed_data,
                        duration_ms=dur,
                        attempts=attempt,
                        cached=False,
                        raw_bytes=raw_bytes,
                    )
            except urllib.error.HTTPError as err:
                raw_bytes = err.read(_MAX_RESPONSE_BYTES) if err.fp else b""
                raw_text = raw_bytes.decode("utf-8", errors="replace")
                dur = round((time.perf_counter() - t0) * 1000.0, 2)
                hdrs = {k.lower(): v for k, v in err.headers.items()} if err.headers else {}
                parsed_data = raw_text
                if raw_text and ("json" in hdrs.get("content-type", "") or raw_text.lstrip()[:1] in ("{", "[")):
                    try:
                        parsed_data = json.loads(raw_text)
                    except Exception:
                        parsed_data = raw_text
                res_obj = BackendResponse(
                    status_code=int(err.code),
                    body=raw_text,
                    url=ctx.url,
                    headers=hdrs,
                    ok=False,
                    status_text=str(err.reason or ""),
                    data=parsed_data,
                    duration_ms=dur,
                    attempts=attempt,
                    cached=False,
                    raw_bytes=raw_bytes,
                )
            except Exception as exc:
                last_err = exc
                for fn in self._err_interceptors:
                    fn(exc, ctx)
                if attempt <= max_retries:
                    delay_s = (self.retry_backoff_ms * (2 ** (attempt - 1))) / 1000.0
                    time.sleep(min(delay_s, 10.0))
                    continue
                raise

            for fn in self._resp_interceptors:
                maybe_new = fn(res_obj, ctx)
                if isinstance(maybe_new, BackendResponse):
                    res_obj = maybe_new

            last_resp = res_obj
            if not res_obj.ok and res_obj.status_code in self.retry_status_codes and attempt <= max_retries:
                delay_s = (self.retry_backoff_ms * (2 ** (attempt - 1))) / 1000.0
                time.sleep(min(delay_s, 10.0))
                continue

            if cache_allowed and res_obj.ok:
                with self._cache_lock:
                    self._cache[cache_key] = (time.monotonic() + self._cache_ttl_ms / 1000.0, res_obj)
                    self._cache.move_to_end(cache_key)
                    while len(self._cache) > self._cache_max:
                        self._cache.popitem(last=False)

            if should_throw and not res_obj.ok:
                api_err = BackendApiError(
                    f"HTTP {res_obj.status_code} {res_obj.status_text} for {ctx.method} {res_obj.url}",
                    status_code=res_obj.status_code,
                    status_text=res_obj.status_text,
                    url=res_obj.url,
                    method=ctx.method,
                    data=res_obj.data,
                    body=res_obj.body,
                    headers=res_obj.headers,
                )
                for fn in self._err_interceptors:
                    fn(api_err, ctx)
                raise api_err
            return res_obj

        if last_resp is not None:
            return last_resp
        raise last_err or RuntimeError("HTTP request failed")

    # ------------------------------------------------------------------
    # HTTP Verb Helpers
    # ------------------------------------------------------------------

    def get(self, path: str, **opts: Any) -> BackendResponse:
        return self.request("GET", path, **opts)

    def post(self, path: str, body: Any = None, **opts: Any) -> BackendResponse:
        return self.request("POST", path, body=body, **opts)

    def put(self, path: str, body: Any = None, **opts: Any) -> BackendResponse:
        return self.request("PUT", path, body=body, **opts)

    def patch(self, path: str, body: Any = None, **opts: Any) -> BackendResponse:
        return self.request("PATCH", path, body=body, **opts)

    def delete(self, path: str, body: Any = None, **opts: Any) -> BackendResponse:
        return self.request("DELETE", path, body=body, **opts)

    def head(self, path: str, **opts: Any) -> BackendResponse:
        return self.request("HEAD", path, **opts)

    def options(self, path: str, **opts: Any) -> BackendResponse:
        return self.request("OPTIONS", path, **opts)

    def getJson(self, path: str, **opts: Any) -> Any:
        return self.get(path, **opts).json()

    def postJson(self, path: str, body: Any = None, **opts: Any) -> Any:
        return self.post(path, body=body, **opts).json()

    def putJson(self, path: str, body: Any = None, **opts: Any) -> Any:
        return self.put(path, body=body, **opts).json()

    def patchJson(self, path: str, body: Any = None, **opts: Any) -> Any:
        return self.patch(path, body=body, **opts).json()

    def deleteJson(self, path: str, body: Any = None, **opts: Any) -> Any:
        return self.delete(path, body=body, **opts).json()

    def getText(self, path: str, **opts: Any) -> str:
        return self.get(path, **opts).text()

    def getBytes(self, path: str, **opts: Any) -> bytes:
        return self.get(path, **opts).raw_bytes

    # ------------------------------------------------------------------
    # Safe Non-Throwing Wrappers
    # ------------------------------------------------------------------

    def tryRequest(self, method: str, path: str, **opts: Any) -> SafeApiResult:
        t0 = time.perf_counter()
        try:
            merged = dict(opts)
            merged["throw_on_error"] = False
            res = self.request(method, path, **merged)
            err_msg = None if res.ok else f"HTTP {res.status_code} {res.status_text}".strip()
            return SafeApiResult(
                ok=res.ok,
                data=res.data if res.ok else None,
                error=err_msg,
                status_code=res.status_code,
                duration_ms=res.duration_ms,
                response=res,
            )
        except Exception as exc:
            dur = round((time.perf_counter() - t0) * 1000.0, 2)
            return SafeApiResult(ok=False, data=None, error=str(exc), status_code=0, duration_ms=dur, response=None)

    def tryGet(self, path: str, **opts: Any) -> SafeApiResult:
        return self.tryRequest("GET", path, **opts)

    def tryPost(self, path: str, body: Any = None, **opts: Any) -> SafeApiResult:
        return self.tryRequest("POST", path, body=body, **opts)

    def tryPut(self, path: str, body: Any = None, **opts: Any) -> SafeApiResult:
        return self.tryRequest("PUT", path, body=body, **opts)

    def tryPatch(self, path: str, body: Any = None, **opts: Any) -> SafeApiResult:
        return self.tryRequest("PATCH", path, body=body, **opts)

    def tryDelete(self, path: str, body: Any = None, **opts: Any) -> SafeApiResult:
        return self.tryRequest("DELETE", path, body=body, **opts)

    # ------------------------------------------------------------------
    # Forms, Multipart Upload & Atomic Download
    # ------------------------------------------------------------------

    def postForm(self, path: str, fields: dict[str, Any], **opts: Any) -> BackendResponse:
        encoded = buildQueryString(fields).lstrip("?")
        hdrs = dict(opts.pop("headers", None) or {})
        hdrs["Content-Type"] = "application/x-www-form-urlencoded"
        return self.post(path, body=encoded.encode("utf-8"), headers=hdrs, **opts)

    def upload(
        self,
        path: str,
        files: dict[str, Any] | list[tuple[str, Any]],
        fields: dict[str, Any] | None = None,
        **opts: Any,
    ) -> BackendResponse:
        payload, content_type = _encode_multipart(files, fields)
        hdrs = dict(opts.pop("headers", None) or {})
        hdrs["Content-Type"] = content_type
        return self.post(path, body=payload, headers=hdrs, **opts)

    def download(
        self,
        path_or_url: str,
        dest_path: str | Path,
        on_progress: Callable[[int, int], Any] | None = None,
        *,
        headers: dict[str, str] | None = None,
        query: dict[str, Any] | None = None,
        timeout_ms: float | None = None,
    ) -> str:
        url = self.resolveUrl(path_or_url, query=query)
        req_headers = dict(self.default_headers)
        req_headers.update(headers or {})
        req_headers.setdefault("User-Agent", "py_simplegui-simplecli/1.0")
        base_origin = _extract_origin(self.base_url) if self.base_url else _extract_origin(url)
        target_origin = _extract_origin(url)
        if not self.allow_cross_origin_auth and base_origin and target_origin and target_origin != base_origin:
            req_headers = _strip_sensitive_headers(req_headers)

        dest = Path(os.path.expanduser(str(dest_path))).resolve()
        dest.parent.mkdir(parents=True, exist_ok=True)
        tmp = dest.parent / f".{dest.name}.{secrets.token_hex(6)}.tmp"
        eff_timeout = (self.timeout_ms if timeout_ms is None else float(timeout_ms)) / 1000.0
        req_obj = urllib.request.Request(url, headers=req_headers, method="GET")
        opener = self._build_opener(base_origin)
        try:
            with opener.open(req_obj, timeout=eff_timeout) as resp, open(tmp, "wb") as fh:
                total = int(resp.headers.get("Content-Length") or 0)
                downloaded = 0
                while True:
                    chunk = resp.read(65536)
                    if not chunk:
                        break
                    downloaded += len(chunk)
                    if downloaded > _MAX_DOWNLOAD_BYTES:
                        raise ValueError("Download exceeded 512 MiB limit")
                    fh.write(chunk)
                    if on_progress:
                        on_progress(downloaded, total)
            os.replace(tmp, dest)
        except Exception:
            try:
                tmp.unlink(missing_ok=True)
            except OSError:
                pass
            raise
        return str(dest)

    # ------------------------------------------------------------------
    # Resource, GraphQL, Pagination & Streaming
    # ------------------------------------------------------------------

    def resource(self, resource_path: str) -> ResourceClient:
        return ResourceClient(self, resource_path)

    def graphql(
        self,
        query_doc: str,
        variables: dict[str, Any] | None = None,
        operation_name: str | None = None,
        path: str = "/graphql",
        **opts: Any,
    ) -> GraphQLResult:
        payload: dict[str, Any] = {"query": query_doc}
        if variables is not None:
            payload["variables"] = variables
        if operation_name:
            payload["operationName"] = operation_name
        res = self.post(path, body=payload, throw_on_error=False, **opts)
        body_obj = res.data if isinstance(res.data, dict) else {}
        raw_errs = body_obj.get("errors") if isinstance(body_obj.get("errors"), list) else []
        errors = [
            GraphQLErrorItem(
                message=str(e.get("message", e)) if isinstance(e, dict) else str(e),
                locations=e.get("locations") if isinstance(e, dict) else None,
                path=e.get("path") if isinstance(e, dict) else None,
                extensions=e.get("extensions") if isinstance(e, dict) else None,
            )
            for e in raw_errs
        ]
        return GraphQLResult(
            ok=res.ok and not errors,
            data=body_obj.get("data"),
            errors=errors,
            status_code=res.status_code,
            duration_ms=res.duration_ms,
            headers=res.headers,
        )

    def paginate(
        self,
        path_or_url: str,
        *,
        items_path: str | None = None,
        cursor_path: str | None = None,
        cursor_param: str = "cursor",
        page_param: str = "page",
        max_pages: int = 50,
        query: dict[str, Any] | None = None,
        headers: dict[str, str] | None = None,
    ) -> Iterator[Any]:
        next_target: str | None = path_or_url
        curr_query = dict(query or {})
        page = int(curr_query.get(page_param, 1)) if page_param in curr_query else 1
        seen_urls: set[str] = set()

        for _ in range(max(1, int(max_pages))):
            if not next_target:
                break
            url_key = self.resolveUrl(next_target, query=curr_query)
            if url_key in seen_urls:
                break
            seen_urls.add(url_key)
            res = self.get(next_target, query=curr_query, headers=headers, throw_on_error=False)
            if not res.ok:
                break
            data = res.data
            if items_path and isinstance(data, dict):
                items = _extract_nested_path(data, items_path)
            elif isinstance(data, list):
                items = data
            elif isinstance(data, dict):
                items = data.get("items") or data.get("data") or data.get("results") or []
            else:
                items = []
            if not isinstance(items, list):
                break
            yield items

            link_next = parseLinkNextHeader(res.header("link"))
            if link_next:
                next_target = link_next
                curr_query = {}
                continue
            if cursor_path and isinstance(data, dict):
                nxt_cur = _extract_nested_path(data, cursor_path)
                if nxt_cur:
                    curr_query[cursor_param] = nxt_cur
                    continue
                break
            if isinstance(data, dict) and data.get("nextCursor"):
                curr_query[cursor_param] = data["nextCursor"]
                continue
            if isinstance(data, dict) and data.get("hasMore") is True:
                page += 1
                curr_query[page_param] = page
                continue
            break

    def fetchAllPages(self, path_or_url: str, **opts: Any) -> list[Any]:
        combined: list[Any] = []
        for page_items in self.paginate(path_or_url, **opts):
            combined.extend(page_items)
        return combined

    def streamSse(
        self,
        path_or_url: str,
        on_event: Callable[[SseEvent], Any] | None = None,
        *,
        max_events: int = 1000,
        headers: dict[str, str] | None = None,
        query: dict[str, Any] | None = None,
        timeout_ms: float | None = None,
    ) -> list[SseEvent]:
        url = self.resolveUrl(path_or_url, query=query)
        req_headers = dict(self.default_headers)
        req_headers.setdefault("Accept", "text/event-stream")
        req_headers.update(headers or {})
        eff_timeout = (self.timeout_ms if timeout_ms is None else float(timeout_ms)) / 1000.0
        base_origin = _extract_origin(self.base_url) if self.base_url else _extract_origin(url)
        opener = self._build_opener(base_origin)
        req_obj = urllib.request.Request(url, headers=req_headers, method="GET")

        events: list[SseEvent] = []
        cur_event = "message"
        cur_data: list[str] = []
        cur_id = ""
        cur_retry: int | None = None

        def _flush() -> bool:
            nonlocal cur_event, cur_data, cur_id, cur_retry
            if not cur_data and not cur_id and cur_event == "message":
                return True
            ev = SseEvent(event=cur_event, data="\n".join(cur_data), id=cur_id, retry=cur_retry)
            events.append(ev)
            cur_event = "message"
            cur_data = []
            cur_id = ""
            cur_retry = None
            if on_event is not None:
                if on_event(ev) is False:
                    return False
            return len(events) < max_events

        with opener.open(req_obj, timeout=eff_timeout) as resp:
            for raw_line in resp:
                line = raw_line.decode("utf-8", errors="replace").rstrip("\r\n")
                if not line:
                    if not _flush():
                        break
                    continue
                if line.startswith(":"):
                    continue
                if ":" in line:
                    field, val = line.split(":", 1)
                    if val.startswith(" "):
                        val = val[1:]
                else:
                    field, val = line, ""
                if field == "event":
                    cur_event = val
                elif field == "data":
                    cur_data.append(val)
                elif field == "id":
                    cur_id = val
                elif field == "retry":
                    try:
                        cur_retry = int(val)
                    except ValueError:
                        pass
            if cur_data:
                _flush()
        return events

    def streamLines(
        self,
        path_or_url: str,
        on_line: Callable[[str], Any] | None = None,
        *,
        max_lines: int = 10_000,
        headers: dict[str, str] | None = None,
        query: dict[str, Any] | None = None,
        timeout_ms: float | None = None,
    ) -> list[str]:
        url = self.resolveUrl(path_or_url, query=query)
        req_headers = dict(self.default_headers)
        req_headers.update(headers or {})
        eff_timeout = (self.timeout_ms if timeout_ms is None else float(timeout_ms)) / 1000.0
        base_origin = _extract_origin(self.base_url) if self.base_url else _extract_origin(url)
        opener = self._build_opener(base_origin)
        req_obj = urllib.request.Request(url, headers=req_headers, method="GET")
        out: list[str] = []
        with opener.open(req_obj, timeout=eff_timeout) as resp:
            for raw_line in resp:
                line = raw_line.decode("utf-8", errors="replace").rstrip("\r\n")
                out.append(line)
                if on_line is not None:
                    if on_line(line) is False:
                        break
                if len(out) >= max_lines:
                    break
        return out

    def streamJsonLines(
        self,
        path_or_url: str,
        on_item: Callable[[Any], Any] | None = None,
        **opts: Any,
    ) -> list[Any]:
        items: list[Any] = []

        def _handle(line: str) -> Any:
            s = line.strip()
            if not s:
                return None
            obj = json.loads(s)
            items.append(obj)
            if on_item is not None:
                return on_item(obj)
            return None

        self.streamLines(path_or_url, on_line=_handle, **opts)
        return items

    # ------------------------------------------------------------------
    # Observability, Batch, Benchmark & cURL
    # ------------------------------------------------------------------

    def healthCheck(self, path: str = "/health", **opts: Any) -> HealthCheckResult:
        url = self.resolveUrl(path)
        t0 = time.perf_counter()
        try:
            res = self.get(path, throw_on_error=False, **opts)
            return HealthCheckResult(
                healthy=res.ok,
                status_code=res.status_code,
                latency_ms=res.duration_ms,
                url=url,
                data=res.data,
                error=None if res.ok else f"HTTP {res.status_code}",
            )
        except Exception as exc:
            return HealthCheckResult(
                healthy=False,
                status_code=0,
                latency_ms=round((time.perf_counter() - t0) * 1000.0, 2),
                url=url,
                data=None,
                error=str(exc),
            )

    def waitForReady(
        self,
        path: str = "/health",
        timeout_ms: float = 10_000.0,
        interval_ms: float = 250.0,
    ) -> bool:
        deadline = time.monotonic() + max(0.1, float(timeout_ms) / 1000.0)
        sleep_s = max(0.02, float(interval_ms) / 1000.0)
        while time.monotonic() < deadline:
            if self.healthCheck(path, timeout_ms=min(2000.0, timeout_ms)).healthy:
                return True
            time.sleep(sleep_s)
        return False

    def probeEndpoints(self, paths: Sequence[str], **opts: Any) -> list[EndpointProbeResult]:
        results: list[EndpointProbeResult] = []
        for p in paths:
            url = self.resolveUrl(p)
            t0 = time.perf_counter()
            try:
                res = self.get(p, throw_on_error=False, **opts)
                results.append(
                    EndpointProbeResult(
                        url=url,
                        ok=res.ok,
                        status_code=res.status_code,
                        latency_ms=res.duration_ms,
                        error=None if res.ok else f"HTTP {res.status_code}",
                    )
                )
            except Exception as exc:
                results.append(
                    EndpointProbeResult(
                        url=url,
                        ok=False,
                        status_code=0,
                        latency_ms=round((time.perf_counter() - t0) * 1000.0, 2),
                        error=str(exc),
                    )
                )
        return results

    def batch(self, items: Sequence[dict[str, Any]], concurrency: int = 4) -> list[BackendResponse]:
        workers = max(1, min(int(concurrency), max(1, len(items))))

        def _run_one(item: dict[str, Any]) -> BackendResponse:
            return self.request(
                str(item.get("method", "GET")),
                str(item["path"]),
                body=item.get("body"),
                headers=item.get("headers"),
                query=item.get("query"),
                throw_on_error=False,
            )

        with concurrent.futures.ThreadPoolExecutor(max_workers=workers) as pool:
            return list(pool.map(_run_one, items))

    def benchmark(
        self,
        path: str,
        requests: int = 20,
        concurrency: int = 4,
        method: str = "GET",
        **opts: Any,
    ) -> BenchmarkStats:
        url = self.resolveUrl(path, query=opts.get("query"))
        total_req = max(1, int(requests))
        workers = max(1, min(int(concurrency), total_req))
        latencies: list[float] = []
        ok_count = 0
        fail_count = 0

        def _one(_: int) -> tuple[bool, float]:
            t0 = time.perf_counter()
            try:
                res = self.request(method, path, throw_on_error=False, use_cache=False, **opts)
                return res.ok, (time.perf_counter() - t0) * 1000.0
            except Exception:
                return False, (time.perf_counter() - t0) * 1000.0

        wall_start = time.perf_counter()
        with concurrent.futures.ThreadPoolExecutor(max_workers=workers) as pool:
            for ok, dur in pool.map(_one, range(total_req)):
                latencies.append(dur)
                if ok:
                    ok_count += 1
                else:
                    fail_count += 1
        total_ms = max(0.01, (time.perf_counter() - wall_start) * 1000.0)
        latencies.sort()

        def _pct(p: float) -> float:
            idx = (p / 100.0) * (len(latencies) - 1)
            lo = math.floor(idx)
            hi = math.ceil(idx)
            return round(latencies[lo] + (latencies[hi] - latencies[lo]) * (idx - lo), 2)

        return BenchmarkStats(
            url=url,
            method=method.upper(),
            requests=total_req,
            successful=ok_count,
            failed=fail_count,
            success_rate=round((ok_count / total_req) * 100.0, 2),
            total_ms=round(total_ms, 2),
            min_ms=round(latencies[0], 2),
            avg_ms=round(sum(latencies) / len(latencies), 2),
            p50_ms=_pct(50),
            p95_ms=_pct(95),
            p99_ms=_pct(99),
            max_ms=round(latencies[-1], 2),
            rps=round(total_req / (total_ms / 1000.0), 2),
        )

    def toCurl(
        self,
        method: str = "GET",
        path: str = "",
        *,
        body: Any = None,
        headers: dict[str, str] | None = None,
        query: dict[str, Any] | None = None,
        redact_auth: bool = False,
    ) -> str:
        url = self.resolveUrl(path, query=query)
        merged_headers = dict(self.default_headers)
        merged_headers.update(headers or {})
        parts = ["curl", "-X", method.upper()]
        for k, v in merged_headers.items():
            val = "[REDACTED]" if redact_auth and _SENSITIVE_HEADER_RE.match(k) else v
            parts.extend(["-H", _shell_quote(f"{k}: {val}")])
        if body is not None:
            raw_body = json.dumps(body) if isinstance(body, (dict, list)) else str(body)
            parts.extend(["-d", _shell_quote(raw_body)])
        parts.append(_shell_quote(url))
        return " ".join(parts)

    @staticmethod
    def fromCurl(curl_command: str) -> ParsedCurlClientRequest:
        cleaned = str(curl_command or "").replace("\\\n", " ").strip()
        tokens = shlex.split(cleaned)
        if tokens and tokens[0].lower() == "curl":
            tokens = tokens[1:]
        method = "GET"
        url = ""
        headers: dict[str, str] = {}
        body: Any = None
        i = 0
        while i < len(tokens):
            tok = tokens[i]
            if tok in ("-X", "--request") and i + 1 < len(tokens):
                method = tokens[i + 1].upper()
                i += 2
                continue
            if tok in ("-H", "--header") and i + 1 < len(tokens):
                hdr = tokens[i + 1]
                if ":" in hdr:
                    k, v = hdr.split(":", 1)
                    headers[k.strip()] = v.strip()
                i += 2
                continue
            if tok in ("-d", "--data", "--data-raw", "--data-binary") and i + 1 < len(tokens):
                raw_b = tokens[i + 1]
                try:
                    body = json.loads(raw_b)
                except Exception:
                    body = raw_b
                if method == "GET":
                    method = "POST"
                i += 2
                continue
            if tok.startswith(("http://", "https://")) and not url:
                url = tok
            i += 1
        query = parseQueryString(url)
        return ParsedCurlClientRequest(method=method, url=url, headers=headers, body=body, query=query)

    def __getattr__(self, name: str) -> Any:
        parts = name.split("_")
        camel = parts[0] + "".join(p.capitalize() for p in parts[1:])
        if camel != name and camel in type(self).__dict__:
            return getattr(self, camel)
        raise AttributeError(f"{type(self).__name__!r} has no attribute {name!r}")


ApiClient = BackendClient


def createBackendClient(base_url_or_options: str | dict[str, Any] = "", **kwargs: Any) -> BackendClient:
    return BackendClient(base_url_or_options, **kwargs)


create_backend_client = createBackendClient


def createApiClient(base_url_or_options: str | dict[str, Any] = "", **kwargs: Any) -> BackendClient:
    return BackendClient(base_url_or_options, **kwargs)


create_api_client = createApiClient
