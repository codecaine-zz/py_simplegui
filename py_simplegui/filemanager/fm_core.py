"""Shared File Manager runtime context, safety guards, atomic FS primitives, and SCREENSHOT_MODE helpers.

Ported from `bun_rad_studio/src/features/filemanager/fmCore.ts`.
"""
from __future__ import annotations

import os
import posixpath
import ntpath
import secrets
import shutil
import stat
import subprocess
import sys
from dataclasses import dataclass, field
from pathlib import Path
from typing import Any, Callable, Iterable, Optional, TypeVar

from .fm_paths import (
    FmError,
    Platform,
    describe_fs_error,
    is_same_or_inside,
    path_module,
    platform_name,
    protected_reason,
)

T = TypeVar("T")
R = TypeVar("R")


def is_screenshot_mode() -> bool:
    return os.environ.get("SCREENSHOT_MODE") == "1"


def screenshot_demo_user() -> str:
    return "demo"


def screenshot_demo_host() -> str:
    return "studio-workstation.local"


def redact_sensitive_text(text: str, *, home: Optional[str] = None) -> str:
    """Replaces local user/host/path identifiers with synthetic demo values when SCREENSHOT_MODE=1."""
    if not is_screenshot_mode() or not text:
        return text
    out = text
    real_home = str(Path.home())
    if real_home and real_home != "/tmp/demo":
        out = out.replace(real_home, "/tmp/demo")
    if home and home != "/tmp/demo" and home.startswith("/Users/"):
        out = out.replace(home, "/tmp/demo")
    real_user = os.environ.get("USER") or os.environ.get("USERNAME") or ""
    if real_user and real_user != "demo":
        out = out.replace(f"/Users/{real_user}", "/tmp/demo")
        out = out.replace(f"/home/{real_user}", "/tmp/demo")
    return out


def default_launch(command: str, args: list[str]) -> None:
    kwargs: dict[str, Any] = {
        "stdin": subprocess.DEVNULL,
        "stdout": subprocess.DEVNULL,
        "stderr": subprocess.DEVNULL,
        "start_new_session": True,
    }
    subprocess.Popen([command, *args], **kwargs)


def write_clipboard_sync(text: str) -> bool:
    try:
        data = text.encode("utf-8")
        if sys.platform == "darwin":
            for bin_path in ("pbcopy", "/usr/bin/pbcopy"):
                try:
                    proc = subprocess.run([bin_path], input=data, timeout=3, check=False)
                    if proc.returncode == 0:
                        return True
                except OSError:
                    pass
            return False
        if sys.platform == "win32":
            proc = subprocess.run(["clip"], input=text.encode("utf-16-le"), timeout=3, check=False)
            return proc.returncode == 0
        for cmd in (["wl-copy"], ["xclip", "-selection", "clipboard"], ["xsel", "--clipboard", "--input"]):
            try:
                proc = subprocess.run(cmd, input=data, stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL, timeout=3, check=False)
                if proc.returncode == 0:
                    return True
            except OSError:
                pass
    except Exception:
        pass
    return False


def read_clipboard_text_sync() -> Optional[str]:
    try:
        if sys.platform == "darwin":
            for bin_path in ("pbpaste", "/usr/bin/pbpaste"):
                try:
                    proc = subprocess.run([bin_path], capture_output=True, text=True, timeout=3, check=False)
                    if proc.returncode == 0:
                        return proc.stdout
                except OSError:
                    pass
        elif sys.platform == "win32":
            proc = subprocess.run(
                ["powershell", "-NoProfile", "-Command", "Get-Clipboard -Raw"],
                capture_output=True, text=True, timeout=3, check=False,
            )
            if proc.returncode == 0:
                return proc.stdout
        else:
            for cmd in (["wl-paste", "--no-newline"], ["xclip", "-selection", "clipboard", "-o"], ["xsel", "--clipboard", "--output"]):
                try:
                    proc = subprocess.run(cmd, capture_output=True, text=True, timeout=3, check=False)
                    if proc.returncode == 0:
                        return proc.stdout
                except OSError:
                    pass
    except Exception:
        pass
    return None


@dataclass
class FmContext:
    platform: Platform
    arch: str
    home: str
    data_dir: str
    trash_root: str
    sandbox_root: Optional[str] = None
    allow_private_downloads: bool = False
    require_serve_lan_confirm: bool = True
    tool_dirs: Optional[list[str]] = None
    launch: Callable[[str, list[str]], None] = default_launch
    editor_hooks: dict[str, Any] = field(default_factory=dict)
    clipboard: dict[str, Any] = field(default_factory=dict)
    jobs: Any = None
    secrets_hooks: dict[str, Any] = field(default_factory=dict)
    databases_hooks: dict[str, Any] = field(default_factory=dict)
    graveyard_dir: Optional[str] = None
    subdomains_hooks: dict[str, Any] = field(default_factory=dict)
    tasks_hooks: dict[str, Any] = field(default_factory=dict)
    sysinfo_hooks: dict[str, Any] = field(default_factory=dict)
    ollama_opts: dict[str, Any] = field(default_factory=dict)
    disposers: list[Callable[[], None]] = field(default_factory=list)
    state: dict[str, Any] = field(default_factory=dict)


def create_context(
    *,
    platform: Optional[Platform] = None,
    arch: Optional[str] = None,
    home: Optional[str] = None,
    data_dir: Optional[str] = None,
    sandbox_root: Optional[str] = None,
    allow_private_downloads: bool = False,
    require_serve_lan_confirm: bool = True,
    tool_dirs: Optional[list[str]] = None,
    launch: Optional[Callable[[str, list[str]], None]] = None,
    clipboard: Optional[dict[str, Any]] = None,
    editor_hooks: Optional[dict[str, Any]] = None,
    graveyard_dir: Optional[str] = None,
    jobs: Any = None,
    ollama_opts: Optional[dict[str, Any]] = None,
) -> FmContext:
    plat = platform or platform_name()
    raw_home = home or os.environ.get("FM_HOME") or str(Path.home())
    mod = path_module(plat, raw_home)
    resolved_home = mod.normpath(mod.abspath(raw_home))
    resolved_data = mod.normpath(
        mod.abspath(data_dir or os.environ.get("FM_DATA_DIR") or mod.join(resolved_home, ".bun_rad_studio"))
    )
    resolved_sandbox = mod.normpath(mod.abspath(sandbox_root)) if sandbox_root else None
    resolved_graveyard = mod.normpath(mod.abspath(graveyard_dir)) if graveyard_dir else None

    if jobs is None:
        from .fm_jobs import create_job_hub, history_hooks
        jobs = create_job_hub(2, history_hooks(resolved_data))

    clip = {"writeText": write_clipboard_sync, "readText": read_clipboard_text_sync}
    if clipboard:
        clip.update(clipboard)

    ed_hooks = {
        "which": shutil.which,
        "env": dict(os.environ),
    }
    if editor_hooks:
        ed_hooks.update(editor_hooks)

    machine = os.uname().machine if hasattr(os, "uname") else "arm64"
    norm_arch = arch or ("arm64" if "arm" in machine.lower() or "aarch64" in machine.lower() else "x64")

    return FmContext(
        platform=plat,
        arch=norm_arch,
        home=resolved_home,
        data_dir=resolved_data,
        trash_root=mod.join(resolved_data, "file_manager_trash"),
        sandbox_root=resolved_sandbox,
        allow_private_downloads=allow_private_downloads,
        require_serve_lan_confirm=require_serve_lan_confirm,
        tool_dirs=list(tool_dirs) if tool_dirs else None,
        launch=launch or default_launch,
        editor_hooks=ed_hooks,
        clipboard=clip,
        jobs=jobs,
        graveyard_dir=resolved_graveyard,
        ollama_opts=dict(ollama_opts or {}),
    )


def path_api(ctx: FmContext):
    return path_module(ctx.platform, ctx.home)


def absolute_path(ctx: FmContext, raw: object) -> str:
    if not isinstance(raw, str) or not raw.strip():
        raise FmError("BAD_PATH", "No location was given.")
    if "\0" in raw:
        raise FmError("BAD_PATH", "That location isn't valid.")
    mod = path_module(ctx.platform, raw)
    if not mod.isabs(raw):
        raise FmError("BAD_PATH", "That location isn't a full path.")
    resolved = mod.normpath(raw)
    if ctx.sandbox_root:
        if not is_same_or_inside(resolved, ctx.sandbox_root, ctx.platform):
            raise FmError("PROTECTED", "That location is outside the allowed workspace.")
        if ctx.platform == platform_name():
            real = deepest_real_path(resolved)
            real_root = deepest_real_path(ctx.sandbox_root) or ctx.sandbox_root
            if real and real_root and not is_same_or_inside(real, real_root, ctx.platform):
                raise FmError("PROTECTED", "That location is outside the allowed workspace.")
    return resolved


def deepest_real_path(target: str) -> Optional[str]:
    try:
        cur = os.path.abspath(target)
        tail: list[str] = []
        for _ in range(64):
            try:
                real = os.path.realpath(cur)
                return os.path.join(real, *reversed(tail)) if tail else real
            except OSError:
                parent = os.path.dirname(cur)
                if parent == cur:
                    return None
                tail.append(os.path.basename(cur))
                cur = parent
    except Exception:
        return None
    return None


def assert_modifiable(ctx: FmContext, target: str) -> None:
    reason = protected_reason(
        target,
        platform=ctx.platform,
        home=ctx.home,
        extra_protected=[ctx.trash_root],
        kind="modify",
    )
    if reason:
        raise FmError("PROTECTED", reason)
    if ctx.platform == platform_name():
        mod = path_api(ctx)
        parent_real = deepest_real_path(mod.dirname(target))
        if parent_real:
            real_target = mod.join(parent_real, mod.basename(target))
            real_home = deepest_real_path(ctx.home) or ctx.home
            real_trash = deepest_real_path(ctx.trash_root) or ctx.trash_root
            real_reason = protected_reason(
                real_target,
                platform=ctx.platform,
                home=real_home,
                extra_protected=[real_trash],
                kind="modify",
            )
            if real_reason:
                raise FmError("PROTECTED", real_reason)


def assert_creatable(ctx: FmContext, parent: str) -> None:
    reason = protected_reason(
        parent,
        platform=ctx.platform,
        home=ctx.home,
        extra_protected=[ctx.trash_root],
        kind="create",
    )
    if reason:
        raise FmError("PROTECTED", reason)
    if ctx.platform == platform_name():
        real_parent = deepest_real_path(parent)
        if real_parent:
            real_home = deepest_real_path(ctx.home) or ctx.home
            real_trash = deepest_real_path(ctx.trash_root) or ctx.trash_root
            real_reason = protected_reason(
                real_parent,
                platform=ctx.platform,
                home=real_home,
                extra_protected=[real_trash],
                kind="create",
            )
            if real_reason:
                raise FmError("PROTECTED", real_reason)


def atomic_write_bytes(path: str, data: bytes, mode: int = 0o600) -> None:
    """Atomically write bytes via O_CREAT|O_EXCL temporary file and os.replace."""
    parent = os.path.dirname(os.path.abspath(path))
    if parent:
        os.makedirs(parent, exist_ok=True)
    tmp_path = os.path.join(parent, f".{os.path.basename(path)}.tmp.{os.getpid()}.{secrets.token_hex(6)}")
    fd = os.open(tmp_path, os.O_WRONLY | os.O_CREAT | os.O_EXCL, mode)
    try:
        with os.fdopen(fd, "wb") as fh:
            fh.write(data)
            fh.flush()
            try:
                os.fsync(fh.fileno())
            except OSError:
                pass
        os.replace(tmp_path, path)
    except Exception:
        try:
            os.unlink(tmp_path)
        except OSError:
            pass
        raise


def assert_modifiable_target(ctx: FmContext, target_path: str) -> None:
    """Validate target is not protected, outside sandbox, or a symlink."""
    assert_modifiable(ctx, target_path)
    if ctx.platform == platform_name():
        if os.path.islink(target_path):
            raise FmError("PROTECTED", "Symlink targets cannot be overwritten directly.")
        real = deepest_real_path(target_path)
        if real:
            if ctx.sandbox_root:
                real_root = deepest_real_path(ctx.sandbox_root) or ctx.sandbox_root
                if real_root and not is_same_or_inside(real, real_root, ctx.platform):
                    raise FmError("PROTECTED", "That location is outside the allowed workspace.")
            real_home = deepest_real_path(ctx.home) or ctx.home
            real_trash = deepest_real_path(ctx.trash_root) or ctx.trash_root
            real_reason = protected_reason(
                real,
                platform=ctx.platform,
                home=real_home,
                extra_protected=[real_trash],
                kind="modify",
            )
            if real_reason:
                raise FmError("PROTECTED", real_reason)


def assert_readable(ctx: FmContext, target_path: Any) -> str:
    """Validate readable file path within sandbox and outside trash_root; returns realpath."""
    p = absolute_path(ctx, target_path)
    real = os.path.realpath(p)
    real_trash = deepest_real_path(ctx.trash_root) or ctx.trash_root
    if real_trash and is_same_or_inside(real, real_trash, ctx.platform):
        raise FmError("PROTECTED", "Recycle Bin internals cannot be read directly.")
    if ctx.sandbox_root:
        real_root = deepest_real_path(ctx.sandbox_root) or ctx.sandbox_root
        if real_root and not is_same_or_inside(real, real_root, ctx.platform):
            raise FmError("PROTECTED", "That location is outside the allowed workspace.")
    if not os.path.isfile(real):
        raise FmError("NOT_FOUND", "That file does not exist.")
    return real


def safe_save_text(ctx: FmContext, raw_path: Any, text: str, *, mode: int = 0o644) -> str:
    """Safely validate parent/target and atomically save UTF-8 text."""
    p = absolute_path(ctx, raw_path)
    mod = path_api(ctx)
    assert_creatable(ctx, mod.dirname(p))
    assert_modifiable_target(ctx, p)
    atomic_write_bytes(p, ("" if text is None else str(text)).encode("utf-8"), mode=mode)
    return p


def lstat_or_null(target: str) -> Optional[os.stat_result]:
    try:
        return os.lstat(target)
    except FileNotFoundError:
        return None
    except NotADirectoryError:
        return None


def exists(target: str) -> bool:
    return lstat_or_null(target) is not None


def assert_folder(target: str, what: str = "That location") -> None:
    try:
        st = os.stat(target)
    except FileNotFoundError:
        raise FmError("NOT_FOUND", f"{what} doesn't exist.")
    if not stat.S_ISDIR(st.st_mode):
        raise FmError("NOT_A_FOLDER", f"{what} isn't a folder.")


def copy_tree(source: str, destination: str) -> None:
    st = os.lstat(source)
    if stat.S_ISDIR(st.st_mode):
        shutil.copytree(source, destination, symlinks=True, dirs_exist_ok=False)
    elif stat.S_ISLNK(st.st_mode):
        os.symlink(os.readlink(source), destination)
    else:
        if exists(destination):
            raise FileExistsError(destination)
        shutil.copy2(source, destination, follow_symlinks=False)


def move_tree(source: str, destination: str) -> None:
    try:
        os.rename(source, destination)
        return
    except OSError as exc:
        import errno
        if exc.errno != errno.EXDEV:
            raise
    copy_tree(source, destination)
    try:
        if os.path.isdir(source) and not os.path.islink(source):
            shutil.rmtree(source)
        else:
            os.unlink(source)
    except Exception as exc:
        raise FmError(
            "PARTIAL_MOVE",
            "The item was copied to the new place, but the original could not be removed. Both copies still exist.",
        ) from exc


def same_entry(a: str, b: str) -> bool:
    try:
        sa, sb = os.lstat(a), os.lstat(b)
        return sa.st_ino != 0 and sa.st_ino == sb.st_ino and sa.st_dev == sb.st_dev
    except OSError:
        return False


def assert_not_into_itself(ctx: FmContext, source: str, dest_dir: str) -> None:
    if is_same_or_inside(dest_dir, source, ctx.platform):
        raise FmError("INTO_ITSELF", "A folder can't be placed inside itself.")
    if ctx.platform == platform_name():
        real_source = deepest_real_path(source)
        real_dest = deepest_real_path(dest_dir)
        if real_source and real_dest and is_same_or_inside(real_dest, real_source, ctx.platform):
            raise FmError("INTO_ITSELF", "A folder can't be placed inside itself.")


def each_item(
    items: Iterable[T],
    fn: Callable[[T], R],
    describe: Callable[[BaseException], dict[str, str]] = describe_fs_error,
) -> list[dict[str, Any]]:
    out: list[dict[str, Any]] = []
    for item in items:
        try:
            out.append({"ok": True, "value": fn(item)})
        except Exception as exc:
            err = describe(exc)
            out.append({"ok": False, "code": err["code"], "message": err["message"]})
    return out
