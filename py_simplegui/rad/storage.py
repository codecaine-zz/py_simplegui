"""Storage, persistence, file formats, archives, compression, state & cache RAD modules (100% stdlib)."""

from __future__ import annotations

import bz2
import configparser
import contextlib
import csv
import email as _email_mod
import email.message
import email.parser
import email.policy
import filecmp
import fnmatch
import gzip
import hashlib
import io
import json
import linecache
import lzma
import marshal
import mimetypes
import os
import plistlib
import re
import secrets
import shelve
import shutil
import sqlite3
import stat
import sys
import tarfile
import tempfile
import threading
import time
import zipfile
import zlib
from collections import OrderedDict
from pathlib import Path
from typing import Any, Callable, Iterator, Sequence

from ._ns import _RadModule

MAX_ZIP_ENTRY_BYTES = 64 * 1024 * 1024
MAX_ZIP_TOTAL_BYTES = 256 * 1024 * 1024
MAX_TAR_TOTAL_BYTES = 256 * 1024 * 1024
DEFAULT_MAX_DECOMPRESSED_BYTES = 64 * 1024 * 1024

_UNSAFE_KEYS = frozenset({"__proto__", "constructor", "prototype", "__class__"})
_IDENT_RE = re.compile(r"^[A-Za-z_][A-Za-z0-9_]*$")


def _load_toml_str(text: str) -> dict[str, Any]:
    if sys.version_info >= (3, 11):
        import tomllib

        return tomllib.loads(text)
    root: dict[str, Any] = {}
    curr = root
    for raw_line in text.splitlines():
        line = raw_line.strip()
        if not line or line.startswith("#"):
            continue
        if line.startswith("[") and line.endswith("]"):
            curr = root
            for part in line[1:-1].split("."):
                k = part.strip().strip('"').strip("'")
                nxt = curr.get(k)
                if not isinstance(nxt, dict):
                    nxt = {}
                    curr[k] = nxt
                curr = nxt
            continue
        if "=" not in line:
            continue
        k, v = line.split("=", 1)
        key = k.strip().strip('"').strip("'")
        vs = v.strip()
        if vs.lower() in ("true", "false"):
            val: Any = vs.lower() == "true"
        elif (vs.startswith('"') and vs.endswith('"')) or (vs.startswith("'") and vs.endswith("'")):
            val = vs[1:-1]
        elif vs.startswith("[") and vs.endswith("]"):
            try:
                val = json.loads(vs.replace("'", '"'))
            except Exception:
                val = [x.strip().strip('"').strip("'") for x in vs[1:-1].split(",") if x.strip()]
        else:
            try:
                val = float(vs) if "." in vs else int(vs)
            except ValueError:
                val = vs
        curr[key] = val
    return root


def _has_zstd() -> bool:
    try:
        from compression import zstd  # type: ignore  # Python 3.14+

        return zstd is not None
    except ImportError:
        return False


def _atomic_write_bytes(dest: Path, data: bytes, mode: int | None = None) -> int:
    dest.parent.mkdir(parents=True, exist_ok=True)
    tmp = dest.parent / f".{dest.name}.{secrets.token_hex(6)}.tmp"
    try:
        tmp.write_bytes(data)
        if mode is not None:
            try:
                os.chmod(tmp, mode)
            except OSError:
                pass
        os.replace(tmp, dest)
        return len(data)
    except Exception:
        try:
            tmp.unlink(missing_ok=True)
        except OSError:
            pass
        raise


def _safe_join(base_dir: str | Path, member_path: str) -> Path:
    if "\x00" in member_path:
        raise ValueError(f"Unsafe archive entry (null byte): {member_path!r}")
    norm = member_path.replace("\\", "/")
    if norm.startswith("/") or re.match(r"^[A-Za-z]:/", norm):
        raise ValueError(f"Unsafe absolute archive path: {member_path!r}")
    root = Path(base_dir).resolve()
    target = (root / norm).resolve()
    try:
        target.relative_to(root)
    except ValueError as exc:
        raise ValueError(f"Archive path traversal blocked (zip/tar-slip): {member_path!r}") from exc
    return target


# ===========================================================================
# 1. fileutils
# ===========================================================================


def _fu_ensure_dir(path: str | Path) -> str:
    p = Path(os.path.expanduser(str(path)))
    p.mkdir(parents=True, exist_ok=True)
    return str(p)


def _fu_format_bytes(size_bytes: int | float, decimals: int = 2) -> str:
    val = float(size_bytes)
    units = ["B", "KB", "MB", "GB", "TB", "PB"]
    for u in units:
        if abs(val) < 1024.0 or u == units[-1]:
            return f"{int(val)} B" if u == "B" else f"{val:.{decimals}f} {u}"
        val /= 1024.0
    return f"{int(size_bytes)} B"


def _fu_parse_bytes(text: str | int | float) -> int:
    if isinstance(text, (int, float)):
        return int(text)
    m = re.match(r"^\s*([0-9]+(?:\.[0-9]+)?)\s*([KMGTPE]?i?B|B)?\s*$", str(text), re.IGNORECASE)
    if not m:
        raise ValueError(f"Cannot parse byte size: {text!r}")
    num = float(m.group(1))
    unit = (m.group(2) or "B").upper().replace("IB", "B")
    mult = {"B": 1, "KB": 1024, "MB": 1024**2, "GB": 1024**3, "TB": 1024**4, "PB": 1024**5, "EB": 1024**6}
    return int(round(num * mult.get(unit, 1)))


def _fu_file_size_human(path: str | Path) -> str:
    return _fu_format_bytes(Path(os.path.expanduser(str(path))).stat().st_size)


def _fu_path_exists(path: str | Path) -> bool:
    return Path(os.path.expanduser(str(path))).exists()


def _fu_is_file(path: str | Path) -> bool:
    return Path(os.path.expanduser(str(path))).is_file()


def _fu_is_dir(path: str | Path) -> bool:
    return Path(os.path.expanduser(str(path))).is_dir()


def _fu_file_info(path: str | Path) -> dict[str, Any]:
    p = Path(os.path.expanduser(str(path))).resolve()
    st = p.lstat()
    return {
        "path": str(p),
        "name": p.name,
        "ext": p.suffix,
        "size": st.st_size,
        "size_human": _fu_format_bytes(st.st_size),
        "is_file": stat.S_ISREG(st.st_mode),
        "is_dir": stat.S_ISDIR(st.st_mode),
        "is_link": stat.S_ISLNK(st.st_mode),
        "mode": oct(stat.S_IMODE(st.st_mode)),
        "mtime": st.st_mtime,
        "ctime": st.st_ctime,
    }


def _fu_read_text(path: str | Path, encoding: str = "utf-8") -> str:
    return Path(os.path.expanduser(str(path))).read_text(encoding=encoding)


def _fu_write_file_atomic(path: str | Path, content: str | bytes, encoding: str = "utf-8") -> int:
    data = bytes(content) if isinstance(content, (bytes, bytearray)) else str(content).encode(encoding)
    return _atomic_write_bytes(Path(os.path.expanduser(str(path))), data)


def _fu_save_json(path: str | Path, data: Any, indent: int = 2) -> int:
    return _fu_write_file_atomic(path, json.dumps(data, indent=indent, default=str))


def _fu_load_json(path: str | Path, default: Any = None) -> Any:
    p = Path(os.path.expanduser(str(path)))
    if not p.exists():
        return default
    try:
        return json.loads(p.read_text(encoding="utf-8"))
    except Exception:
        if default is not None:
            return default
        raise


def _fu_read_jsonl(path: str | Path) -> list[Any]:
    p = Path(os.path.expanduser(str(path)))
    if not p.exists():
        return []
    out: list[Any] = []
    for line in p.read_text(encoding="utf-8").splitlines():
        s = line.strip()
        if s:
            out.append(json.loads(s))
    return out


def _fu_write_jsonl(path: str | Path, items: Sequence[Any]) -> int:
    text = "\n".join(json.dumps(x, default=str) for x in items) + ("\n" if items else "")
    return _fu_write_file_atomic(path, text)


def _fu_append_jsonl(path: str | Path, item: Any) -> None:
    p = Path(os.path.expanduser(str(path)))
    p.parent.mkdir(parents=True, exist_ok=True)
    with open(p, "a", encoding="utf-8") as fh:
        fh.write(json.dumps(item, default=str) + "\n")


def _fu_read_lines(path: str | Path) -> list[str]:
    return _fu_read_text(path).splitlines()


def _fu_write_lines(path: str | Path, lines: Sequence[str]) -> int:
    return _fu_write_file_atomic(path, "\n".join(str(x) for x in lines) + ("\n" if lines else ""))


def _fu_append_line(path: str | Path, line: str) -> None:
    p = Path(os.path.expanduser(str(path)))
    p.parent.mkdir(parents=True, exist_ok=True)
    with open(p, "a", encoding="utf-8") as fh:
        fh.write(f"{line}\n")


def _fu_append_lines(path: str | Path, lines: Sequence[str]) -> None:
    p = Path(os.path.expanduser(str(path)))
    p.parent.mkdir(parents=True, exist_ok=True)
    with open(p, "a", encoding="utf-8") as fh:
        for line in lines:
            fh.write(f"{line}\n")


def _fu_touch(path: str | Path) -> str:
    p = Path(os.path.expanduser(str(path)))
    p.parent.mkdir(parents=True, exist_ok=True)
    p.touch(exist_ok=True)
    return str(p)


def _fu_copy_file(src: str | Path, dst: str | Path) -> str:
    d = Path(os.path.expanduser(str(dst)))
    d.parent.mkdir(parents=True, exist_ok=True)
    return str(shutil.copy2(os.path.expanduser(str(src)), d))


def _fu_move_file(src: str | Path, dst: str | Path) -> str:
    d = Path(os.path.expanduser(str(dst)))
    d.parent.mkdir(parents=True, exist_ok=True)
    return str(shutil.move(os.path.expanduser(str(src)), str(d)))


def _fu_copy_dir(src: str | Path, dst: str | Path) -> str:
    return str(shutil.copytree(os.path.expanduser(str(src)), os.path.expanduser(str(dst)), dirs_exist_ok=True))


def _fu_remove_path(path: str | Path) -> bool:
    p = Path(os.path.expanduser(str(path)))
    if not p.exists() and not p.is_symlink():
        return False
    if p.is_dir() and not p.is_symlink():
        shutil.rmtree(p)
    else:
        p.unlink()
    return True


def _fu_make_temp_dir(prefix: str = "rad_") -> str:
    return tempfile.mkdtemp(prefix=prefix)


@contextlib.contextmanager
def _fu_with_temp_dir(prefix: str = "rad_") -> Iterator[str]:
    d = tempfile.mkdtemp(prefix=prefix)
    try:
        yield d
    finally:
        shutil.rmtree(d, ignore_errors=True)


def _fu_hash_file(path: str | Path, algo: str = "sha256") -> str:
    h = hashlib.new(algo)
    with open(os.path.expanduser(str(path)), "rb") as fh:
        for chunk in iter(lambda: fh.read(65536), b""):
            h.update(chunk)
    return h.hexdigest()


def _fu_parse_csv_string(text: str, delimiter: str = ",") -> list[list[str]]:
    return [row for row in csv.reader(io.StringIO(text.strip()), delimiter=delimiter) if row]


def _fu_format_csv_string(rows: Sequence[Sequence[Any]], delimiter: str = ",") -> str:
    buf = io.StringIO()
    writer = csv.writer(buf, delimiter=delimiter, lineterminator="\n")
    writer.writerows(rows)
    return buf.getvalue()


def _fu_csv_to_objects(text: str, delimiter: str = ",") -> list[dict[str, str]]:
    return [dict(r) for r in csv.DictReader(io.StringIO(text.strip()), delimiter=delimiter)]


def _fu_objects_to_csv(objects: Sequence[dict[str, Any]], headers: Sequence[str] | None = None, delimiter: str = ",") -> str:
    if not objects:
        return ""
    cols = list(headers) if headers else list(objects[0].keys())
    buf = io.StringIO()
    writer = csv.DictWriter(buf, fieldnames=cols, delimiter=delimiter, lineterminator="\n")
    writer.writeheader()
    writer.writerows(objects)
    return buf.getvalue()


def _fu_read_csv(path: str | Path, delimiter: str = ",") -> list[list[str]]:
    return _fu_parse_csv_string(_fu_read_text(path), delimiter=delimiter)


def _fu_write_csv(path: str | Path, rows: Sequence[Sequence[Any]], delimiter: str = ",") -> int:
    return _fu_write_file_atomic(path, _fu_format_csv_string(rows, delimiter=delimiter))


def _fu_read_csv_objects(path: str | Path, delimiter: str = ",") -> list[dict[str, str]]:
    return _fu_csv_to_objects(_fu_read_text(path), delimiter=delimiter)


def _fu_write_csv_objects(path: str | Path, objects: Sequence[dict[str, Any]], delimiter: str = ",") -> int:
    return _fu_write_file_atomic(path, _fu_objects_to_csv(objects, delimiter=delimiter))


def _fu_walk_files(root_dir: str | Path, pattern: str | None = None) -> list[str]:
    root = Path(os.path.expanduser(str(root_dir)))
    out: list[str] = []
    for p in root.rglob("*"):
        if p.is_file():
            if pattern is None or fnmatch.fnmatch(p.name, pattern) or fnmatch.fnmatch(str(p), pattern):
                out.append(str(p))
    return sorted(out)


def _fu_dir_size(root_dir: str | Path) -> int:
    total = 0
    for f in _fu_walk_files(root_dir):
        try:
            total += os.path.getsize(f)
        except OSError:
            pass
    return total


fileutils = _RadModule(
    "fileutils",
    {
        "ensure_dir": _fu_ensure_dir,
        "format_bytes": _fu_format_bytes,
        "parse_bytes": _fu_parse_bytes,
        "file_size_human": _fu_file_size_human,
        "path_exists": _fu_path_exists,
        "is_file": _fu_is_file,
        "is_dir": _fu_is_dir,
        "file_info": _fu_file_info,
        "read_text": _fu_read_text,
        "write_file_atomic": _fu_write_file_atomic,
        "write_text": _fu_write_file_atomic,
        "save_json": _fu_save_json,
        "load_json": _fu_load_json,
        "read_jsonl": _fu_read_jsonl,
        "write_jsonl": _fu_write_jsonl,
        "append_jsonl": _fu_append_jsonl,
        "read_lines": _fu_read_lines,
        "write_lines": _fu_write_lines,
        "append_line": _fu_append_line,
        "append_lines": _fu_append_lines,
        "touch": _fu_touch,
        "copy_file": _fu_copy_file,
        "move_file": _fu_move_file,
        "copy_dir": _fu_copy_dir,
        "remove_path": _fu_remove_path,
        "make_temp_dir": _fu_make_temp_dir,
        "with_temp_dir": _fu_with_temp_dir,
        "hash_file": _fu_hash_file,
        "parse_csv_string": _fu_parse_csv_string,
        "format_csv_string": _fu_format_csv_string,
        "csv_to_objects": _fu_csv_to_objects,
        "objects_to_csv": _fu_objects_to_csv,
        "read_csv": _fu_read_csv,
        "write_csv": _fu_write_csv,
        "read_csv_objects": _fu_read_csv_objects,
        "write_csv_objects": _fu_write_csv_objects,
        "walk_files": _fu_walk_files,
        "dir_size": _fu_dir_size,
    },
    category="File & Storage",
    description="Atomic JSON/JSONL/CSV/text I/O, tree walking, hashing, temp dirs, human sizes.",
    stdlib_modules=("pathlib", "shutil", "json", "csv", "hashlib", "tempfile"),
)


# ===========================================================================
# 2. fsutils (Python Stdlib Bible: filecmp, fnmatch, linecache, stat, tempfile)
# ===========================================================================


class TemporaryWorkspace:
    """Context-managed temporary directory workspace returning a `Path`."""

    def __init__(self, prefix: str = "rad_ws_") -> None:
        self.prefix = prefix
        self._td: tempfile.TemporaryDirectory[str] | None = None
        self.path: Path | None = None

    def __enter__(self) -> Path:
        self._td = tempfile.TemporaryDirectory(prefix=self.prefix)
        self.path = Path(self._td.name)
        return self.path

    def __exit__(self, *_: Any) -> None:
        if self._td is not None:
            self._td.cleanup()


fsutils = _RadModule(
    "fsutils",
    {
        "compare_files": lambda a, b, shallow=False: filecmp.cmp(str(a), str(b), shallow=shallow),
        "compare_dirs": lambda a, b: {
            "left_only": list(dc.left_only),
            "right_only": list(dc.right_only),
            "diff_files": list(dc.diff_files),
            "same_files": list(dc.same_files),
        } if (dc := filecmp.dircmp(str(a), str(b))) else {},
        "fnmatch_filter": lambda names, pat: fnmatch.filter(list(names), pat),
        "read_nth_line": lambda path, line_no: linecache.getline(str(path), int(line_no)).rstrip("\r\n"),
        "file_permissions_str": lambda path: stat.filemode(os.stat(str(path)).st_mode),
        "TemporaryWorkspace": TemporaryWorkspace,
    },
    category="File & Storage",
    description="Python Stdlib Bible file comparison, linecache, fnmatch, stat modes & workspaces.",
    stdlib_modules=("filecmp", "fnmatch", "linecache", "stat", "tempfile"),
)


# ===========================================================================
# 3. sqliteutils
# ===========================================================================


def _sql_quote_ident(name: str) -> str:
    s = str(name or "").strip()
    if not _IDENT_RE.match(s):
        raise ValueError(f"Unsafe SQL identifier: {name!r}")
    return f'"{s}"'


def _sql_open_db(path: str | Path = ":memory:") -> sqlite3.Connection:
    conn = sqlite3.connect(str(path))
    conn.row_factory = sqlite3.Row
    return conn


def _sql_close_db(conn: sqlite3.Connection) -> None:
    conn.close()


def _sql_exec(conn: sqlite3.Connection, sql: str, params: Sequence[Any] | dict[str, Any] = ()) -> sqlite3.Cursor:
    cur = conn.execute(sql, params)
    conn.commit()
    return cur


def _sql_query_all(conn: sqlite3.Connection, sql: str, params: Sequence[Any] | dict[str, Any] = ()) -> list[dict[str, Any]]:
    cur = conn.execute(sql, params)
    return [dict(row) for row in cur.fetchall()]


def _sql_query_one(conn: sqlite3.Connection, sql: str, params: Sequence[Any] | dict[str, Any] = ()) -> dict[str, Any] | None:
    cur = conn.execute(sql, params)
    row = cur.fetchone()
    return dict(row) if row is not None else None


def _sql_query_value(conn: sqlite3.Connection, sql: str, params: Sequence[Any] | dict[str, Any] = (), default: Any = None) -> Any:
    row = conn.execute(sql, params).fetchone()
    return row[0] if row is not None else default


@contextlib.contextmanager
def _sql_transaction(conn: sqlite3.Connection) -> Iterator[sqlite3.Connection]:
    try:
        yield conn
        conn.commit()
    except Exception:
        conn.rollback()
        raise


def _sql_table_exists(conn: sqlite3.Connection, table: str) -> bool:
    val = _sql_query_value(conn, "SELECT 1 FROM sqlite_master WHERE type IN ('table','view') AND name=?", (table,))
    return bool(val)


def _sql_list_tables(conn: sqlite3.Connection) -> list[str]:
    rows = conn.execute("SELECT name FROM sqlite_master WHERE type='table' AND name NOT LIKE 'sqlite_%' ORDER BY name").fetchall()
    return [str(r[0]) for r in rows]


def _sql_table_columns(conn: sqlite3.Connection, table: str) -> list[dict[str, Any]]:
    return _sql_query_all(conn, f"PRAGMA table_info({_sql_quote_ident(table)})")


def _sql_count_rows(conn: sqlite3.Connection, table: str) -> int:
    return int(_sql_query_value(conn, f"SELECT COUNT(*) FROM {_sql_quote_ident(table)}", default=0) or 0)


def _sql_create_kv_table(conn: sqlite3.Connection, table: str = "kv_store") -> None:
    qt = _sql_quote_ident(table)
    conn.execute(f"CREATE TABLE IF NOT EXISTS {qt} (k TEXT PRIMARY KEY, v TEXT NOT NULL, updated_at REAL NOT NULL)")
    conn.commit()


def _sql_set_kv(conn: sqlite3.Connection, key: str, value: Any, table: str = "kv_store") -> None:
    qt = _sql_quote_ident(table)
    conn.execute(
        f"INSERT INTO {qt} (k, v, updated_at) VALUES (?, ?, ?) ON CONFLICT(k) DO UPDATE SET v=excluded.v, updated_at=excluded.updated_at",
        (str(key), json.dumps(value, default=str), time.time()),
    )
    conn.commit()


def _sql_get_kv(conn: sqlite3.Connection, key: str, table: str = "kv_store") -> Any:
    qt = _sql_quote_ident(table)
    raw = _sql_query_value(conn, f"SELECT v FROM {qt} WHERE k=?", (str(key),))
    if raw is None:
        return None
    try:
        return json.loads(raw)
    except Exception:
        return raw


def _sql_get_kv_or(conn: sqlite3.Connection, key: str, default: Any, table: str = "kv_store") -> Any:
    val = _sql_get_kv(conn, key, table=table)
    return default if val is None else val


def _sql_has_kv(conn: sqlite3.Connection, key: str, table: str = "kv_store") -> bool:
    qt = _sql_quote_ident(table)
    return bool(_sql_query_value(conn, f"SELECT 1 FROM {qt} WHERE k=?", (str(key),)))


def _sql_increment_kv(conn: sqlite3.Connection, key: str, delta: int = 1, table: str = "kv_store") -> int:
    cur = _sql_get_kv(conn, key, table=table)
    nxt = (int(cur) if cur is not None else 0) + int(delta)
    _sql_set_kv(conn, key, nxt, table=table)
    return nxt


def _sql_delete_kv(conn: sqlite3.Connection, key: str, table: str = "kv_store") -> bool:
    qt = _sql_quote_ident(table)
    cur = conn.execute(f"DELETE FROM {qt} WHERE k=?", (str(key),))
    conn.commit()
    return cur.rowcount > 0


def _sql_list_kv(conn: sqlite3.Connection, prefix: str = "", table: str = "kv_store") -> dict[str, Any]:
    qt = _sql_quote_ident(table)
    if prefix:
        rows = conn.execute(f"SELECT k, v FROM {qt} WHERE k LIKE ?", (f"{prefix}%",)).fetchall()
    else:
        rows = conn.execute(f"SELECT k, v FROM {qt}").fetchall()
    out: dict[str, Any] = {}
    for k, v in rows:
        try:
            out[str(k)] = json.loads(v)
        except Exception:
            out[str(k)] = v
    return out


def _sql_create_json_store(conn: sqlite3.Connection, table: str = "docs") -> None:
    qt = _sql_quote_ident(table)
    conn.execute(f"CREATE TABLE IF NOT EXISTS {qt} (id TEXT PRIMARY KEY, doc TEXT NOT NULL, updated_at REAL NOT NULL)")
    conn.commit()


def _sql_save_doc(conn: sqlite3.Connection, doc_id: str, doc: dict[str, Any], table: str = "docs") -> None:
    qt = _sql_quote_ident(table)
    conn.execute(
        f"INSERT INTO {qt} (id, doc, updated_at) VALUES (?, ?, ?) ON CONFLICT(id) DO UPDATE SET doc=excluded.doc, updated_at=excluded.updated_at",
        (str(doc_id), json.dumps(doc, default=str), time.time()),
    )
    conn.commit()


def _sql_load_doc(conn: sqlite3.Connection, doc_id: str, table: str = "docs") -> dict[str, Any] | None:
    qt = _sql_quote_ident(table)
    raw = _sql_query_value(conn, f"SELECT doc FROM {qt} WHERE id=?", (str(doc_id),))
    return json.loads(raw) if raw is not None else None


def _sql_delete_doc(conn: sqlite3.Connection, doc_id: str, table: str = "docs") -> bool:
    qt = _sql_quote_ident(table)
    cur = conn.execute(f"DELETE FROM {qt} WHERE id=?", (str(doc_id),))
    conn.commit()
    return cur.rowcount > 0


def _sql_list_docs(conn: sqlite3.Connection, table: str = "docs") -> list[dict[str, Any]]:
    qt = _sql_quote_ident(table)
    rows = conn.execute(f"SELECT id, doc FROM {qt} ORDER BY id").fetchall()
    return [{"id": r[0], **json.loads(r[1])} for r in rows]


def _sql_find_docs(conn: sqlite3.Connection, predicate: Callable[[dict[str, Any]], bool], table: str = "docs") -> list[dict[str, Any]]:
    return [d for d in _sql_list_docs(conn, table=table) if predicate(d)]


def _sql_insert_row(conn: sqlite3.Connection, table: str, row: dict[str, Any]) -> int:
    qt = _sql_quote_ident(table)
    cols = ", ".join(_sql_quote_ident(k) for k in row.keys())
    qs = ", ".join("?" for _ in row)
    cur = conn.execute(f"INSERT INTO {qt} ({cols}) VALUES ({qs})", tuple(row.values()))
    conn.commit()
    return int(cur.lastrowid or 0)


def _sql_insert_many(conn: sqlite3.Connection, table: str, rows: Sequence[dict[str, Any]]) -> int:
    if not rows:
        return 0
    qt = _sql_quote_ident(table)
    keys = list(rows[0].keys())
    cols = ", ".join(_sql_quote_ident(k) for k in keys)
    qs = ", ".join("?" for _ in keys)
    cur = conn.executemany(f"INSERT INTO {qt} ({cols}) VALUES ({qs})", [tuple(r.get(k) for k in keys) for r in rows])
    conn.commit()
    return int(cur.rowcount or len(rows))


def _sql_upsert_row(conn: sqlite3.Connection, table: str, row: dict[str, Any], conflict_col: str) -> None:
    qt = _sql_quote_ident(table)
    keys = list(row.keys())
    cols = ", ".join(_sql_quote_ident(k) for k in keys)
    qs = ", ".join("?" for _ in keys)
    updates = ", ".join(f"{_sql_quote_ident(k)}=excluded.{_sql_quote_ident(k)}" for k in keys if k != conflict_col)
    conn.execute(
        f"INSERT INTO {qt} ({cols}) VALUES ({qs}) ON CONFLICT({_sql_quote_ident(conflict_col)}) DO UPDATE SET {updates}",
        tuple(row.values()),
    )
    conn.commit()


def _sql_select_rows(conn: sqlite3.Connection, table: str, where: dict[str, Any] | None = None, limit: int | None = None) -> list[dict[str, Any]]:
    qt = _sql_quote_ident(table)
    sql = f"SELECT * FROM {qt}"
    params: list[Any] = []
    if where:
        clauses = [f"{_sql_quote_ident(k)}=?" for k in where.keys()]
        sql += " WHERE " + " AND ".join(clauses)
        params.extend(where.values())
    if limit is not None:
        sql += " LIMIT ?"
        params.append(int(limit))
    return _sql_query_all(conn, sql, params)


def _sql_select_one(conn: sqlite3.Connection, table: str, where: dict[str, Any]) -> dict[str, Any] | None:
    rows = _sql_select_rows(conn, table, where=where, limit=1)
    return rows[0] if rows else None


def _sql_update_rows(conn: sqlite3.Connection, table: str, values: dict[str, Any], where: dict[str, Any]) -> int:
    qt = _sql_quote_ident(table)
    set_c = ", ".join(f"{_sql_quote_ident(k)}=?" for k in values.keys())
    w_c = " AND ".join(f"{_sql_quote_ident(k)}=?" for k in where.keys())
    cur = conn.execute(f"UPDATE {qt} SET {set_c} WHERE {w_c}", tuple(values.values()) + tuple(where.values()))
    conn.commit()
    return int(cur.rowcount or 0)


def _sql_delete_rows(conn: sqlite3.Connection, table: str, where: dict[str, Any]) -> int:
    qt = _sql_quote_ident(table)
    w_c = " AND ".join(f"{_sql_quote_ident(k)}=?" for k in where.keys())
    cur = conn.execute(f"DELETE FROM {qt} WHERE {w_c}", tuple(where.values()))
    conn.commit()
    return int(cur.rowcount or 0)


def _sql_get_schema_version(conn: sqlite3.Connection) -> int:
    return int(_sql_query_value(conn, "PRAGMA user_version", default=0) or 0)


def _sql_run_migrations(conn: sqlite3.Connection, migrations: Sequence[str | Callable[[sqlite3.Connection], Any]]) -> int:
    ver = _sql_get_schema_version(conn)
    for idx, mig in enumerate(migrations, start=1):
        if idx <= ver:
            continue
        with _sql_transaction(conn):
            if callable(mig):
                mig(conn)
            else:
                conn.executescript(mig)
            conn.execute(f"PRAGMA user_version = {idx}")
    return _sql_get_schema_version(conn)


def _sql_create_fts_table(conn: sqlite3.Connection, table: str, columns: Sequence[str]) -> None:
    qt = _sql_quote_ident(table)
    cols = ", ".join(_sql_quote_ident(c) for c in columns)
    conn.execute(f"CREATE VIRTUAL TABLE IF NOT EXISTS {qt} USING fts5({cols})")
    conn.commit()


def _sql_index_fts(conn: sqlite3.Connection, table: str, doc: dict[str, Any]) -> None:
    _sql_insert_row(conn, table, doc)


def _sql_search_fts(conn: sqlite3.Connection, table: str, query: str, limit: int = 20) -> list[dict[str, Any]]:
    qt = _sql_quote_ident(table)
    return _sql_query_all(
        conn,
        f"SELECT *, bm25({qt}) AS rank FROM {qt} WHERE {qt} MATCH ? ORDER BY rank LIMIT ?",
        (str(query), int(limit)),
    )


def _sql_backup_db(src_conn: sqlite3.Connection, dest_path: str | Path) -> str:
    dest_conn = sqlite3.connect(str(dest_path))
    try:
        src_conn.backup(dest_conn)
    finally:
        dest_conn.close()
    return str(dest_path)


def _sql_db_size_bytes(path: str | Path) -> int:
    p = Path(str(path))
    return p.stat().st_size if p.exists() else 0


sqliteutils = _RadModule(
    "sqliteutils",
    {
        "quote_ident": _sql_quote_ident,
        "open_db": _sql_open_db,
        "close_db": _sql_close_db,
        "exec_sql": _sql_exec,
        "query_all": _sql_query_all,
        "query_one": _sql_query_one,
        "query_value": _sql_query_value,
        "transaction": _sql_transaction,
        "table_exists": _sql_table_exists,
        "list_tables": _sql_list_tables,
        "table_columns": _sql_table_columns,
        "count_rows": _sql_count_rows,
        "create_kv_table": _sql_create_kv_table,
        "set_kv": _sql_set_kv,
        "get_kv": _sql_get_kv,
        "get_kv_or": _sql_get_kv_or,
        "has_kv": _sql_has_kv,
        "increment_kv": _sql_increment_kv,
        "delete_kv": _sql_delete_kv,
        "list_kv": _sql_list_kv,
        "create_json_store": _sql_create_json_store,
        "save_doc": _sql_save_doc,
        "load_doc": _sql_load_doc,
        "delete_doc": _sql_delete_doc,
        "list_docs": _sql_list_docs,
        "find_docs": _sql_find_docs,
        "insert_row": _sql_insert_row,
        "insert_many": _sql_insert_many,
        "upsert_row": _sql_upsert_row,
        "select_rows": _sql_select_rows,
        "select_one": _sql_select_one,
        "update_rows": _sql_update_rows,
        "delete_rows": _sql_delete_rows,
        "run_migrations": _sql_run_migrations,
        "get_schema_version": _sql_get_schema_version,
        "create_fts_table": _sql_create_fts_table,
        "index_fts": _sql_index_fts,
        "search_fts": _sql_search_fts,
        "vacuum_db": lambda c: (c.execute("VACUUM"), c.commit())[0],
        "backup_db": _sql_backup_db,
        "db_size_bytes": _sql_db_size_bytes,
    },
    category="File & Storage",
    description="Native sqlite3 KV store, JSON document store, CRUD, migrations & FTS5 search.",
    stdlib_modules=("sqlite3", "json"),
)


# ===========================================================================
# 4. persistutils (Python Stdlib Bible: shelve, dbm, marshal)
# ===========================================================================


class ShelfStore:
    """Context-managed persistent key-value store backed by stdlib `shelve`."""

    def __init__(self, path: str | Path) -> None:
        self.path = str(path)
        self._db: shelve.Shelf[Any] | None = None

    def open(self) -> "ShelfStore":
        if self._db is None:
            Path(self.path).parent.mkdir(parents=True, exist_ok=True)
            self._db = shelve.open(self.path)
        return self

    def close(self) -> None:
        if self._db is not None:
            self._db.close()
            self._db = None

    def get(self, key: str, default: Any = None) -> Any:
        assert self._db is not None, "ShelfStore is not open"
        return self._db.get(str(key), default)

    def set(self, key: str, value: Any) -> None:
        assert self._db is not None, "ShelfStore is not open"
        self._db[str(key)] = value

    def delete(self, key: str) -> None:
        assert self._db is not None, "ShelfStore is not open"
        if str(key) in self._db:
            del self._db[str(key)]

    def keys(self) -> list[str]:
        assert self._db is not None, "ShelfStore is not open"
        return list(self._db.keys())

    def __enter__(self) -> "ShelfStore":
        return self.open()

    def __exit__(self, *_: Any) -> None:
        self.close()


persistutils = _RadModule(
    "persistutils",
    {
        "ShelfStore": ShelfStore,
        "marshal_dumps": marshal.dumps,
        "marshal_loads": marshal.loads,
    },
    category="Data Persistence",
    description="Python Stdlib Bible `shelve` persistent store & `marshal` binary serialization.",
    stdlib_modules=("shelve", "dbm", "marshal"),
)


# ===========================================================================
# 5. tomlutils
# ===========================================================================


def _toml_val(val: Any) -> str:
    if isinstance(val, bool):
        return "true" if val else "false"
    if isinstance(val, (int, float)):
        return str(val)
    if isinstance(val, str):
        return json.dumps(val)
    if isinstance(val, (list, tuple)):
        return "[" + ", ".join(_toml_val(x) for x in val) + "]"
    return json.dumps(str(val))


def _stringify_toml(data: dict[str, Any], _prefix: str = "") -> str:
    scalar_lines: list[str] = []
    table_lines: list[str] = []
    for k, v in data.items():
        if isinstance(v, dict):
            sec = f"{_prefix}.{k}" if _prefix else k
            table_lines.append(f"\n[{sec}]")
            body = _stringify_toml(v, sec)
            if body:
                table_lines.append(body)
        else:
            scalar_lines.append(f"{k} = {_toml_val(v)}")
    return "\n".join(scalar_lines + table_lines).lstrip("\n")


def _toml_get_path(data: dict[str, Any], path: str, default: Any = None) -> Any:
    curr: Any = data
    for p in str(path).split("."):
        if p in _UNSAFE_KEYS or not isinstance(curr, dict) or p not in curr:
            return default
        curr = curr[p]
    return curr


def _toml_set_path(data: dict[str, Any], path: str, value: Any) -> dict[str, Any]:
    parts = [p for p in str(path).split(".") if p]
    if any(p in _UNSAFE_KEYS for p in parts):
        return data
    curr = data
    for p in parts[:-1]:
        if not isinstance(curr.get(p), dict):
            curr[p] = {}
        curr = curr[p]
    if parts:
        curr[parts[-1]] = value
    return data


def _toml_deep_merge(a: dict[str, Any], b: dict[str, Any]) -> dict[str, Any]:
    out = dict(a)
    for k, v in b.items():
        if isinstance(out.get(k), dict) and isinstance(v, dict):
            out[k] = _toml_deep_merge(out[k], v)
        else:
            out[k] = v
    return out


def _toml_try_parse(text: str, default: Any = None) -> Any:
    try:
        return _load_toml_str(text)
    except Exception:
        return default


def _toml_load(path: str | Path, default: Any = None) -> Any:
    p = Path(os.path.expanduser(str(path)))
    if not p.exists():
        return {} if default is None else default
    return _load_toml_str(p.read_text(encoding="utf-8"))


tomlutils = _RadModule(
    "tomlutils",
    {
        "parse_toml": _load_toml_str,
        "try_parse_toml": _toml_try_parse,
        "stringify_toml": lambda d: _stringify_toml(d) + "\n",
        "load_toml": _toml_load,
        "save_toml": lambda p, d: _fu_write_file_atomic(p, _stringify_toml(d) + "\n"),
        "get_toml_path": _toml_get_path,
        "has_toml_key": lambda d, path: _toml_get_path(d, path, _SENTINEL) is not _SENTINEL,
        "set_toml_path": _toml_set_path,
        "get_string": lambda d, path, default="": str(_toml_get_path(d, path, default)),
        "get_int": lambda d, path, default=0: int(_toml_get_path(d, path, default)),
        "get_number": lambda d, path, default=0.0: float(_toml_get_path(d, path, default)),
        "get_bool": lambda d, path, default=False: bool(_toml_get_path(d, path, default)),
        "get_array": lambda d, path, default=None: list(_toml_get_path(d, path, default or [])),
        "get_table": lambda d, path, default=None: dict(_toml_get_path(d, path, default or {})),
        "merge_toml": _toml_deep_merge,
        "load_toml_layers": lambda paths: _merge_toml_layers(paths),
    },
    category="File & Storage",
    description="TOML config parsing (`tomllib`), serialization, typed extractors & layered merging.",
    stdlib_modules=("tomllib", "json"),
)
_SENTINEL = object()


def _merge_toml_layers(paths: Sequence[str | Path]) -> dict[str, Any]:
    merged: dict[str, Any] = {}
    for p in paths:
        merged = _toml_deep_merge(merged, _toml_load(p, {}))
    return merged


# ===========================================================================
# 6. formatutils (Python Stdlib Bible: configparser, plistlib, email, mimetypes)
# ===========================================================================


def _ini_to_dict(text: str) -> dict[str, dict[str, str]]:
    cp = configparser.ConfigParser()
    cp.read_string(text)
    return {sec: dict(cp.items(sec)) for sec in cp.sections()}


def _dict_to_ini(data: dict[str, dict[str, Any]]) -> str:
    cp = configparser.ConfigParser()
    for sec, kv in data.items():
        cp[sec] = {str(k): str(v) for k, v in kv.items()}
    buf = io.StringIO()
    cp.write(buf)
    return buf.getvalue()


def _build_email(
    subject: str,
    sender: str,
    to: str | Sequence[str],
    body: str,
    html_body: str | None = None,
) -> str:
    msg = email.message.EmailMessage()
    msg["Subject"] = subject
    msg["From"] = sender
    msg["To"] = to if isinstance(to, str) else ", ".join(to)
    msg.set_content(body)
    if html_body:
        msg.add_alternative(html_body, subtype="html")
    return msg.as_string()


def _parse_email(raw: str | bytes) -> dict[str, Any]:
    if isinstance(raw, (bytes, bytearray)):
        msg = _email_mod.message_from_bytes(bytes(raw), policy=email.policy.default)
    else:
        msg = _email_mod.message_from_string(raw, policy=email.policy.default)
    body_part = msg.get_body(preferencelist=("plain", "html"))
    return {
        "subject": msg.get("Subject", ""),
        "from": msg.get("From", ""),
        "to": msg.get("To", ""),
        "date": msg.get("Date", ""),
        "headers": dict(msg.items()),
        "body": body_part.get_content() if body_part else "",
    }


formatutils = _RadModule(
    "formatutils",
    {
        "ini_to_dict": _ini_to_dict,
        "dict_to_ini": _dict_to_ini,
        "read_ini": lambda p: _ini_to_dict(_fu_read_text(p)),
        "write_ini": lambda p, d: _fu_write_file_atomic(p, _dict_to_ini(d)),
        "plist_dumps": lambda obj, fmt="xml": plistlib.dumps(obj, fmt=plistlib.FMT_BINARY if fmt == "binary" else plistlib.FMT_XML),
        "plist_loads": lambda data: plistlib.loads(bytes(data) if isinstance(data, (bytes, bytearray)) else str(data).encode("utf-8")),
        "read_plist": lambda p: plistlib.loads(Path(os.path.expanduser(str(p))).read_bytes()),
        "write_plist": lambda p, obj, fmt="xml": _atomic_write_bytes(Path(os.path.expanduser(str(p))), plistlib.dumps(obj, fmt=plistlib.FMT_BINARY if fmt == "binary" else plistlib.FMT_XML)),
        "build_email": _build_email,
        "parse_email": _parse_email,
        "guess_mime": lambda name: mimetypes.guess_type(str(name))[0] or "application/octet-stream",
        "guess_extension": lambda mime: mimetypes.guess_extension(str(mime)),
    },
    category="File Formats",
    description="Python Stdlib Bible INI (`configparser`), Apple `.plist`, `email` & `mimetypes` helpers.",
    stdlib_modules=("configparser", "plistlib", "email", "mimetypes"),
)


# ===========================================================================
# 7. archiveutils (ZIP with zip-slip & size caps)
# ===========================================================================


def _zip_files(entries: dict[str, bytes | str], compression: int = zipfile.ZIP_DEFLATED) -> bytes:
    buf = io.BytesIO()
    with zipfile.ZipFile(buf, "w", compression=compression) as zf:
        for name, content in entries.items():
            raw = bytes(content) if isinstance(content, (bytes, bytearray)) else str(content).encode("utf-8")
            zf.writestr(name, raw)
    return buf.getvalue()


def _list_zip_entries(zip_source: bytes | str | Path) -> list[str]:
    src = io.BytesIO(bytes(zip_source)) if isinstance(zip_source, (bytes, bytearray)) else str(zip_source)
    with zipfile.ZipFile(src, "r") as zf:
        return zf.namelist()


def _list_zip_details(zip_source: bytes | str | Path) -> list[dict[str, Any]]:
    src = io.BytesIO(bytes(zip_source)) if isinstance(zip_source, (bytes, bytearray)) else str(zip_source)
    with zipfile.ZipFile(src, "r") as zf:
        return [
            {
                "name": info.filename,
                "size": info.file_size,
                "compressed_size": info.compress_size,
                "is_dir": info.is_dir(),
            }
            for info in zf.infolist()
        ]


def _read_zip_entry(zip_source: bytes | str | Path, entry_name: str, max_bytes: int = MAX_ZIP_ENTRY_BYTES) -> bytes:
    src = io.BytesIO(bytes(zip_source)) if isinstance(zip_source, (bytes, bytearray)) else str(zip_source)
    with zipfile.ZipFile(src, "r") as zf:
        with zf.open(entry_name, "r") as fh:
            data = fh.read(max_bytes + 1)
            if len(data) > max_bytes:
                raise ValueError(f"ZIP entry exceeded {max_bytes} byte limit")
            return data


def _read_zip_text(zip_source: bytes | str | Path, entry_name: str, encoding: str = "utf-8") -> str:
    return _read_zip_entry(zip_source, entry_name).decode(encoding)


def _unzip_to_memory(zip_source: bytes | str | Path, max_total_bytes: int = MAX_ZIP_TOTAL_BYTES) -> dict[str, bytes]:
    src = io.BytesIO(bytes(zip_source)) if isinstance(zip_source, (bytes, bytearray)) else str(zip_source)
    out: dict[str, bytes] = {}
    total = 0
    with zipfile.ZipFile(src, "r") as zf:
        for info in zf.infolist():
            if info.is_dir():
                continue
            with zf.open(info, "r") as fh:
                chunk = fh.read(MAX_ZIP_ENTRY_BYTES + 1)
                if len(chunk) > MAX_ZIP_ENTRY_BYTES:
                    raise ValueError(f"ZIP entry {info.filename!r} exceeded limit")
                total += len(chunk)
                if total > max_total_bytes:
                    raise ValueError("ZIP total extracted size exceeded limit")
                out[info.filename] = chunk
    return out


def _unzip_to_dir(zip_source: bytes | str | Path, dest_dir: str | Path, max_total_bytes: int = MAX_ZIP_TOTAL_BYTES) -> list[str]:
    dest = Path(os.path.expanduser(str(dest_dir))).resolve()
    dest.mkdir(parents=True, exist_ok=True)
    src = io.BytesIO(bytes(zip_source)) if isinstance(zip_source, (bytes, bytearray)) else str(zip_source)
    extracted: list[str] = []
    total = 0
    with zipfile.ZipFile(src, "r") as zf:
        for info in zf.infolist():
            target = _safe_join(dest, info.filename)
            if info.is_dir():
                target.mkdir(parents=True, exist_ok=True)
                continue
            target.parent.mkdir(parents=True, exist_ok=True)
            with zf.open(info, "r") as in_fh, open(target, "wb") as out_fh:
                entry_total = 0
                while True:
                    chunk = in_fh.read(65536)
                    if not chunk:
                        break
                    entry_total += len(chunk)
                    total += len(chunk)
                    if entry_total > MAX_ZIP_ENTRY_BYTES or total > max_total_bytes:
                        raise ValueError("ZIP extraction exceeded safety limit")
                    out_fh.write(chunk)
            extracted.append(str(target))
    return extracted


def _zip_file(src_file: str | Path, dest_zip: str | Path) -> str:
    p = Path(os.path.expanduser(str(src_file)))
    with zipfile.ZipFile(str(dest_zip), "w", compression=zipfile.ZIP_DEFLATED) as zf:
        zf.write(p, arcname=p.name)
    return str(dest_zip)


def _zip_dir(src_dir: str | Path, dest_zip: str | Path) -> str:
    root = Path(os.path.expanduser(str(src_dir))).resolve()
    with zipfile.ZipFile(str(dest_zip), "w", compression=zipfile.ZIP_DEFLATED) as zf:
        for f in root.rglob("*"):
            if f.is_file():
                zf.write(f, arcname=str(f.relative_to(root)))
    return str(dest_zip)


archiveutils = _RadModule(
    "archiveutils",
    {
        "MAX_ZIP_ENTRY_BYTES": MAX_ZIP_ENTRY_BYTES,
        "MAX_ZIP_TOTAL_BYTES": MAX_ZIP_TOTAL_BYTES,
        "safe_join": _safe_join,
        "zip_files": _zip_files,
        "list_zip_entries": _list_zip_entries,
        "list_zip_details": _list_zip_details,
        "read_zip_entry": _read_zip_entry,
        "read_zip_text": _read_zip_text,
        "unzip_to_memory": _unzip_to_memory,
        "unzip_to_dir": _unzip_to_dir,
        "zip_file": _zip_file,
        "zip_dir": _zip_dir,
    },
    category="File & Storage",
    description="ZIP creation, inspection & zip-slip-safe extraction with size limits.",
    stdlib_modules=("zipfile", "pathlib"),
)


# ===========================================================================
# 8. compressutils (gzip, deflate, bz2, lzma, Python 3.14+ zstd)
# ===========================================================================


def _to_bytes(data: str | bytes | bytearray) -> bytes:
    return bytes(data) if isinstance(data, (bytes, bytearray)) else str(data).encode("utf-8")


def _bounded_decompress(fileobj: Any, max_bytes: int) -> bytes:
    out = bytearray()
    while True:
        chunk = fileobj.read(65536)
        if not chunk:
            break
        out.extend(chunk)
        if len(out) > max_bytes:
            raise ValueError(f"Decompressed payload exceeded {max_bytes} byte limit")
    return bytes(out)


def _gzip_decompress(data: bytes | bytearray, max_bytes: int = DEFAULT_MAX_DECOMPRESSED_BYTES) -> bytes:
    with gzip.GzipFile(fileobj=io.BytesIO(bytes(data)), mode="rb") as fh:
        return _bounded_decompress(fh, max_bytes)


def _deflate_decompress(data: bytes | bytearray, max_bytes: int = DEFAULT_MAX_DECOMPRESSED_BYTES) -> bytes:
    dec = zlib.decompressobj()
    out = dec.decompress(bytes(data), max_bytes + 1)
    if len(out) > max_bytes or dec.unconsumed_tail:
        raise ValueError(f"Deflate payload exceeded {max_bytes} byte limit")
    return out


def _bz2_decompress(data: bytes | bytearray, max_bytes: int = DEFAULT_MAX_DECOMPRESSED_BYTES) -> bytes:
    with bz2.BZ2File(io.BytesIO(bytes(data)), mode="rb") as fh:
        return _bounded_decompress(fh, max_bytes)


def _lzma_decompress(data: bytes | bytearray, max_bytes: int = DEFAULT_MAX_DECOMPRESSED_BYTES) -> bytes:
    with lzma.LZMAFile(io.BytesIO(bytes(data)), mode="rb") as fh:
        return _bounded_decompress(fh, max_bytes)


def _zstd_compress(data: str | bytes | bytearray) -> bytes:
    try:
        from compression import zstd  # type: ignore

        return zstd.compress(_to_bytes(data))
    except ImportError as exc:
        raise NotImplementedError("compression.zstd requires Python 3.14+") from exc


def _zstd_decompress(data: bytes | bytearray, max_bytes: int = DEFAULT_MAX_DECOMPRESSED_BYTES) -> bytes:
    try:
        from compression import zstd  # type: ignore

        out = zstd.decompress(bytes(data))
        if len(out) > max_bytes:
            raise ValueError(f"Zstd payload exceeded {max_bytes} byte limit")
        return out
    except ImportError as exc:
        raise NotImplementedError("compression.zstd requires Python 3.14+") from exc


def _detect_compression(data: bytes | bytearray) -> str:
    b = bytes(data[:8])
    if b.startswith(b"\x1f\x8b"):
        return "gzip"
    if b.startswith(b"BZh"):
        return "bz2"
    if b.startswith(b"\xfd7zXZ\x00"):
        return "lzma"
    if b.startswith(b"\x28\xb5\x2f\xfd"):
        return "zstd"
    if len(b) >= 2 and b[0] == 0x78 and b[1] in (0x01, 0x5E, 0x9C, 0xDA):
        return "deflate"
    return "unknown"


def _compress(data: str | bytes | bytearray, algo: str = "gzip") -> bytes:
    a = str(algo).lower()
    if a == "gzip":
        return gzip.compress(_to_bytes(data))
    if a in ("deflate", "zlib"):
        return zlib.compress(_to_bytes(data))
    if a == "bz2":
        return bz2.compress(_to_bytes(data))
    if a in ("lzma", "xz"):
        return lzma.compress(_to_bytes(data))
    if a == "zstd":
        return _zstd_compress(data)
    raise ValueError(f"Unsupported compression algorithm: {algo!r}")


def _decompress(data: bytes | bytearray, algo: str = "auto", max_bytes: int = DEFAULT_MAX_DECOMPRESSED_BYTES) -> bytes:
    a = _detect_compression(data) if algo == "auto" else str(algo).lower()
    if a == "gzip":
        return _gzip_decompress(data, max_bytes)
    if a in ("deflate", "zlib"):
        return _deflate_decompress(data, max_bytes)
    if a == "bz2":
        return _bz2_decompress(data, max_bytes)
    if a in ("lzma", "xz"):
        return _lzma_decompress(data, max_bytes)
    if a == "zstd":
        return _zstd_decompress(data, max_bytes)
    raise ValueError(f"Unknown or unsupported compression format: {a!r}")


compressutils = _RadModule(
    "compressutils",
    {
        "DEFAULT_MAX_DECOMPRESSED_BYTES": DEFAULT_MAX_DECOMPRESSED_BYTES,
        "gzip_compress": lambda d: gzip.compress(_to_bytes(d)),
        "gzip_decompress": _gzip_decompress,
        "gzip_compress_string": lambda s: gzip.compress(str(s).encode("utf-8")),
        "gzip_decompress_string": lambda b: _gzip_decompress(b).decode("utf-8"),
        "deflate_compress": lambda d: zlib.compress(_to_bytes(d)),
        "deflate_decompress": _deflate_decompress,
        "bz2_compress": lambda d: bz2.compress(_to_bytes(d)),
        "bz2_decompress": _bz2_decompress,
        "lzma_compress": lambda d: lzma.compress(_to_bytes(d)),
        "lzma_decompress": _lzma_decompress,
        "has_zstd": _has_zstd,
        "zstd_compress": _zstd_compress,
        "zstd_decompress": _zstd_decompress,
        "compress": _compress,
        "decompress": _decompress,
        "detect_compression": _detect_compression,
        "compress_file": lambda src, dst, algo="gzip": _atomic_write_bytes(Path(str(dst)), _compress(Path(str(src)).read_bytes(), algo)),
        "decompress_file": lambda src, dst, algo="auto": _atomic_write_bytes(Path(str(dst)), _decompress(Path(str(src)).read_bytes(), algo)),
        "compression_ratio": lambda raw, comp: round((1.0 - len(comp) / len(raw)) * 100.0, 2) if raw else 0.0,
    },
    category="Data Compression and Archiving",
    description="Gzip, Deflate, BZ2, LZMA & Python 3.14+ Zstd with bounded bomb-safe decompression.",
    stdlib_modules=("gzip", "zlib", "bz2", "lzma", "compression.zstd"),
)


# ===========================================================================
# 9. tarutils (tar-slip-safe)
# ===========================================================================


def _pack_tar_bytes(entries: dict[str, bytes | str], mode: str = "w") -> bytes:
    buf = io.BytesIO()
    with tarfile.open(fileobj=buf, mode=mode) as tf:
        for name, content in entries.items():
            raw = _to_bytes(content)
            info = tarfile.TarInfo(name=name)
            info.size = len(raw)
            info.mtime = int(time.time())
            tf.addfile(info, io.BytesIO(raw))
    return buf.getvalue()


def _list_tar_entries(tar_source: bytes | str | Path) -> list[str]:
    kw = {"fileobj": io.BytesIO(bytes(tar_source))} if isinstance(tar_source, (bytes, bytearray)) else {"name": str(tar_source)}
    with tarfile.open(mode="r:*", **kw) as tf:
        return tf.getnames()


def _unpack_tar_bytes(tar_source: bytes | str | Path, max_total_bytes: int = MAX_TAR_TOTAL_BYTES) -> dict[str, bytes]:
    kw = {"fileobj": io.BytesIO(bytes(tar_source))} if isinstance(tar_source, (bytes, bytearray)) else {"name": str(tar_source)}
    out: dict[str, bytes] = {}
    total = 0
    with tarfile.open(mode="r:*", **kw) as tf:
        for member in tf.getmembers():
            if member.isdir():
                continue
            if not member.isfile():
                raise ValueError(f"Refusing unsafe tar member type: {member.name!r}")
            fh = tf.extractfile(member)
            if fh is None:
                continue
            data = fh.read(max_total_bytes + 1)
            total += len(data)
            if total > max_total_bytes:
                raise ValueError("TAR extraction exceeded byte limit")
            out[member.name] = data
    return out


def _extract_tar_file(tar_source: bytes | str | Path, dest_dir: str | Path, max_total_bytes: int = MAX_TAR_TOTAL_BYTES) -> list[str]:
    dest = Path(os.path.expanduser(str(dest_dir))).resolve()
    dest.mkdir(parents=True, exist_ok=True)
    kw = {"fileobj": io.BytesIO(bytes(tar_source))} if isinstance(tar_source, (bytes, bytearray)) else {"name": str(tar_source)}
    extracted: list[str] = []
    total = 0
    with tarfile.open(mode="r:*", **kw) as tf:
        for member in tf.getmembers():
            if member.issym() or member.islnk() or member.isdev():
                raise ValueError(f"Refusing symlink/device tar entry: {member.name!r}")
            target = _safe_join(dest, member.name)
            if member.isdir():
                target.mkdir(parents=True, exist_ok=True)
                continue
            target.parent.mkdir(parents=True, exist_ok=True)
            fh = tf.extractfile(member)
            if fh is None:
                continue
            with open(target, "wb") as out_fh:
                while True:
                    chunk = fh.read(65536)
                    if not chunk:
                        break
                    total += len(chunk)
                    if total > max_total_bytes:
                        raise ValueError("TAR extraction exceeded byte limit")
                    out_fh.write(chunk)
            extracted.append(str(target))
    return extracted


def _create_tar_file(src_path: str | Path, dest_tar: str | Path, gzip_compress: bool = False) -> str:
    mode = "w:gz" if gzip_compress else "w"
    src = Path(os.path.expanduser(str(src_path)))
    with tarfile.open(str(dest_tar), mode=mode) as tf:
        tf.add(src, arcname=src.name)
    return str(dest_tar)


tarutils = _RadModule(
    "tarutils",
    {
        "MAX_TAR_TOTAL_BYTES": MAX_TAR_TOTAL_BYTES,
        "pack_tar_bytes": lambda entries: _pack_tar_bytes(entries, "w"),
        "unpack_tar_bytes": _unpack_tar_bytes,
        "list_tar_entries": _list_tar_entries,
        "pack_tar_gz": lambda entries: _pack_tar_bytes(entries, "w:gz"),
        "unpack_tar_gz": _unpack_tar_bytes,
        "create_tar_file": _create_tar_file,
        "extract_tar_file": _extract_tar_file,
    },
    category="Data Compression and Archiving",
    description="TAR and TAR.GZ packing, listing & tar-slip-safe extraction.",
    stdlib_modules=("tarfile", "io"),
)


# ===========================================================================
# 10. stateutils
# ===========================================================================


def _resolve_xdg_dir(env_key: str, fallback_rel: str, app_name: str) -> str:
    slug = re.sub(r"[^a-zA-Z0-9_-]", "_", app_name).lower()
    base = os.environ.get(env_key) or str(Path.home() / fallback_rel)
    return str((Path(base) / slug).resolve())


class AppStateStore:
    """Managed JSON state store with atomic saves, snapshots & rollback."""

    def __init__(self, file_path: str | Path, initial: dict[str, Any] | None = None) -> None:
        self.path = Path(os.path.expanduser(str(file_path))).resolve()
        self._state: dict[str, Any] = dict(initial or {})
        self._snapshots: list[dict[str, Any]] = []
        if self.path.exists():
            loaded = _fu_load_json(self.path, {})
            if isinstance(loaded, dict):
                self._state = loaded

    def get(self, key: str, default: Any = None) -> Any:
        return self._state.get(key, default)

    def set(self, key: str, value: Any) -> "AppStateStore":
        self._state[key] = value
        return self

    def update(self, patch: dict[str, Any]) -> "AppStateStore":
        self._state.update(patch)
        return self

    def all(self) -> dict[str, Any]:
        return json.loads(json.dumps(self._state, default=str))

    def snapshot(self) -> None:
        self._snapshots.append(self.all())

    def rollback(self) -> bool:
        if not self._snapshots:
            return False
        self._state = self._snapshots.pop()
        return True

    def save(self) -> int:
        return _atomic_write_bytes(self.path, json.dumps(self._state, indent=2, default=str).encode("utf-8"), mode=0o600)


class KeyValueState(AppStateStore):
    pass


stateutils = _RadModule(
    "stateutils",
    {
        "resolve_config_dir": lambda app: _resolve_xdg_dir("XDG_CONFIG_HOME", ".config", app),
        "resolve_data_dir": lambda app: _resolve_xdg_dir("XDG_DATA_HOME", ".local/share", app),
        "resolve_cache_dir": lambda app: _resolve_xdg_dir("XDG_CACHE_HOME", ".cache", app),
        "AppStateStore": AppStateStore,
        "KeyValueState": KeyValueState,
    },
    category="File & Storage",
    description="XDG path resolvers and atomic JSON `AppStateStore` with snapshot rollback.",
    stdlib_modules=("json", "pathlib", "os"),
)


# ===========================================================================
# 11. cacheutils
# ===========================================================================


class LRUCache:
    """Thread-safe O(1) Least-Recently-Used cache backed by `OrderedDict`."""

    def __init__(self, capacity: int = 128) -> None:
        if capacity <= 0:
            raise ValueError("LRUCache capacity must be > 0")
        self.capacity = int(capacity)
        self._lock = threading.RLock()
        self._data: OrderedDict[Any, Any] = OrderedDict()

    def get(self, key: Any, default: Any = None) -> Any:
        with self._lock:
            if key not in self._data:
                return default
            self._data.move_to_end(key)
            return self._data[key]

    def set(self, key: Any, value: Any) -> None:
        with self._lock:
            if key in self._data:
                self._data.move_to_end(key)
            self._data[key] = value
            while len(self._data) > self.capacity:
                self._data.popitem(last=False)

    def has(self, key: Any) -> bool:
        with self._lock:
            return key in self._data

    def delete(self, key: Any) -> bool:
        with self._lock:
            if key in self._data:
                del self._data[key]
                return True
            return False

    def clear(self) -> None:
        with self._lock:
            self._data.clear()

    def size(self) -> int:
        with self._lock:
            return len(self._data)

    def __len__(self) -> int:
        return self.size()


class TTLCache:
    """Thread-safe TTL cache with `get_or_set` factory caching."""

    def __init__(self, default_ttl_ms: float = 60_000.0) -> None:
        self.default_ttl_ms = float(default_ttl_ms)
        self._lock = threading.RLock()
        self._data: dict[Any, tuple[Any, float]] = {}

    def get(self, key: Any, default: Any = None) -> Any:
        with self._lock:
            entry = self._data.get(key)
            if entry is None:
                return default
            val, exp = entry
            if time.monotonic() >= exp:
                del self._data[key]
                return default
            return val

    def set(self, key: Any, value: Any, ttl_ms: float | None = None) -> None:
        ttl = self.default_ttl_ms if ttl_ms is None else float(ttl_ms)
        with self._lock:
            self._data[key] = (value, time.monotonic() + max(0.0, ttl / 1000.0))

    def has(self, key: Any) -> bool:
        return self.get(key, _SENTINEL) is not _SENTINEL

    def get_or_set(self, key: Any, factory_fn: Callable[[], Any], ttl_ms: float | None = None) -> Any:
        val = self.get(key, _SENTINEL)
        if val is not _SENTINEL:
            return val
        created = factory_fn()
        self.set(key, created, ttl_ms=ttl_ms)
        return created

    getOrSet = get_or_set

    def clear(self) -> None:
        with self._lock:
            self._data.clear()

    def size(self) -> int:
        now = time.monotonic()
        with self._lock:
            expired = [k for k, (_, exp) in self._data.items() if now >= exp]
            for k in expired:
                del self._data[k]
            return len(self._data)


cacheutils = _RadModule(
    "cacheutils",
    {
        "LRUCache": LRUCache,
        "TTLCache": TTLCache,
    },
    category="File & Storage",
    description="Thread-safe O(1) `LRUCache` and `TTLCache` with `get_or_set`.",
    stdlib_modules=("collections", "threading", "time"),
)

STORAGE_MODULES = (
    fileutils,
    fsutils,
    sqliteutils,
    persistutils,
    tomlutils,
    formatutils,
    archiveutils,
    compressutils,
    tarutils,
    stateutils,
    cacheutils,
)
