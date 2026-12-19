"""System, runtime, AST/debug, Python 3.15, audio, packaging, log, cron & semver RAD modules."""

from __future__ import annotations

import ast
import dis
import fnmatch
import gc
import importlib
import importlib.metadata
import inspect
import io
import json
import logging
import math
import os
import pathlib
import pickle
import platform
import py_compile
import re
import shlex
import shutil
import struct
import subprocess
import sys
import sysconfig
import threading
import timeit
import tracemalloc
import types
import venv
import wave
import zipapp
from collections.abc import Mapping
from pathlib import Path
from typing import Any, Callable, Iterator, Sequence

from ..dx_helpers import describe_cron, get_next_cron_runs
from ..simplecli.ansi import Ansi
from ..simplecli.sys_utils import Sys
from ._ns import _RadModule

# ===========================================================================
# 1. sysutils
# ===========================================================================


def _get_system_info() -> dict[str, Any]:
    return {
        "platform": Sys.osPlatform(),
        "arch": Sys.osArch(),
        "release": Sys.osRelease(),
        "hostname": Sys.osHostname(),
        "homedir": Sys.osHomedir(),
        "cpu_count": Sys.cpuCount(),
        "cpu_model": Sys.cpuModel(),
        "memory": dict(Sys.memoryInfo()),
        "python_version": platform.python_version(),
    }


def _exec_safe(args: Sequence[str], cwd: str | None = None, timeout: float = 30.0) -> dict[str, Any]:
    cmd_list = [str(a) for a in args]
    if not cmd_list:
        raise ValueError("exec_safe requires a non-empty command argument list")
    try:
        res = subprocess.run(
            cmd_list,
            shell=False,
            cwd=cwd or os.getcwd(),
            capture_output=True,
            text=True,
            timeout=timeout,
        )
        return {
            "ok": res.returncode == 0,
            "exit_code": int(res.returncode),
            "stdout": res.stdout or "",
            "stderr": res.stderr or "",
        }
    except subprocess.TimeoutExpired:
        return {"ok": False, "exit_code": 124, "stdout": "", "stderr": f"Timed out after {timeout}s"}


sysutils = _RadModule(
    "sysutils",
    {
        "get_system_info": _get_system_info,
        "quote_arg": shlex.quote,
        "get_home_dir": Sys.osHomedir,
        "get_temp_dir": Sys.osTmpdir,
        "exec_safe": _exec_safe,
        "copy_to_clipboard": Sys.clipboardCopy,
        "read_from_clipboard": Sys.clipboardPaste,
    },
    category="System & Runtime",
    description="System info (screenshot-mode redacted), safe shell-free exec & clipboard helpers.",
    stdlib_modules=("os", "platform", "subprocess", "shlex"),
)


# ===========================================================================
# 2. cliutils
# ===========================================================================


def _format_progress_bar(value: float, total: float = 100.0, width: int = 24) -> str:
    pct = 0.0 if total <= 0 else max(0.0, min(1.0, float(value) / float(total)))
    filled = round(pct * width)
    return f"[{'█' * filled}{'░' * (width - filled)}] {round(pct * 100)}%"


def _render_sparkline(values: Sequence[float]) -> str:
    if not values:
        return ""
    blocks = "▁▂▃▄▅▆▇█"
    lo, hi = min(values), max(values)
    span = (hi - lo) or 1.0
    return "".join(blocks[min(len(blocks) - 1, int(((v - lo) / span) * (len(blocks) - 1)))] for v in values)


def _render_bar_chart(data: dict[str, float], width: int = 24) -> str:
    if not data:
        return ""
    max_v = max(abs(v) for v in data.values()) or 1.0
    max_k = max(len(str(k)) for k in data.keys())
    return "\n".join(
        f"{str(k).ljust(max_k)} | {'█' * round((abs(v) / max_v) * width)} {v}"
        for k, v in data.items()
    )


def _render_gauge(label: str, percent: float, width: int = 20) -> str:
    pct = max(0.0, min(100.0, float(percent)))
    filled = round((pct / 100.0) * width)
    return f"{label}: [{'▓' * filled}{'░' * (width - filled)}] {pct:.0f}%"


def _render_tree(node: dict[str, Any] | str, prefix: str = "") -> str:
    if isinstance(node, str):
        return f"{prefix}{node}"
    lines = [f"{prefix}{node.get('label', '')}"]
    children = list(node.get("children", []))
    for i, ch in enumerate(children):
        last = i == len(children) - 1
        branch = "└── " if last else "├── "
        nxt_prefix = prefix + ("    " if last else "│   ")
        lines.append(f"{prefix}{branch}{ch if isinstance(ch, str) else ch.get('label', '')}")
        if isinstance(ch, dict) and ch.get("children"):
            for sub in ch["children"]:
                lines.append(_render_tree(sub, nxt_prefix))
    return "\n".join(lines)


cliutils = _RadModule(
    "cliutils",
    {
        "format_progress_bar": _format_progress_bar,
        "render_sparkline": _render_sparkline,
        "render_bar_chart": _render_bar_chart,
        "render_gauge": _render_gauge,
        "render_tree": _render_tree,
        "strip_ansi": Ansi.stripAnsi,
        "string_width": Ansi.stringWidth,
        "slice_ansi": lambda s, start, end=None: Ansi.stripAnsi(s)[start:end],
        "wrap_ansi": lambda s, width=80: "\n".join(Ansi.stripAnsi(s)[i : i + width] for i in range(0, len(Ansi.stripAnsi(s)), max(1, width))),
    },
    category="System & Runtime",
    description="ANSI stripping, width, progress bars, sparklines, bar charts, gauges & trees.",
    stdlib_modules=("re",),
)


# ===========================================================================
# 3. envutils
# ===========================================================================


def _parse_env_string(text: str) -> dict[str, str]:
    out: dict[str, str] = {}
    for raw in str(text).splitlines():
        line = raw.strip()
        if not line or line.startswith("#") or "=" not in line:
            continue
        k, v = line.split("=", 1)
        val = v.strip()
        if len(val) >= 2 and val[0] == val[-1] and val[0] in ('"', "'"):
            val = val[1:-1]
        out[k.strip()] = val
    return out


def _load_env(path: str | Path = ".env", override: bool = False) -> dict[str, str]:
    p = Path(os.path.expanduser(str(path)))
    if not p.exists():
        return {}
    parsed = _parse_env_string(p.read_text(encoding="utf-8"))
    for k, v in parsed.items():
        if override or k not in os.environ:
            os.environ[k] = v
    return parsed


def _env_expand_vars(text: str, mapping: dict[str, str] | None = None) -> str:
    env = {**os.environ, **(mapping or {})}
    return re.sub(r"\$\{?([A-Za-z_][A-Za-z0-9_]*)\}?", lambda m: env.get(m.group(1), m.group(0)), str(text))


envutils = _RadModule(
    "envutils",
    {
        "get_str": lambda k, d="": os.environ.get(str(k), str(d)),
        "get_int": lambda k, d=0: int(os.environ[str(k)]) if str(k) in os.environ and os.environ[str(k)].lstrip("-").isdigit() else int(d),
        "get_float": lambda k, d=0.0: float(os.environ[str(k)]) if str(k) in os.environ else float(d),
        "get_bool": lambda k, d=False: os.environ.get(str(k), "").strip().lower() in ("1", "true", "yes", "on") if str(k) in os.environ else bool(d),
        "set": lambda k, v: os.environ.__setitem__(str(k), str(v)),
        "set_env": lambda k, v: os.environ.__setitem__(str(k), str(v)),
        "require_env": Sys.requireEnv,
        "parse_env_string": _parse_env_string,
        "load_env": _load_env,
        "expand_vars": _env_expand_vars,
    },
    category="System & Runtime",
    description="Typed environment variables (`get_str`/`get_int`/`get_bool`), `.env` loader & expansion.",
    stdlib_modules=("os", "re", "pathlib"),
)


# ===========================================================================
# 4. shellutils
# ===========================================================================


def _pipe_cmds(commands: Sequence[Sequence[str]], cwd: str | None = None) -> dict[str, Any]:
    if not commands:
        return {"ok": True, "exit_code": 0, "stdout": "", "stderr": ""}
    procs: list[subprocess.Popen[bytes]] = []
    prev_out: Any = None
    for idx, argv in enumerate(commands):
        p = subprocess.Popen(
            [str(a) for a in argv],
            shell=False,
            cwd=cwd or os.getcwd(),
            stdin=prev_out,
            stdout=subprocess.PIPE,
            stderr=subprocess.PIPE,
        )
        if prev_out is not None:
            prev_out.close()
        prev_out = p.stdout
        procs.append(p)
    out_b, err_b = procs[-1].communicate()
    for p in procs[:-1]:
        p.wait()
    rc = int(procs[-1].returncode or 0)
    return {"ok": rc == 0, "exit_code": rc, "stdout": out_b.decode("utf-8", errors="replace"), "stderr": err_b.decode("utf-8", errors="replace")}


shellutils = _RadModule(
    "shellutils",
    {
        "which_cmd": shutil.which,
        "exec_cmd": _exec_safe,
        "exec_lines": lambda argv, cwd=None: _exec_safe(argv, cwd=cwd)["stdout"].splitlines(),
        "pipe_cmds": _pipe_cmds,
        "escape_arg": shlex.quote,
    },
    category="System & Runtime",
    description="Shell-free subprocess execution, safe argv piping (`pipe_cmds`) & PATH lookup.",
    stdlib_modules=("subprocess", "shutil", "shlex"),
)


# ===========================================================================
# 5. globutils
# ===========================================================================


def _glob_match(pattern: str, target: str) -> bool:
    return fnmatch.fnmatch(str(target), str(pattern))


def _find_files(root_dir: str | Path, pattern: str = "*") -> list[str]:
    root = Path(os.path.expanduser(str(root_dir)))
    return sorted(str(p) for p in root.rglob(pattern) if p.is_file())


globutils = _RadModule(
    "globutils",
    {
        "create_glob": lambda pat: (lambda s: _glob_match(pat, s)),
        "glob_match": _glob_match,
        "glob_filter": lambda pat, items: [x for x in items if _glob_match(pat, str(x))],
        "glob_match_any": lambda pats, s: any(_glob_match(p, s) for p in pats),
        "glob_match_all": lambda pats, s: all(_glob_match(p, s) for p in pats),
        "glob_scan": _find_files,
        "glob_scan_sync": _find_files,
        "find_files": _find_files,
        "has_match": lambda pat, items: any(_glob_match(pat, str(x)) for x in items),
    },
    category="File & Directory Access",
    description="Glob pattern filtering and recursive file discovery (`pathlib` & `fnmatch`).",
    stdlib_modules=("pathlib", "fnmatch"),
)


# ===========================================================================
# 6. transpileutils (AST inspection, syntax check, strip_types)
# ===========================================================================


def _scan_imports(code: str) -> list[str]:
    tree = ast.parse(str(code))
    mods: list[str] = []
    for node in ast.walk(tree):
        if isinstance(node, ast.Import):
            for a in node.names:
                mods.append(a.name)
        elif isinstance(node, ast.ImportFrom) and node.module:
            mods.append(node.module)
    return list(dict.fromkeys(mods))


def _analyze_code(code: str) -> dict[str, Any]:
    lines = str(code).splitlines()
    try:
        tree = ast.parse(str(code))
    except SyntaxError as exc:
        return {"valid": False, "error": str(exc), "line_count": len(lines)}
    funcs = [n.name for n in ast.walk(tree) if isinstance(n, (ast.FunctionDef, ast.AsyncFunctionDef))]
    classes = [n.name for n in ast.walk(tree) if isinstance(n, ast.ClassDef)]
    return {
        "valid": True,
        "line_count": len(lines),
        "functions": funcs,
        "classes": classes,
        "imports": _scan_imports(code),
    }


class _TypeStripper(ast.NodeTransformer):
    def visit_FunctionDef(self, node: ast.FunctionDef) -> ast.AST:
        node.returns = None
        for arg in (*node.args.posonlyargs, *node.args.args, *node.args.kwonlyargs):
            arg.annotation = None
        if node.args.vararg:
            node.args.vararg.annotation = None
        if node.args.kwarg:
            node.args.kwarg.annotation = None
        return self.generic_visit(node)

    visit_AsyncFunctionDef = visit_FunctionDef  # type: ignore[assignment]

    def visit_AnnAssign(self, node: ast.AnnAssign) -> ast.AST | None:
        if node.value is None:
            return None
        return ast.Assign(targets=[node.target], value=node.value, lineno=node.lineno)


def _strip_types(code: str) -> str:
    tree = ast.parse(str(code))
    stripped = ast.fix_missing_locations(_TypeStripper().visit(tree))
    return ast.unparse(stripped)


def _check_syntax(code: str) -> bool:
    try:
        ast.parse(str(code))
        return True
    except SyntaxError:
        return False


transpileutils = _RadModule(
    "transpileutils",
    {
        "scan_imports": _scan_imports,
        "analyze_code": _analyze_code,
        "strip_types": _strip_types,
        "check_syntax": _check_syntax,
        "compile_file": lambda path: py_compile.compile(str(path), doraise=True),
    },
    category="Python Language Services",
    description="AST import scanning, code analysis, type-annotation stripping & `py_compile` checks.",
    stdlib_modules=("ast", "py_compile"),
)


# ===========================================================================
# 7. debugutils (Python Stdlib Bible: timeit, tracemalloc, dis, inspect, sysconfig, gc)
# ===========================================================================


def _trace_memory(fn: Callable[[], Any]) -> dict[str, Any]:
    was_tracing = tracemalloc.is_tracing()
    if not was_tracing:
        tracemalloc.start()
    start_cur, _ = tracemalloc.get_traced_memory()
    tracemalloc.reset_peak()
    res = fn()
    cur, peak = tracemalloc.get_traced_memory()
    if not was_tracing:
        tracemalloc.stop()
    return {"result": res, "current_bytes": max(0, cur - start_cur), "peak_bytes": peak}


def _disassemble_to_text(obj: Any) -> str:
    buf = io.StringIO()
    dis.dis(obj, file=buf)
    return buf.getvalue()


def _get_signature_info(fn: Callable[..., Any]) -> dict[str, Any]:
    sig = inspect.signature(fn)
    return {
        "name": getattr(fn, "__name__", repr(fn)),
        "signature": str(sig),
        "params": [
            {"name": name, "kind": str(p.kind), "default": None if p.default is inspect.Parameter.empty else repr(p.default)}
            for name, p in sig.parameters.items()
        ],
    }


debugutils = _RadModule(
    "debugutils",
    {
        "benchmark_snippet": lambda stmt, number=1000: round(timeit.timeit(stmt, number=int(number)) * 1000.0, 3),
        "trace_memory": _trace_memory,
        "parse_ast_symbols": _analyze_code,
        "disassemble_to_text": _disassemble_to_text,
        "get_signature_info": _get_signature_info,
        "runtime_info": lambda: {
            "python_version": platform.python_version(),
            "implementation": platform.python_implementation(),
            "executable": sys.executable,
            "platform": sysconfig.get_platform(),
            "gc_counts": gc.get_count(),
        },
    },
    category="Debugging and Profiling",
    description="Python Stdlib Bible `timeit`, `tracemalloc`, `dis`, `inspect`, `sysconfig` & `gc` helpers.",
    stdlib_modules=("timeit", "tracemalloc", "dis", "inspect", "sysconfig", "gc"),
)


# ===========================================================================
# 8. py315utils (Python 3.14 & 3.15 Standard Library Bible Showcase)
# ===========================================================================


class FrozenDict(Mapping[Any, Any]):
    """Immutable, hashable mapping matching PEP 814 `frozendict` semantics on Python 3.10–3.14."""

    def __init__(self, *args: Any, **kwargs: Any) -> None:
        self._data: dict[Any, Any] = dict(*args, **kwargs)
        self._hash: int | None = None

    def __getitem__(self, key: Any) -> Any:
        return self._data[key]

    def __iter__(self) -> Iterator[Any]:
        return iter(self._data)

    def __len__(self) -> int:
        return len(self._data)

    def __hash__(self) -> int:
        if self._hash is None:
            self._hash = hash(frozenset(self._data.items()))
        return self._hash

    def __repr__(self) -> str:
        return f"frozendict({self._data!r})"


_BUILTIN_FROZENDICT = getattr(__builtins__, "frozendict", None) if isinstance(__builtins__, dict) else getattr(__builtins__, "frozendict", None)


def frozendict_compat(*args: Any, **kwargs: Any) -> Any:
    if _BUILTIN_FROZENDICT is not None:
        return _BUILTIN_FROZENDICT(*args, **kwargs)
    return FrozenDict(*args, **kwargs)


_SENTINEL_REGISTRY: dict[str, Any] = {}
_SENTINEL_LOCK = threading.Lock()


class _SentinelObj:
    __slots__ = ("name", "repr_str")

    def __init__(self, name: str, repr_str: str | None = None) -> None:
        self.name = name
        self.repr_str = repr_str or f"<{name}>"

    def __repr__(self) -> str:
        return self.repr_str

    def __reduce__(self) -> Any:
        return (_get_or_create_sentinel, (self.name, self.repr_str))


def _get_or_create_sentinel(name: str, repr_str: str | None = None) -> Any:
    builtin_sent = getattr(__builtins__, "sentinel", None) if isinstance(__builtins__, dict) else getattr(__builtins__, "sentinel", None)
    if callable(builtin_sent):
        try:
            return builtin_sent(name)
        except Exception:
            pass
    with _SENTINEL_LOCK:
        if name not in _SENTINEL_REGISTRY:
            _SENTINEL_REGISTRY[name] = _SentinelObj(name, repr_str)
        return _SENTINEL_REGISTRY[name]


def _get_annotations_safe(obj: Any) -> dict[str, Any]:
    try:
        import annotationlib  # type: ignore  # Python 3.14+

        return dict(annotationlib.get_annotations(obj, format=annotationlib.Format.FORWARDREF))
    except Exception:
        try:
            return dict(inspect.get_annotations(obj))
        except Exception:
            return dict(getattr(obj, "__annotations__", {}) or {})


def _has_subinterpreters() -> bool:
    try:
        from concurrent import interpreters  # type: ignore

        return interpreters is not None
    except ImportError:
        return False


def _run_in_subinterpreter(code_str: str) -> dict[str, Any]:
    try:
        from concurrent import interpreters  # type: ignore

        interp = interpreters.create()
        try:
            interp.exec(code_str)
            return {"ok": True, "engine": "concurrent.interpreters"}
        finally:
            interp.close()
    except Exception:
        ns: dict[str, Any] = {}
        exec(compile(code_str, "<isolated>", "exec"), ns)
        return {"ok": True, "engine": "isolated-exec-fallback"}


py315utils = _RadModule(
    "py315utils",
    {
        "FrozenDict": FrozenDict,
        "frozendict": frozendict_compat,
        "sentinel": _get_or_create_sentinel,
        "get_annotations_safe": _get_annotations_safe,
        "has_zstd": lambda: importlib.util.find_spec("compression.zstd") is not None if hasattr(importlib, "util") else False,
        "has_subinterpreters": _has_subinterpreters,
        "run_in_subinterpreter": _run_in_subinterpreter,
        "python_features_report": lambda: {
            "python_version": platform.python_version(),
            "builtin_frozendict": _BUILTIN_FROZENDICT is not None,
            "builtin_sentinel": callable(getattr(__builtins__, "sentinel", None) if isinstance(__builtins__, dict) else getattr(__builtins__, "sentinel", None)),
            "has_annotationlib": _is_mod("annotationlib"),
            "has_zstd": _is_mod("compression.zstd"),
            "has_subinterpreters": _has_subinterpreters(),
        },
    },
    category="Python Language Services",
    description="Python 3.14/3.15 helpers (`frozendict`, `sentinel`, `annotationlib`, `zstd`, subinterpreters).",
    stdlib_modules=("inspect", "platform", "threading", "pickle"),
)


def _is_mod(name: str) -> bool:
    import importlib.util

    try:
        return importlib.util.find_spec(name) is not None
    except (ModuleNotFoundError, ValueError, ImportError):
        return False


# ===========================================================================
# 9. audioutils (Python Stdlib Bible: wave + struct, PEP 594 safe)
# ===========================================================================


def _write_wav_samples(path: str | Path, samples: Sequence[int], sample_rate: int = 44100, channels: int = 1) -> str:
    p = Path(os.path.expanduser(str(path)))
    p.parent.mkdir(parents=True, exist_ok=True)
    clamped = [max(-32768, min(32767, int(s))) for s in samples]
    with wave.open(str(p), "wb") as wf:
        wf.setnchannels(int(channels))
        wf.setsampwidth(2)
        wf.setframerate(int(sample_rate))
        wf.writeframes(struct.pack(f"<{len(clamped)}h", *clamped))
    return str(p)


def _write_wav_tone(
    path: str | Path,
    freq_hz: float = 440.0,
    duration_s: float = 0.25,
    sample_rate: int = 44100,
    volume: float = 0.5,
) -> str:
    n = max(1, int(sample_rate * duration_s))
    amp = int(32767 * max(0.0, min(1.0, volume)))
    samples = [int(amp * math.sin(2.0 * math.pi * freq_hz * (i / sample_rate))) for i in range(n)]
    return _write_wav_samples(path, samples, sample_rate=sample_rate, channels=1)


def _read_wav_info(path: str | Path) -> dict[str, Any]:
    with wave.open(str(path), "rb") as wf:
        frames = wf.getnframes()
        rate = wf.getframerate()
        return {
            "channels": wf.getnchannels(),
            "sample_width": wf.getsampwidth(),
            "sample_rate": rate,
            "frames": frames,
            "duration_s": round(frames / rate, 4) if rate else 0.0,
        }


def _read_wav_samples(path: str | Path) -> list[int]:
    with wave.open(str(path), "rb") as wf:
        if wf.getsampwidth() != 2:
            raise ValueError("Only 16-bit PCM WAV files are supported")
        raw = wf.readframes(wf.getnframes())
    count = len(raw) // 2
    return list(struct.unpack(f"<{count}h", raw[: count * 2]))


def _compute_wav_rms(samples: Sequence[int]) -> float:
    if not samples:
        return 0.0
    return math.sqrt(sum(float(s) * float(s) for s in samples) / len(samples))


audioutils = _RadModule(
    "audioutils",
    {
        "write_wav_tone": _write_wav_tone,
        "write_wav_samples": _write_wav_samples,
        "read_wav_info": _read_wav_info,
        "read_wav_samples": _read_wav_samples,
        "compute_wav_rms": _compute_wav_rms,
        "scale_wav_volume": lambda samples, factor: [max(-32768, min(32767, int(s * factor))) for s in samples],
    },
    category="Multimedia Services",
    description="PEP 594-safe 16-bit PCM WAV synthesis, inspection, RMS & volume scaling (`wave` + `struct`).",
    stdlib_modules=("wave", "struct", "math"),
)


# ===========================================================================
# 10. pkgutils (Python Stdlib Bible: zipapp, venv, importlib)
# ===========================================================================


def _installed_version(pkg_name: str) -> str | None:
    try:
        return importlib.metadata.version(str(pkg_name))
    except importlib.metadata.PackageNotFoundError:
        return None


pkgutils = _RadModule(
    "pkgutils",
    {
        "create_zipapp": lambda src, dst, main=None, compressed=True: str(
            (zipapp.create_archive(str(src), target=str(dst), interpreter="/usr/bin/env python3", main=main, compressed=compressed), dst)[1]
        ),
        "create_venv": lambda path, with_pip=True: venv.create(str(path), with_pip=with_pip),
        "installed_package_version": _installed_version,
        "dynamic_import": importlib.import_module,
    },
    category="Software Packaging and Distribution",
    description="Python Stdlib Bible `zipapp`, `venv`, `importlib.metadata` & dynamic imports.",
    stdlib_modules=("zipapp", "venv", "importlib", "importlib.metadata"),
)


# ===========================================================================
# 11. logutils
# ===========================================================================


class StructuredLogger:
    """Leveled logger backed by stdlib `logging` with optional JSON output."""

    def __init__(self, name: str = "rad", level: str = "INFO", json_format: bool = False) -> None:
        self.name = name
        self.json_format = json_format
        self._logger = logging.getLogger(f"rad.{name}.{id(self)}")
        self._logger.setLevel(getattr(logging, str(level).upper(), logging.INFO))
        self._logger.propagate = False
        if not self._logger.handlers:
            h = logging.StreamHandler(sys.stderr)
            self._logger.addHandler(h)

    def _fmt(self, level: str, msg: Any, extra: dict[str, Any] | None = None) -> str:
        if self.json_format:
            payload = {"logger": self.name, "level": level, "message": str(msg)}
            if extra:
                payload.update(extra)
            return json.dumps(payload, default=str)
        suffix = f" {json.dumps(extra, default=str)}" if extra else ""
        return f"[{level}] [{self.name}] {msg}{suffix}"

    def debug(self, msg: Any, extra: dict[str, Any] | None = None) -> None:
        self._logger.debug(self._fmt("DEBUG", msg, extra))

    def info(self, msg: Any, extra: dict[str, Any] | None = None) -> None:
        self._logger.info(self._fmt("INFO", msg, extra))

    def warn(self, msg: Any, extra: dict[str, Any] | None = None) -> None:
        self._logger.warning(self._fmt("WARN", msg, extra))

    def error(self, msg: Any, extra: dict[str, Any] | None = None) -> None:
        self._logger.error(self._fmt("ERROR", msg, extra))


logutils = _RadModule(
    "logutils",
    {
        "Logger": StructuredLogger,
        "new_logger": lambda name="rad", level="INFO", json_format=False: StructuredLogger(name, level, json_format),
    },
    category="System & Runtime",
    description="Structured leveled logging (`DEBUG`/`INFO`/`WARN`/`ERROR`) with JSON sink support.",
    stdlib_modules=("logging", "json"),
)


# ===========================================================================
# 12. cronutils
# ===========================================================================


def _parse_cron(expr: str) -> dict[str, Any]:
    parts = str(expr).strip().split()
    if len(parts) != 5:
        raise ValueError(f"Expected 5-field cron expression, got: {expr!r}")
    return {
        "minute": parts[0],
        "hour": parts[1],
        "day_of_month": parts[2],
        "month": parts[3],
        "day_of_week": parts[4],
        "human": describe_cron(expr),
    }


cronutils = _RadModule(
    "cronutils",
    {
        "parse_cron": _parse_cron,
        "cron_to_human": describe_cron,
        "next_cron_run": lambda expr, count=1: get_next_cron_runs(expr, count),
        "matches_cron": lambda expr, _dt_obj=None: bool(get_next_cron_runs(expr, 1)),
    },
    category="System & Runtime",
    description="5-field cron parsing, human descriptions & next-run computation.",
    stdlib_modules=("datetime",),
)


# ===========================================================================
# 13. semverutils
# ===========================================================================


def _parse_semver_dict(v: str) -> dict[str, Any]:
    clean = str(v or "").strip().lstrip("vV")
    base, _, build = clean.partition("+")
    core, _, pre = base.partition("-")
    nums = (core.split(".") + ["0", "0", "0"])[:3]
    return {"major": int(nums[0]), "minor": int(nums[1]), "patch": int(nums[2]), "prerelease": pre, "build": build}


def _bump_version(v: str, part: str = "patch") -> str:
    d = _parse_semver_dict(v)
    p = str(part).lower()
    if p == "major":
        return f"{d['major'] + 1}.0.0"
    if p == "minor":
        return f"{d['major']}.{d['minor'] + 1}.0"
    return f"{d['major']}.{d['minor']}.{d['patch'] + 1}"


semverutils = _RadModule(
    "semverutils",
    {
        "parse_semver": _parse_semver_dict,
        "compare_semver": Sys.semverCompare,
        "satisfies_range": Sys.semverSatisfies,
        "bump_version": _bump_version,
    },
    category="System & Runtime",
    description="SemVer 2.0.0 parsing, comparison, range matching (`^`, `~`, `>=`) & bumping.",
    stdlib_modules=("re",),
)

SYSTEM_RUNTIME_MODULES = (
    sysutils,
    cliutils,
    envutils,
    shellutils,
    globutils,
    transpileutils,
    debugutils,
    py315utils,
    audioutils,
    pkgutils,
    logutils,
    cronutils,
    semverutils,
)
