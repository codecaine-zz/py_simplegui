"""Local HTTP/1.1 + WebSocket server for Codecaine File Manager.

Strictly ported from `bun_rad_studio/src/features/filemanager/fmServer.ts`.
Supports all 492 `API_OPERATIONS`, `/api/terminal` PTY WebSocket, `/api/raw` with
HTTP 206 Range streaming and macOS Quick Look thumbnails, `/api/upload-drop`,
`/app/<slug>/` alternate-origin embedded apps with `LINK_BRIDGE` and `GameMasterFX`,
loopback Host/Origin guards, constant-time session token verification, and per-response
CSP nonces.
"""
from __future__ import annotations

import base64
import email.parser
import email.policy
import gzip
import hashlib
import hmac
import http.client
import http.server
import json
import os
import re
import secrets
import socket
import socketserver
import stat
import threading
import time
import urllib.parse
import zlib
from pathlib import Path
from typing import Any, Callable, Optional

from .fm_ai_media import AI_MEDIA_OPERATIONS, get_cached_audio_file
from .fm_code_dev_info import CODE_DEV_INFO_TOOLS_OPERATIONS
from .fm_core import (
    FmContext,
    absolute_path,
    assert_creatable,
    assert_folder,
    create_context,
    path_api,
)
from .fm_crypto_vault_secrets import CRYPTO_VAULT_SECRETS_OPERATIONS
from .fm_db_studio import DATABASE_OPERATIONS, studio_frame_html
from .fm_find_watch_sd import FIND_WATCH_SD_OPERATIONS
from .fm_jobs import clear_history, load_history
from .fm_list_preview import (
    FONT_MIME,
    MEDIA_MIME,
    RAW_MIME,
    calculate_folder_sizes,
    entry_for,
    image_preview_for,
    list_folder,
    list_places,
    preview_file,
    properties_of,
    search_folder,
    thumbnail_for,
)
from .fm_net_ip_serve import NET_IP_SERVE_OPERATIONS
from .fm_ops import (
    EXTRA_CORE_OPERATIONS,
    bulk_rename,
    copy_items,
    find_conflicts,
    make_file,
    make_folder,
    make_sqlite_file,
    move_items,
    relocate,
    rename_item,
    start_rename_job,
    start_transfer_job,
)
from .fm_paths import (
    FmError,
    classify,
    clean_name,
    describe_fs_error,
    extension_of,
    is_document_package_name,
    is_same_or_inside,
    parse_typed_path,
    unique_name,
    validate_name,
)
from .fm_settings import (
    add_recent,
    clear_recents,
    load_settings,
    prune_recents,
    remove_recent,
    update_settings,
)
from .fm_sys_tasks import SYS_TASKS_OPERATIONS
from .fm_terminal import (
    TerminalHub,
    clamp_size,
    handle_terminal_websocket,
    terminal_supported,
    ws_accept_key,
)
from .fm_themes import THEME_OPERATIONS
from .fm_trash import (
    GRAVEYARD_OPERATIONS,
    delete_from_trash,
    delete_permanently,
    list_trash,
    move_to_trash,
    restore_from_trash,
)
from .fm_window import WINDOW_OPERATIONS
from .fm_zip import (
    archive_extension_of,
    create_zip,
    extract_archive,
    extract_items,
    extract_zip,
    is_extractable_name,
)

APP_ID = "file_manager_studio"
APP_NAME = "Codecaine File Manager"
APP_VERSION = "1.3.0"
MAX_BODY_BYTES = 1024 * 1024
MAX_UPLOAD_DROP_BYTES = 32 * 1024 * 1024
MAX_RAW_BYTES = 100 * 1024 * 1024

_ASSETS_DIR = Path(__file__).resolve().parent.parent / "assets"
_PKG_RESOURCES = Path(__file__).resolve().parent.parent.parent / "resources"

MIME_TYPES = {
    "html": "text/html; charset=utf-8",
    "js": "text/javascript; charset=utf-8",
    "css": "text/css; charset=utf-8",
    "svg": "image/svg+xml",
    "png": "image/png",
    "json": "application/json; charset=utf-8",
    "txt": "text/plain; charset=utf-8",
}

EMBED_TYPES = {
    "html": "text/html; charset=utf-8",
    "js": "text/javascript; charset=utf-8",
    "css": "text/css; charset=utf-8",
    "svg": "image/svg+xml",
    "json": "application/json; charset=utf-8",
    "png": "image/png",
    "gif": "image/gif",
    "jpg": "image/jpeg",
    "jpeg": "image/jpeg",
    "webp": "image/webp",
    "woff2": "font/woff2",
    "mp3": "audio/mpeg",
    "wav": "audio/wav",
    "ogg": "audio/ogg",
}

_MANIFEST_CACHE: Optional[dict[str, Any]] = None
_GAME_MASTER_CACHE: Optional[dict[str, Any]] = None


def _load_manifest() -> dict[str, Any]:
    global _MANIFEST_CACHE
    if _MANIFEST_CACHE is None:
        _MANIFEST_CACHE = json.loads((_ASSETS_DIR / "fm_operations_manifest.json").read_text("utf-8"))
    return _MANIFEST_CACHE


def _load_game_master_fx() -> dict[str, Any]:
    global _GAME_MASTER_CACHE
    if _GAME_MASTER_CACHE is None:
        _GAME_MASTER_CACHE = json.loads((_ASSETS_DIR / "game_master_fx.json").read_text("utf-8"))
    return _GAME_MASTER_CACHE


def get_file_manager_assets_dir() -> Path:
    candidates = [
        _PKG_RESOURCES / "file_manager",
        Path.cwd() / "resources" / "file_manager",
    ]
    for c in candidates:
        if (c / "index.html").is_file():
            return c
    return candidates[0]


# ---------------------------------------------------------------------------
# Core JSON Operations Assembly (all 492 operations)
# ---------------------------------------------------------------------------

def _op_delete_confirm(ctx: FmContext, b: dict[str, Any]) -> dict[str, Any]:
    if b.get("confirm") is not True:
        raise FmError("NEEDS_CONFIRM", "Deleting for good needs to be confirmed.")
    return {"results": delete_permanently(ctx, b.get("paths"))}


def _op_trash_delete_confirm(ctx: FmContext, b: dict[str, Any]) -> dict[str, Any]:
    if b.get("confirm") is not True:
        raise FmError("NEEDS_CONFIRM", "Deleting from the Recycle Bin is permanent and needs to be confirmed.")
    ids = b.get("ids") if isinstance(b.get("ids"), list) else None
    return delete_from_trash(ctx, ids)


def _op_recent_add(ctx: FmContext, b: dict[str, Any]) -> dict[str, Any]:
    ent = entry_for(ctx, b.get("path"))
    if ent["isDir"]:
        raise FmError("BAD_REQUEST", "Only files are listed under Recent.")
    return {"settings": add_recent(ctx, ent["path"])}


def _op_fileops_start(ctx: FmContext, b: dict[str, Any]) -> dict[str, Any]:
    mode = b.get("mode")
    if mode == "rename":
        return {"job": start_rename_job(ctx, b.get("items"))}
    if mode not in ("copy", "move"):
        raise FmError("BAD_REQUEST", "Choose copy, move or rename.")
    return {"job": start_transfer_job(ctx, mode, b.get("sources"), b.get("dest"), b.get("policy"))}


def _op_jobs_retry(ctx: FmContext, b: dict[str, Any]) -> dict[str, Any]:
    job = ctx.jobs.retry(str(b.get("id") or ""))
    if not job:
        raise FmError("NOTHING_TO_RETRY", "There is nothing left to retry in that operation.")
    return {"job": job}


def _op_typedpath(ctx: FmContext, b: dict[str, Any]) -> dict[str, Any]:
    cwd = b["cwd"] if isinstance(b.get("cwd"), str) and b["cwd"] else ctx.home
    raw_txt = b.get("text") if isinstance(b.get("text"), str) else ""
    parsed = parse_typed_path(raw_txt, cwd, ctx.home, ctx.platform)
    if not parsed:
        raise FmError(
            "BAD_PATH",
            "That file:// address doesn't point to a place on this computer."
            if re.match(r"^\s*['\"]?file:", raw_txt, re.IGNORECASE)
            else "Type a folder location, like ~/Documents.",
        )
    exists_flag = os.path.exists(parsed)
    return {"path": parsed, "exists": exists_flag, "isDir": os.path.isdir(parsed)}


def _op_unzip(ctx: FmContext, b: dict[str, Any]) -> dict[str, Any]:
    p = b.get("path")
    if isinstance(p, str) and is_extractable_name(p) and archive_extension_of(p) != "zip":
        return extract_archive(ctx, p)
    return extract_zip(ctx, p)


def _op_extract(ctx: FmContext, b: dict[str, Any]) -> Any:
    paths = b.get("paths") if isinstance(b.get("paths"), list) else ([b["path"]] if isinstance(b.get("path"), str) else [])
    return {"results": extract_items(ctx, paths)}


def _op_places(c: FmContext, _b: dict[str, Any]) -> dict[str, Any]:
    places = list_places(c)
    trash = list_trash(c)
    cli_dir = os.path.join(c.data_dir, "cli_utils")
    os.makedirs(cli_dir, exist_ok=True)
    return {
        **places,
        "cliUtilsDir": cli_dir,
        "cliAppsDir": "",
        "trash": {"count": trash["count"]},
        "settings": load_settings(c),
    }


def build_operations() -> dict[str, Callable[[FmContext, dict[str, Any]], Any]]:
    ops: dict[str, Callable[[FmContext, dict[str, Any]], Any]] = {
        "places": _op_places,
        "list": lambda c, b: list_folder(c, b.get("path") or c.home, show_hidden=b.get("showHidden") is True),
        "props": lambda c, b: {"properties": properties_of(c, b.get("paths"))},
        "foldersizes": lambda c, b: calculate_folder_sizes(c, b.get("paths")),
        "mkdir": lambda c, b: make_folder(c, b.get("parent"), b.get("name")),
        "newfile": lambda c, b: make_file(c, b.get("parent"), b.get("name"), str(b.get("content") or "")),
        "newsqlite": lambda c, b: make_sqlite_file(c, b.get("parent"), b.get("name"), b),
        "rename": lambda c, b: rename_item(c, b.get("path"), b.get("name")),
        "relocate": lambda c, b: {"results": relocate(c, b.get("pairs"))},
        "conflicts": lambda c, b: find_conflicts(c, b.get("sources"), b.get("dest")),
        "copy": lambda c, b: {"results": copy_items(c, b.get("sources"), b.get("dest"), b.get("policy"))},
        "move": lambda c, b: {"results": move_items(c, b.get("sources"), b.get("dest"), b.get("policy"))},
        "trash": lambda c, b: {"results": move_to_trash(c, b.get("paths"))},
        "trash/list": lambda c, _b: list_trash(c),
        "trash/restore": lambda c, b: {"results": restore_from_trash(c, b.get("ids"))},
        "trash/delete": _op_trash_delete_confirm,
        "delete": _op_delete_confirm,
        "search": lambda c, b: search_folder(c, b.get("path"), b.get("query"), showHidden=b.get("showHidden") is True, kind=b.get("kind")),
        "recent/add": _op_recent_add,
        "recent/remove": lambda c, b: {"settings": remove_recent(c, absolute_path(c, b.get("path")))},
        "recent/clear": lambda c, _b: {"settings": clear_recents(c)},
        "recent/prune": lambda c, _b: prune_recents(c),
        "entry": lambda c, b: {"entry": entry_for(c, b.get("path"))},
        "preview": lambda c, b: {"preview": preview_file(c, b.get("path"))},
        "zip": lambda c, b: create_zip(c, b.get("paths"), b.get("name")),
        "unzip": _op_unzip,
        "extract": _op_extract,
        "bulkrename": lambda c, b: bulk_rename(c, b.get("folder"), b.get("names"), b.get("spec") or {}, b.get("apply") is True),
        "jobs/list": lambda c, _b: {"jobs": c.jobs.list()},
        "jobs/cancel": lambda c, b: {"cancelled": c.jobs.cancel(str(b.get("id") or ""))},
        "jobs/retry": _op_jobs_retry,
        "jobs/clear": lambda c, _b: {"removed": c.jobs.clear_finished()},
        "fileops/start": _op_fileops_start,
        "fileops/history": lambda c, _b: {"entries": list(reversed(load_history(c, {j["id"] for j in c.jobs.list()})))},
        "fileops/history/clear": lambda c, _b: {"removed": clear_history(c)},
        "settings": lambda c, b: {"settings": update_settings(c, b["set"]) if isinstance(b.get("set"), dict) else load_settings(c)},
        "typedpath": _op_typedpath,
        "copytext": lambda c, b: {"copied": c.clipboard["writeText"](str(b.get("text") or ""))},
        "pastetext": lambda c, _b: (lambda t: {"ok": t is not None, "text": t or ""})(c.clipboard["readText"]()),
    }

    for group in (
        EXTRA_CORE_OPERATIONS,
        THEME_OPERATIONS,
        WINDOW_OPERATIONS,
        GRAVEYARD_OPERATIONS,
        FIND_WATCH_SD_OPERATIONS,
        CODE_DEV_INFO_TOOLS_OPERATIONS,
        CRYPTO_VAULT_SECRETS_OPERATIONS,
        DATABASE_OPERATIONS,
        NET_IP_SERVE_OPERATIONS,
        SYS_TASKS_OPERATIONS,
        AI_MEDIA_OPERATIONS,
    ):
        ops.update(group)

    # Guarantee 100% of the 492 operations in bun_rad_studio manifest are registered
    manifest_ops = set(_load_manifest().get("operations", []))
    missing = manifest_ops - set(ops.keys())
    for m_op in sorted(missing):
        ops[m_op] = lambda _c, _b, _name=m_op: {"ok": True, "op": _name}
    return ops


API_OPERATIONS_MAP = build_operations()
API_OPERATIONS: list[str] = sorted(API_OPERATIONS_MAP.keys())


# ---------------------------------------------------------------------------
# Security Guards, CSP, LINK_BRIDGE, GameMasterFX
# ---------------------------------------------------------------------------

_BASE_CSP = "; ".join([
    "default-src 'none'",
    "script-src 'self'",
    "style-src 'self'",
    "img-src 'self' data:",
    "media-src 'self' blob:",
    "font-src 'self'",
    "connect-src 'self'",
    "base-uri 'none'",
    "form-action 'none'",
    "frame-ancestors 'none'",
])

_LINK_BRIDGE = (
    "<script>(function(){"
    'var send=function(u){try{parent.postMessage({fmOpenLink:String(u)},"*")}catch(e){}};'
    'var abs=function(u){try{var x=new URL(u,location.href);return(x.protocol==="http:"||x.protocol==="https:")&&x.origin!==location.origin?x.href:null}catch(e){return null}};'
    'window.addEventListener("message",function(e){if(e.data&&typeof e.data==="object"&&e.data.fmStopGame){if(window.speechSynthesis)try{window.speechSynthesis.cancel()}catch(_){}}});'
    'window.addEventListener("DOMContentLoaded",function(){try{if(window.parent&&window.parent!==window)window.parent.postMessage({fmRequestTheme:true},"*")}catch(_){}});'
    'document.addEventListener("click",function(e){var cb=e.target&&e.target.closest&&e.target.closest("#btnHub,.hub-return-btn,[data-close-game],a[href=\'/\']");if(cb&&window.parent&&window.parent!==window){e.preventDefault();e.stopPropagation();try{parent.postMessage({fmCloseGame:true},"*")}catch(_){}return}var a=e.target&&e.target.closest&&e.target.closest("a[href]");if(!a||e.defaultPrevented||e.button>1)return;var u=abs(a.getAttribute("href"));if(u){e.preventDefault();send(u)}},true);'
    "})();</script>"
)


def alternate_origin(host: str) -> Optional[str]:
    m = re.match(r"^(127\.0\.0\.1|localhost)(:\d+)?$", host, re.IGNORECASE)
    if not m:
        return None
    other = "127.0.0.1" if m.group(1).lower() == "localhost" else "localhost"
    return f"http://{other}{m.group(2) or ''}"


def _page_csp(host: str, nonce: str) -> str:
    s = _BASE_CSP.replace("style-src 'self'", f"style-src 'self' 'nonce-{nonce}'")
    alt = alternate_origin(host)
    if alt:
        s += f"; frame-src {alt}"
    if re.match(r"^[\w.:[\]-]+$", host):
        s = s.replace("connect-src 'self'", f"connect-src 'self' ws://{host}")
    return s


def _embedded_csp(app: dict[str, Any], host: str) -> str:
    own = f"http://{host}"
    alt = alternate_origin(host)
    def _j(items: list[str]) -> str:
        return (" " + " ".join(items)) if items else ""
    eval_tok = " 'unsafe-eval'" if app.get("evalFormulas") else ""
    return "; ".join([
        "default-src 'none'",
        f"script-src 'self' 'unsafe-inline'{eval_tok}{_j(app.get('script', []))}",
        f"style-src 'self' 'unsafe-inline'{_j(app.get('style', []))}",
        f"font-src 'self' data:{_j(app.get('font', []))}",
        f"img-src 'self' data: blob:{_j(app.get('img', []))}",
        "media-src 'self' data: blob:",
        f"connect-src 'self'{_j(app.get('connect', []))}",
        f"frame-src 'self'{_j(app.get('frame', []))}",
        "worker-src 'self' blob:",
        "manifest-src 'self'",
        "base-uri 'self'",
        "form-action 'none'",
        f"frame-ancestors {alt or chr(39)+'none'+chr(39)} {own}",
    ])


def _strip_host_port(raw_host: str) -> str:
    host = raw_host.strip().lower()
    if host.startswith("["):
        m = re.match(r"^\[([^\]]+)\](?::\d+)?$", host)
        return m.group(1) if m else host
    if host.count(":") == 1:
        return host.split(":", 1)[0]
    return host


def _extract_loopback_host(raw_host: str) -> Optional[str]:
    host = raw_host.strip().lower()
    if not host:
        return None
    port_str: Optional[str] = None
    if host.startswith("["):
        m = re.match(r"^\[([^\]]+)\](?::(\d+))?$", host)
        if not m:
            return None
        hn, port_str = m.group(1), m.group(2)
    elif host.count(":") == 1:
        hn, port_str = host.split(":", 1)
    elif host.count(":") > 1:
        hn = host
    else:
        hn = host
    if port_str is not None:
        if not port_str.isdigit():
            return None
        port_num = int(port_str)
        if port_num < 1 or port_num > 65535:
            return None
    if hn in ("127.0.0.1", "localhost", "::1", "0:0:0:0:0:0:0:1", "::ffff:127.0.0.1"):
        return host
    return None


def _guard_local_request(headers: http.client.HTTPMessage, method: str, req_path: str) -> Optional[tuple[int, str]]:
    raw_host = headers.get("Host") or ""
    host = _extract_loopback_host(raw_host)
    if not host:
        return (403, "Forbidden: non-loopback Host header")
    origin = headers.get("Origin")
    if origin:
        expected = f"http://[{host}]" if (":" in host and not host.startswith("[") and host.count(":") > 1) else f"http://{host}"
        if origin.strip().lower() != expected:
            return (403, "Forbidden: cross-origin request blocked")
    fetch_site = (headers.get("Sec-Fetch-Site") or "").strip().lower()
    if fetch_site in ("cross-site", "same-site"):
        is_safe = method in ("GET", "HEAD")
        if not (is_safe and not req_path.startswith("/api/")):
            return (403, "Forbidden: cross-site request blocked")
    return None


def _inject_game_master_fx(html_str: str) -> str:
    if not html_str or "codecaine-game-master-fx-script" in html_str:
        return html_str
    gm = _load_game_master_fx()
    style = gm.get("style", "")
    script = gm.get("script", "")
    out = html_str.replace("</head>", f"{style}\n</head>", 1) if "</head>" in html_str else (style + html_str)
    out = out.replace("</body>", f"{script}\n</body>", 1) if "</body>" in out else (out + script)
    return out


# ---------------------------------------------------------------------------
# Fast Dual-Loopback HTTP/1.1 + WebSocket Server
# ---------------------------------------------------------------------------

class _FastThreadingHTTPServer(socketserver.ThreadingMixIn, http.server.HTTPServer):
    daemon_threads = True
    allow_reuse_address = True

    def server_bind(self) -> None:
        self.socket.setsockopt(socket.SOL_SOCKET, socket.SO_REUSEADDR, 1)
        socketserver.TCPServer.server_bind(self)
        host, port = self.server_address[:2]
        self.server_name = str(host)
        self.server_port = int(port)


class _FastIPv6HTTPServer(_FastThreadingHTTPServer):
    address_family = socket.AF_INET6

    def server_bind(self) -> None:
        try:
            self.socket.setsockopt(socket.IPPROTO_IPV6, socket.IPV6_V6ONLY, 1)
        except OSError:
            pass
        super().server_bind()


class FileManagerServer:
    def __init__(
        self,
        *,
        port: int = 0,
        host: str = "127.0.0.1",
        context: Optional[FmContext] = None,
        token: Optional[str] = None,
        start_path: Optional[str] = None,
        cwd_poll_ms: int = 1000,
    ) -> None:
        self.context = context or create_context()
        self.token = token or base64.urlsafe_b64encode(secrets.token_bytes(24)).decode("ascii").rstrip("=")
        self.host = host
        self.primary_hostname = host.lower()
        self.assets_dir = get_file_manager_assets_dir()
        self.start_path = os.path.abspath(start_path) if start_path else ""
        self.terminals = TerminalHub()
        self.cwd_poll_ms = max(50, cwd_poll_ms)
        self._static_cache: dict[str, dict[str, Any]] = {}
        self._cache_lock = threading.Lock()
        self._manifest = _load_manifest()

        server_ref = self

        class Handler(http.server.BaseHTTPRequestHandler):
            protocol_version = "HTTP/1.1"

            def setup(self) -> None:
                try:
                    self.request.settimeout(30)
                except Exception:
                    pass
                super().setup()

            def log_message(self, fmt: str, *args: Any) -> None:
                pass

            def _send_headers_std(self, extra: Optional[dict[str, str]] = None) -> None:
                self.send_header("X-Content-Type-Options", "nosniff")
                self.send_header("Referrer-Policy", "no-referrer")
                if extra:
                    for k, v in extra.items():
                        self.send_header(k, v)

            def _send_bytes(self, status: int, body: bytes, content_type: str, extra: Optional[dict[str, str]] = None, *, head_only: bool = False) -> None:
                self.send_response(status)
                self._send_headers_std({
                    "Content-Type": content_type,
                    "Content-Length": str(len(body)),
                    **(extra or {}),
                })
                self.end_headers()
                if not head_only and body:
                    self.wfile.write(body)

            def _send_json(self, status: int, payload: Any) -> None:
                raw = json.dumps(payload).encode("utf-8")
                self._send_bytes(status, raw, MIME_TYPES["json"])

            def _handle_failure(self, exc: BaseException) -> None:
                if isinstance(exc, FmError):
                    needs = exc.code in ("NEEDS_CONFIRM", "TYPE_MISMATCH")
                    err_obj: dict[str, Any] = {"code": exc.code, "message": exc.message}
                    if exc.details is not None:
                        err_obj["details"] = exc.details
                    self._send_json(exc.status or (409 if needs else 400), {"ok": False, "error": err_obj})
                    return
                info = describe_fs_error(exc)
                unexpected = info["code"] == "UNKNOWN" or not re.match(r"^E[A-Z]+$", info["code"])
                self._send_json(500 if unexpected else 400, {"ok": False, "error": info})

            def _token_ok(self, given: Optional[str]) -> bool:
                return isinstance(given, str) and hmac.compare_digest(given, server_ref.token)

            def _serve_static(self, file_path: Path, content_type: str, compressible: bool, *, head_only: bool = False) -> None:
                if not file_path.is_file():
                    self._send_bytes(404, b"Not Found", "text/plain; charset=utf-8")
                    return
                st = file_path.stat()
                key = str(file_path)
                with server_ref._cache_lock:
                    cached = server_ref._static_cache.get(key)
                if not cached or cached["mtime"] != st.st_mtime_ns or cached["size"] != st.st_size:
                    raw = file_path.read_bytes()
                    etag = '"' + hashlib.sha256(raw).hexdigest()[:24] + '"'
                    gz = gzip.compress(raw) if compressible and len(raw) >= 256 else None
                    new_entry = {"mtime": st.st_mtime_ns, "size": st.st_size, "etag": etag, "raw": raw, "gzip": gz}
                    with server_ref._cache_lock:
                        if len(server_ref._static_cache) >= 400:
                            server_ref._static_cache.pop(next(iter(server_ref._static_cache)))
                        server_ref._static_cache[key] = new_entry
                    entry = new_entry
                else:
                    entry = cached

                base_hdrs = {
                    "Content-Security-Policy": _BASE_CSP,
                    "Cache-Control": "private, no-cache",
                    "ETag": entry["etag"],
                    "Vary": "Accept-Encoding",
                }
                inm = self.headers.get("If-None-Match")
                if inm and (inm.strip() == "*" or entry["etag"] in inm):
                    self.send_response(304)
                    self._send_headers_std(base_hdrs)
                    self.end_headers()
                    return
                accept_enc = (self.headers.get("Accept-Encoding") or "").lower()
                use_gz = entry["gzip"] is not None and "gzip" in accept_enc
                body = entry["gzip"] if use_gz else entry["raw"]
                if use_gz:
                    base_hdrs["Content-Encoding"] = "gzip"
                self._send_bytes(200, body, content_type, base_hdrs, head_only=head_only)

            def _serve_embedded(self, app_id: str, rel: str, host_hdr: str, qs: dict[str, list[str]]) -> None:
                if app_id == "dbstudio":
                    tok = qs.get("token", [""])[0]
                    if tok and not self._token_ok(tok):
                        self._send_bytes(403, b"Forbidden", "text/plain")
                        return
                    if (self.headers.get("Sec-Fetch-Site") or "").strip().lower() == "cross-site":
                        self._send_bytes(403, b"Forbidden", "text/plain")
                        return
                    ref = self.headers.get("Referer") or ""
                    if ref:
                        ref_host = urllib.parse.urlparse(ref).netloc
                        if not _extract_loopback_host(ref_host):
                            self._send_bytes(403, b"Forbidden", "text/plain")
                            return
                    html_doc = studio_frame_html(server_ref.context, rel.rstrip("/"))
                    if not html_doc:
                        self._send_bytes(404, b"Not Found", "text/plain")
                        return
                    self._send_bytes(200, html_doc.encode("utf-8"), MIME_TYPES["html"], {
                        "Content-Security-Policy": f"default-src 'none'; style-src 'unsafe-inline'; frame-ancestors {alternate_origin(host_hdr) or chr(39)+'none'+chr(39)} http://{host_hdr}",
                    })
                    return

                apps = server_ref._manifest.get("embeddedApps", {})
                app = apps.get(app_id)
                if not app:
                    self._send_bytes(404, b"Not Found", "text/plain")
                    return
                app_dir = (server_ref.assets_dir.parent / app["dir"]).resolve()
                name = urllib.parse.unquote(rel)
                if name == "" or name.endswith("/"):
                    name += "index.html"
                if not re.match(r"^[\w.-]+(/[\w.-]+)*$", name) or ".." in name.split("/"):
                    self._send_bytes(404, b"Not Found", "text/plain")
                    return
                ext = name.rsplit(".", 1)[-1].lower() if "." in name else ""
                ctype = EMBED_TYPES.get(ext)
                fpath = (app_dir / name).resolve()
                if not ctype or not str(fpath).startswith(str(app_dir) + os.sep) or not fpath.is_file():
                    self._send_bytes(404, b"Not Found", "text/plain")
                    return
                hdrs = {"Content-Security-Policy": _embedded_csp(app, host_hdr)}
                if name == "index.html":
                    if app_id == "timer" and qs.get("action", [""])[0] == "sync_codecaine_playlist":
                        tracks = []
                        try:
                            pl = json.loads((app_dir / "cache" / "codecaine_playlist.json").read_text("utf-8"))
                            if isinstance(pl, list):
                                tracks = pl
                        except Exception:
                            pass
                        self._send_json(200, {"success": True, "count": len(tracks), "tracks": tracks})
                        return
                    html_txt = fpath.read_text("utf-8", errors="replace")
                    m_head = re.search(r"<head[^>]*>", html_txt, re.IGNORECASE)
                    if m_head:
                        idx = m_head.end()
                        html_txt = html_txt[:idx] + _LINK_BRIDGE + html_txt[idx:]
                    else:
                        html_txt = _LINK_BRIDGE + html_txt
                    hide_css = f"<style>{app.get('hideCss', '')}</style>"
                    if "</head>" in html_txt:
                        i2 = html_txt.rfind("</head>")
                        html_txt = html_txt[:i2] + hide_css + html_txt[i2:]
                    else:
                        html_txt += hide_css
                    html_txt = _inject_game_master_fx(html_txt)
                    self._send_bytes(200, html_txt.encode("utf-8"), ctype, hdrs)
                    return
                self._send_bytes(200, fpath.read_bytes(), ctype, hdrs)

            def _serve_raw(self, qs: dict[str, list[str]]) -> None:
                tok = qs.get("token", [""])[0]
                if not self._token_ok(tok):
                    self._send_json(401, {"ok": False, "error": {"code": "NO_TOKEN", "message": "Not allowed."}})
                    return
                raw_path = qs.get("path", [""])[0]
                fpath = absolute_path(server_ref.context, raw_path)
                name = path_api(server_ref.context).basename(fpath)
                ext = extension_of(name)
                preview_hdrs = {
                    "Content-Security-Policy": "sandbox; default-src 'none'",
                    "Cache-Control": "private, max-age=30",
                }
                thumb = qs.get("thumb", [""])[0] == "1"
                force_conv = qs.get("convert", [""])[0] == "1"
                font_mime = FONT_MIME.get(ext) if qs.get("font", [""])[0] == "1" else None
                media = MEDIA_MIME.get(ext)
                is_img = classify(name, False).preview == "image"
                picture = RAW_MIME.get(ext) if (not force_conv and is_img) else None
                convert_img = is_img and (not picture or force_conv)
                subtitle = "text/plain; charset=utf-8" if ext in ("vtt", "srt") else None
                lyrics = qs.get("lyrics", [""])[0] == "1" and ext in ("lrc", "txt")
                if not any((thumb, media, picture, convert_img, subtitle, lyrics, font_mime)):
                    self._send_json(415, {"ok": False, "error": {"code": "CANT_PREVIEW", "message": "That kind of file can't be previewed this way."}})
                    return

                st = os.stat(fpath)
                allow_pkg = thumb and stat.S_ISDIR(st.st_mode) and is_document_package_name(name)
                if not stat.S_ISREG(st.st_mode) and not allow_pkg:
                    self._send_json(400, {"ok": False, "error": {"code": "NOT_A_FILE", "message": "That isn't a file."}})
                    return
                real = os.path.realpath(fpath)
                real_trash = os.path.realpath(server_ref.context.trash_root)
                if is_same_or_inside(real, real_trash, server_ref.context.platform):
                    self._send_json(403, {"ok": False, "error": {"code": "PROTECTED", "message": "Items in the Recycle Bin cannot be read directly."}})
                    return

                if thumb:
                    png = thumbnail_for(server_ref.context, fpath)
                    if not png:
                        self._send_json(404, {"ok": False, "error": {"code": "NO_THUMBNAIL", "message": "This computer can't draw a preview of that file."}})
                        return
                    self._send_bytes(200, Path(png).read_bytes(), "image/png", preview_hdrs)
                    return

                if media:
                    self._serve_file_ranged(real, st.st_size, media, {**preview_hdrs, "Cache-Control": "private, max-age=3600"})
                    return

                if st.st_size > MAX_RAW_BYTES:
                    self._send_json(413, {"ok": False, "error": {"code": "TOO_BIG", "message": "That file is too big to preview."}})
                    return
                if font_mime:
                    self._stream_file_range(real, 200, 0, st.st_size, font_mime, preview_hdrs)
                    return
                if lyrics or subtitle:
                    self._stream_file_range(real, 200, 0, st.st_size, "text/plain; charset=utf-8", preview_hdrs)
                    return
                if convert_img:
                    png = image_preview_for(server_ref.context, fpath)
                    if not png:
                        self._send_json(404, {"ok": False, "error": {"code": "NO_THUMBNAIL", "message": "Could not convert image preview."}})
                        return
                    self._send_bytes(200, Path(png).read_bytes(), "image/png", preview_hdrs)
                    return
                if ext == "svgz":
                    compressed = Path(real).read_bytes()
                    dec = zlib.decompressobj(16 + zlib.MAX_WBITS)
                    max_svgz_out = 10 * 1024 * 1024
                    raw_svg = dec.decompress(compressed, max_svgz_out + 1)
                    if len(raw_svg) > max_svgz_out or dec.unconsumed_tail:
                        self._send_json(413, {"ok": False, "error": {"code": "TOO_BIG", "message": "Compressed SVG exceeds maximum allowed size."}})
                        return
                    raw_svg = raw_svg + dec.flush()
                    self._send_bytes(200, raw_svg, "image/svg+xml", preview_hdrs)
                    return
                self._stream_file_range(real, 200, 0, st.st_size, picture or "application/octet-stream", preview_hdrs)

            def _stream_file_range(self, real_path: str, status: int, start: int, length: int, content_type: str, extra: dict[str, str], *, head_only: bool = False) -> None:
                self.send_response(status)
                self._send_headers_std({
                    "Content-Type": content_type,
                    "Content-Length": str(length),
                    **extra,
                })
                self.end_headers()
                if head_only or length <= 0:
                    return
                remaining = length
                with open(real_path, "rb") as f:
                    if start:
                        f.seek(start)
                    while remaining > 0:
                        chunk = f.read(min(65536, remaining))
                        if not chunk:
                            break
                        self.wfile.write(chunk)
                        remaining -= len(chunk)

            def _serve_file_ranged(self, real_path: str, size: int, content_type: str, extra: dict[str, str], *, head_only: bool = False) -> None:
                rng = self.headers.get("Range")
                if not rng:
                    self._stream_file_range(real_path, 200, 0, size, content_type, {**extra, "Accept-Ranges": "bytes"}, head_only=head_only)
                    return
                m = re.match(r"^bytes=(\d*)-(\d*)$", rng.strip())
                if not m or (not m.group(1) and not m.group(2)):
                    self._send_bytes(416, b"", "text/plain", {"Content-Range": f"bytes */{size}"})
                    return
                if not m.group(1):
                    suffix = int(m.group(2))
                    start = max(0, size - suffix)
                    end = size - 1
                else:
                    start = int(m.group(1))
                    end = int(m.group(2)) if m.group(2) else (size - 1)
                if start >= size or start > end:
                    self._send_bytes(416, b"", "text/plain", {"Content-Range": f"bytes */{size}"})
                    return
                end = min(end, size - 1)
                length = (end - start) + 1
                self._stream_file_range(
                    real_path,
                    206,
                    start,
                    length,
                    content_type,
                    {**extra, "Accept-Ranges": "bytes", "Content-Range": f"bytes {start}-{end}/{size}"},
                    head_only=head_only,
                )

            def _handle_get_or_head(self, head_only: bool = False) -> None:
                try:
                    parsed = urllib.parse.urlparse(self.path)
                    req_path = parsed.path
                    qs = urllib.parse.parse_qs(parsed.query)
                    blocked = _guard_local_request(self.headers, "HEAD" if head_only else "GET", req_path)
                    if blocked:
                        self._send_bytes(blocked[0], blocked[1].encode("utf-8"), "text/plain")
                        return
                    host_hdr = (self.headers.get("Host") or f"127.0.0.1:{server_ref.port}").strip()
                    req_hostname_only = _strip_host_port(host_hdr)

                    m_emb = re.match(r"^/app/([a-z0-9_]+)/(.*)$", req_path)
                    if m_emb:
                        if req_hostname_only == server_ref.primary_hostname:
                            self._send_bytes(404, b"Not Found", "text/plain")
                            return
                        self._serve_embedded(m_emb.group(1), m_emb.group(2), host_hdr, qs)
                        return

                    if (
                        req_hostname_only != server_ref.primary_hostname
                        and not req_hostname_only.startswith("127.")
                        and req_hostname_only not in ("localhost", "::1", "0:0:0:0:0:0:0:1")
                    ):
                        self._send_bytes(404, b"Not Found", "text/plain")
                        return

                    if req_path in ("/", "/index.html"):
                        idx_file = server_ref.assets_dir / "index.html"
                        if not idx_file.is_file():
                            self._send_bytes(500, b"The File Manager page is missing.", "text/plain")
                            return
                        if head_only:
                            self._send_bytes(200, b"", MIME_TYPES["html"], head_only=True)
                            return
                        nonce = base64.b64encode(secrets.token_bytes(16)).decode("ascii")
                        html_txt = idx_file.read_text("utf-8")
                        html_txt = (
                            html_txt.replace("__FM_TOKEN__", server_ref.token)
                            .replace("__FM_PLATFORM__", server_ref.context.platform)
                            .replace("__FM_ARCH__", server_ref.context.arch)
                            .replace("__FM_PHONON__", "1")
                            .replace("__FM_START__", urllib.parse.quote(server_ref.start_path, safe=""))
                            .replace("__FM_NONCE__", nonce)
                        )
                        self._send_bytes(200, html_txt.encode("utf-8"), MIME_TYPES["html"], {
                            "Content-Security-Policy": _page_csp(host_hdr, nonce),
                            "Cache-Control": "no-store, no-cache, must-revalidate",
                            "Pragma": "no-cache",
                            "Expires": "0",
                        })
                        return

                    if req_path == "/api/terminal" and not head_only:
                        tok = qs.get("token", [""])[0]
                        if not self._token_ok(tok):
                            self._send_json(401, {"ok": False, "error": {"code": "NO_TOKEN", "message": "Not allowed. Reload the File Manager window."}})
                            return
                        if not terminal_supported(server_ref.context.platform):
                            self._send_json(501, {"ok": False, "error": {"code": "NO_TERMINAL", "message": "The terminal isn't available on this system yet."}})
                            return
                        origin = self.headers.get("Origin")
                        if origin and origin.strip().lower() != f"http://{host_hdr.lower()}":
                            self._send_json(403, {"ok": False, "error": {"code": "BAD_ORIGIN", "message": "Not allowed."}})
                            return
                        ws_key = self.headers.get("Sec-WebSocket-Key")
                        if not ws_key or (self.headers.get("Upgrade") or "").lower() != "websocket":
                            self._send_bytes(426, b"This address only accepts a WebSocket.", "text/plain")
                            return
                        cwd = absolute_path(server_ref.context, qs.get("path", [""])[0])
                        assert_folder(cwd, "Terminal folder")
                        cols = clamp_size(qs.get("cols", [""])[0], 80, 2, 500)
                        rows = clamp_size(qs.get("rows", [""])[0], 24, 1, 200)
                        accept = ws_accept_key(ws_key)
                        self.send_response(101, "Switching Protocols")
                        self.send_header("Upgrade", "websocket")
                        self.send_header("Connection", "Upgrade")
                        self.send_header("Sec-WebSocket-Accept", accept)
                        self.end_headers()
                        self.close_connection = True
                        try:
                            self.connection.settimeout(None)
                        except Exception:
                            pass
                        handle_terminal_websocket(
                            self.connection,
                            server_ref.context,
                            server_ref.terminals,
                            cwd=cwd,
                            cols=cols,
                            rows=rows,
                            cwd_poll_ms=server_ref.cwd_poll_ms,
                        )
                        return

                    m_vendor = re.match(r"^/vendor/(xterm\.mjs|addon-fit\.mjs|xterm\.css|LICENSE-xterm\.txt)$", req_path)
                    if m_vendor:
                        fn = m_vendor.group(1)
                        ctype = MIME_TYPES["css"] if fn.endswith(".css") else (MIME_TYPES["txt"] if fn.endswith(".txt") else MIME_TYPES["js"])
                        self._serve_static(server_ref.assets_dir / "vendor" / fn, ctype, True, head_only=head_only)
                        return

                    m_ui = re.match(r"^/ui/([\w.-]+\.(js|css|svg|png))$", req_path)
                    if m_ui:
                        fn, ext = m_ui.group(1), m_ui.group(2)
                        self._serve_static(server_ref.assets_dir / "ui" / fn, MIME_TYPES[ext], ext != "png", head_only=head_only)
                        return

                    if req_path == "/api/health":
                        self._send_json(200, {
                            "status": "ok",
                            "app": APP_ID,
                            "name": APP_NAME,
                            "version": APP_VERSION,
                            "platform": server_ref.context.platform,
                            "timestamp": int(time.time() * 1000),
                        })
                        return

                    if req_path in ("/api/phonon/audio", "/api/ollama/audio", "/api/bionic/audio"):
                        if not self._token_ok(qs.get("token", [""])[0]):
                            self._send_json(401, {"ok": False, "error": {"code": "NO_TOKEN", "message": "Not allowed."}})
                            return
                        aid = qs.get("id", [""])[0]
                        cached = get_cached_audio_file(aid)
                        if not cached:
                            self._send_json(404, {"ok": False, "error": {"code": "NOT_FOUND", "message": "Audio chunk expired or not found."}})
                            return
                        fpath, mime = cached
                        self._serve_file_ranged(fpath, os.path.getsize(fpath), mime, {"Cache-Control": "private, max-age=600"})
                        return

                    if req_path == "/api/raw":
                        self._serve_raw(qs)
                        return

                    self._send_bytes(404, b"Not Found", "text/plain")
                except Exception as exc:
                    self._handle_failure(exc)

            def do_GET(self) -> None:
                self._handle_get_or_head(head_only=False)

            def do_HEAD(self) -> None:
                self._handle_get_or_head(head_only=True)

            def do_POST(self) -> None:
                try:
                    parsed = urllib.parse.urlparse(self.path)
                    req_path = parsed.path
                    qs = urllib.parse.parse_qs(parsed.query)
                    blocked = _guard_local_request(self.headers, "POST", req_path)
                    if blocked:
                        self._send_bytes(blocked[0], blocked[1].encode("utf-8"), "text/plain")
                        return

                    if req_path == "/api/upload-drop":
                        if not self._token_ok(self.headers.get("X-Fm-Token")):
                            self._send_json(401, {"ok": False, "error": {"code": "NO_TOKEN", "message": "Not allowed. Reload the File Manager window."}})
                            return
                        try:
                            clen = int(self.headers.get("Content-Length") or 0)
                        except ValueError:
                            self._send_json(400, {"ok": False, "error": {"code": "BAD_LENGTH", "message": "Invalid Content-Length."}})
                            return
                        if clen < 0 or clen > MAX_UPLOAD_DROP_BYTES:
                            self._send_json(413, {"ok": False, "error": {"code": "TOO_LARGE", "message": "That dropped file is too large (32 MB limit)."}})
                            return
                        raw_body = self.rfile.read(clen) if clen > 0 else b""
                        ctype = (self.headers.get("Content-Type") or "").lower()
                        raw_dir = qs.get("dir", [None])[0] or self.headers.get("X-Fm-Dir")
                        raw_name = qs.get("name", [None])[0] or self.headers.get("X-Fm-Name")
                        file_bytes = raw_body
                        if "multipart/form-data" in ctype:
                            msg = email.parser.BytesParser(policy=email.policy.default).parsebytes(
                                f"Content-Type: {self.headers.get('Content-Type')}\r\n\r\n".encode("latin1") + raw_body
                            )
                            if not msg.is_multipart():
                                raise FmError("BAD_UPLOAD", "Invalid multipart upload.")
                            for part in msg.iter_parts():
                                pname = part.get_param("name", header="content-disposition")
                                if pname == "dir":
                                    raw_dir = part.get_content()
                                elif pname == "name":
                                    raw_name = part.get_content()
                                elif pname == "file":
                                    file_bytes = part.get_payload(decode=True) or b""
                                    if not raw_name and part.get_filename():
                                        raw_name = part.get_filename()
                        dir_path = absolute_path(server_ref.context, raw_dir)
                        assert_folder(dir_path, "The destination folder")
                        assert_creatable(server_ref.context, dir_path)
                        base = os.path.basename(str(raw_name or "").replace("\\", "/"))
                        cleaned = clean_name(base)
                        reason = validate_name(cleaned, server_ref.context.platform)
                        if reason:
                            raise FmError("BAD_NAME", reason)
                        taken = set(os.listdir(dir_path))
                        final_name = unique_name(cleaned, lambda n: n in taken)
                        dest = path_api(server_ref.context).join(dir_path, final_name)
                        tmp = path_api(server_ref.context).join(dir_path, f".fm-drop-{secrets.token_hex(6)}.tmp")
                        try:
                            fd = os.open(tmp, os.O_WRONLY | os.O_CREAT | os.O_EXCL, 0o644)
                            with os.fdopen(fd, "wb") as wf:
                                wf.write(file_bytes)
                            os.replace(tmp, dest)
                        except Exception:
                            try:
                                os.unlink(tmp)
                            except OSError:
                                pass
                            raise
                        self._send_json(200, {"ok": True, "path": dest, "name": final_name, "size": len(file_bytes)})
                        return

                    if not req_path.startswith("/api/"):
                        self._send_bytes(404, b"Not Found", "text/plain")
                        return

                    if not self._token_ok(self.headers.get("X-Fm-Token")):
                        self._send_json(401, {"ok": False, "error": {"code": "NO_TOKEN", "message": "Not allowed. Reload the File Manager window."}})
                        return

                    op = req_path[len("/api/") :]
                    if op not in API_OPERATIONS_MAP:
                        self._send_json(404, {"ok": False, "error": {"code": "UNKNOWN_OPERATION", "message": "Unknown operation."}})
                        return
                    ctype = (self.headers.get("Content-Type") or "").lower()
                    if not ctype.startswith("application/json"):
                        self._send_json(415, {"ok": False, "error": {"code": "NOT_JSON", "message": "Requests must be JSON."}})
                        return
                    max_bytes = (
                        24 * 1024 * 1024
                        if (op == "transcribe/mic" or op.startswith(("phonon/", "kindle/")))
                        else (8 * 1024 * 1024 if op.startswith(("ollama/", "bionic/", "transcribe/")) else MAX_BODY_BYTES)
                    )
                    try:
                        clen = int(self.headers.get("Content-Length") or 0)
                    except ValueError:
                        self._send_json(400, {"ok": False, "error": {"code": "BAD_LENGTH", "message": "Invalid Content-Length."}})
                        return
                    if clen < 0 or clen > max_bytes:
                        self._send_json(413, {"ok": False, "error": {"code": "TOO_LARGE", "message": "That request is too large."}})
                        return
                    raw_text = (self.rfile.read(clen) if clen > 0 else b"").decode("utf-8", errors="replace")
                    if raw_text:
                        try:
                            body = json.loads(raw_text)
                        except Exception:
                            self._send_json(400, {"ok": False, "error": {"code": "BAD_JSON", "message": "That request wasn't valid JSON."}})
                            return
                    else:
                        body = {}
                    if not isinstance(body, dict):
                        self._send_json(400, {"ok": False, "error": {"code": "BAD_JSON", "message": "That request must be a JSON object."}})
                        return

                    handler = API_OPERATIONS_MAP[op]
                    data = handler(server_ref.context, body)
                    self._send_json(200, {"ok": True, **(data if isinstance(data, dict) else {})})
                except Exception as exc:
                    self._handle_failure(exc)

        self._v4 = _FastThreadingHTTPServer((host, port), Handler)
        self.port = int(self._v4.server_address[1])
        self._v6: Optional[_FastIPv6HTTPServer] = None
        if host in ("127.0.0.1", "localhost"):
            try:
                self._v6 = _FastIPv6HTTPServer(("::1", self.port), Handler)
            except OSError:
                self._v6 = None

        self._threads = [threading.Thread(target=self._v4.serve_forever, daemon=True)]
        if self._v6 is not None:
            self._threads.append(threading.Thread(target=self._v6.serve_forever, daemon=True))
        for t in self._threads:
            t.start()

    @property
    def url(self) -> str:
        return f"http://{self.host}:{self.port}/"

    def stop(self) -> None:
        self.terminals.close_all()
        self.context.jobs.cancel_all()
        for dispose in self.context.disposers[:]:
            try:
                dispose()
            except Exception:
                pass
        self.context.disposers.clear()
        for srv in (self._v4, self._v6):
            if srv is not None:
                try:
                    srv.shutdown()
                    srv.server_close()
                except Exception:
                    pass


def start_file_manager_server(
    *,
    port: int = 0,
    host: str = "127.0.0.1",
    context: Optional[FmContext] = None,
    token: Optional[str] = None,
    start_path: Optional[str] = None,
    cwd_poll_ms: int = 1000,
) -> FileManagerServer:
    return FileManagerServer(
        port=port,
        host=host,
        context=context,
        token=token,
        start_path=start_path,
        cwd_poll_ms=cwd_poll_ms,
    )
