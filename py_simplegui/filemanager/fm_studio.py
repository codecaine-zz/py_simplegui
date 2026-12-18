"""Native desktop (`pywebview`), browser, and headless `--server` launcher for Codecaine File Manager.

Ported from `bun_rad_studio/applications/file_manager_studio.ts`.
"""
from __future__ import annotations

import os
import shutil
import signal
import subprocess
import sys
import threading
import time
import urllib.parse
import webbrowser
from typing import Any, Optional

from .fm_cli import is_file_manager_cli_invocation, run_file_manager_cli
from .fm_core import (
    create_context,
    read_clipboard_text_sync,
    write_clipboard_sync,
)
from .fm_server import APP_NAME, FileManagerServer, start_file_manager_server
from .fm_window import (
    plan_window,
    read_window_prefs,
    reduce_report,
    reset_window_prefs,
    sanitize_window_state,
    window_data_dir,
    write_window_prefs,
)


def _arg_value(args: list[str], name: str) -> Optional[str]:
    if name in args:
        idx = args.index(name)
        if idx + 1 < len(args):
            return args[idx + 1]
    return None


def _find_python_with_webview() -> Optional[str]:
    """Find another installed Python 3 interpreter that has `pywebview` available."""
    cur_real = os.path.realpath(sys.executable) if sys.executable else ""
    candidates: list[str] = []
    for name in ("python3.13", "python3.12", "python3.14", "python3.11", "python3"):
        found = shutil.which(name)
        if found:
            candidates.append(found)
    for fixed in (
        "/Library/Frameworks/Python.framework/Versions/3.13/bin/python3",
        "/Library/Frameworks/Python.framework/Versions/3.12/bin/python3",
        "/Library/Frameworks/Python.framework/Versions/3.14/bin/python3",
        "/usr/local/bin/python3",
        "/opt/homebrew/bin/python3",
    ):
        if os.path.isfile(fixed):
            candidates.append(fixed)
    seen: set[str] = set()
    if cur_real:
        seen.add(cur_real)
    for cand in candidates:
        real = os.path.realpath(cand)
        if real in seen:
            continue
        seen.add(real)
        try:
            proc = subprocess.run(
                [cand, "-c", "import webview"],
                stdout=subprocess.DEVNULL,
                stderr=subprocess.DEVNULL,
                timeout=3,
                check=False,
            )
            if proc.returncode == 0:
                return cand
        except Exception:
            continue
    return None


class _FmJsBridge:
    def __init__(self, get_window, stop_cb, persist_cb, data_dir: str) -> None:
        self._get_window = get_window
        self._stop = stop_cb
        self._persist = persist_cb
        self._data_dir = data_dir

    def toggleNativeFullscreen(self) -> None:
        win = self._get_window()
        if win is not None:
            win.toggle_fullscreen()
            self._persist()

    def closeApp(self) -> None:
        self._persist()
        win = self._get_window()
        if win is not None:
            try:
                win.destroy()
            except Exception:
                pass
        self._stop()

    def clipboard_write(self, text: Any = "") -> bool:
        return write_clipboard_sync(text if isinstance(text, str) else str(text or ""))

    def clipboard_read(self) -> str:
        return read_clipboard_text_sync() or ""

    def fmWindowPoll(self) -> Optional[dict[str, Any]]:
        w = self._get_window()
        if w is None:
            return None
        return {
            "x": int(getattr(w, "x", 0)),
            "y": int(getattr(w, "y", 0)),
            "width": int(getattr(w, "width", 1280)),
            "height": int(getattr(w, "height", 820)),
            "maximized": False,
            "fullscreen": False,
            "screenWidth": 1440,
            "screenHeight": 900,
            "dpr": 2,
        }

    def fmWindowChanged(self, report: Any = None) -> dict[str, Any]:
        self._persist()
        return {"saved": True}

    def fmWindowSave(self, report: Any = None) -> dict[str, Any]:
        st = sanitize_window_state(report or self.fmWindowPoll())
        if st:
            prefs = read_window_prefs(self._data_dir)
            write_window_prefs(self._data_dir, {**prefs, "mode": "remember", "state": st})
        return read_window_prefs(self._data_dir)

    def fmWindowReset(self) -> dict[str, Any]:
        return reset_window_prefs(self._data_dir)

    def fmWindowApply(self, mode: str = "fill") -> dict[str, Any]:
        win = self._get_window()
        if mode == "fullscreen" and win is not None:
            win.toggle_fullscreen()
        return read_window_prefs(self._data_dir)

    def fmWindowAlwaysOnTop(self, on: bool = False) -> dict[str, Any]:
        win = self._get_window()
        if win is not None:
            try:
                win.on_top = bool(on)
            except Exception:
                pass
        return {"alwaysOnTop": bool(on)}


def create_file_manager_studio(
    *,
    port: int = 0,
    host: str = "127.0.0.1",
    start_path: Optional[str] = None,
    home: Optional[str] = None,
    data_dir: Optional[str] = None,
    tool_dirs: Optional[list[str]] = None,
    width: Optional[int] = None,
    height: Optional[int] = None,
    reset_window: bool = False,
    start_tool: Optional[str] = None,
    start_game: Optional[str] = None,
    start_max: bool = False,
    open_browser: bool = False,
) -> dict[str, Any]:
    d_dir = window_data_dir(home=home, data_dir=data_dir)
    if reset_window:
        reset_window_prefs(d_dir)

    ctx = create_context(home=home, data_dir=data_dir, tool_dirs=tool_dirs)
    server = start_file_manager_server(port=port, host=host, context=ctx, start_path=start_path)

    qs_params: dict[str, str] = {}
    if start_tool:
        qs_params["tool"] = start_tool
    if start_game:
        qs_params["game"] = start_game
    if start_max:
        qs_params["max"] = "1"
    qs = urllib.parse.urlencode(qs_params)
    url = f"http://{host}:{server.port}/" + (f"?{qs}" if qs else "")

    def run() -> None:
        print(f"📁 {APP_NAME} server running at: {url}", flush=True)
        if open_browser or os.environ.get("FM_OPEN_BROWSER") == "1":
            print(f"🌐 Opening the File Manager in your browser at: {url}", flush=True)
            webbrowser.open(url)
            try:
                while True:
                    time.sleep(0.5)
            except KeyboardInterrupt:
                pass
            finally:
                server.stop()
            return

        try:
            import webview
        except ModuleNotFoundError:
            server.stop()
            alt = _find_python_with_webview()
            if (
                alt
                and os.environ.get("FM_NO_REEXEC") != "1"
                and os.environ.get("FM_REEXEC_PY") != "1"
                and sys.argv
                and sys.argv[0] not in ("", "-c", "-")
            ):
                print(
                    f"📁 pywebview is not installed in {sys.executable}; relaunching with {alt}...",
                    flush=True,
                )
                env = {**os.environ, "FM_REEXEC_PY": "1"}
                os.execvpe(alt, [alt, *sys.argv], env)
            print(
                f"The desktop window isn't available (pywebview is not installed in {sys.executable}).",
                file=sys.stderr,
            )
            print(f"Install it with:  {sys.executable} -m pip install pywebview", file=sys.stderr)
            if alt:
                print(f"Or run with an interpreter that already has it:  {alt} {' '.join(sys.argv)}", file=sys.stderr)
            print(
                "To open the File Manager in your web browser instead, pass --browser (or --server for server-only mode).",
                file=sys.stderr,
            )
            raise SystemExit(1)

        prefs = read_window_prefs(d_dir)
        screens = [{"x": 0, "y": 0, "width": 1440, "height": 900, "work": {"x": 0, "y": 25, "width": 1440, "height": 875}}]
        plan = plan_window(prefs, screens, {"width": width or 1280, "height": height or 820})
        win_w = width or plan["width"]
        win_h = height or plan["height"]
        win_x = None if (width or height) else plan.get("x")
        win_y = None if (width or height) else plan.get("y")
        fullscreen = (not width and not height and plan.get("mode") == "fullscreen")

        holder: dict[str, Any] = {"win": None}

        def _persist() -> None:
            if width or height or holder["win"] is None:
                return
            try:
                w = holder["win"]
                state = sanitize_window_state({
                    "x": int(getattr(w, "x", 0)),
                    "y": int(getattr(w, "y", 0)),
                    "width": int(getattr(w, "width", win_w)),
                    "height": int(getattr(w, "height", win_h)),
                    "maximized": False,
                    "fullscreen": False,
                    "screenWidth": 1440,
                    "screenHeight": 900,
                    "dpr": 2,
                })
                if state:
                    res = reduce_report(read_window_prefs(d_dir), state)
                    if res["save"]:
                        write_window_prefs(d_dir, res["prefs"])
            except Exception:
                pass

        bridge = _FmJsBridge(lambda: holder["win"], server.stop, _persist, d_dir)
        kw: dict[str, Any] = {
            "url": url,
            "width": win_w,
            "height": win_h,
            "min_size": (640, 420),
            "resizable": True,
            "fullscreen": fullscreen,
            "js_api": bridge,
        }
        if win_x is not None and win_y is not None:
            kw["x"] = win_x
            kw["y"] = win_y
        win = webview.create_window(APP_NAME, **kw)
        holder["win"] = win

        def _on_loaded() -> None:
            try:
                win.evaluate_js(
                    "window.toggleNativeFullscreen = (...a) => window.pywebview.api.toggleNativeFullscreen(...a);"
                    "window.closeApp = (...a) => window.pywebview.api.closeApp(...a);"
                    "window.__radClipboardWrite = (...a) => window.pywebview.api.clipboard_write(...a);"
                    "window.__radClipboardRead = (...a) => window.pywebview.api.clipboard_read(...a);"
                    "window.fmWindowPoll = (...a) => window.pywebview.api.fmWindowPoll(...a);"
                    "window.fmWindowChanged = (...a) => window.pywebview.api.fmWindowChanged(...a);"
                    "window.fmWindowSave = (...a) => window.pywebview.api.fmWindowSave(...a);"
                    "window.fmWindowReset = (...a) => window.pywebview.api.fmWindowReset(...a);"
                    "window.fmWindowApply = (...a) => window.pywebview.api.fmWindowApply(...a);"
                    "window.fmWindowAlwaysOnTop = (...a) => window.pywebview.api.fmWindowAlwaysOnTop(...a);"
                )
            except Exception:
                pass

        win.events.loaded += _on_loaded
        win.events.closing += lambda: _persist()
        try:
            webview.start()
        finally:
            server.stop()

    return {"title": APP_NAME, "server": server, "url": url, "run": run}


def main(argv: Optional[list[str]] = None) -> int:
    args = list(sys.argv[1:] if argv is None else argv)
    if is_file_manager_cli_invocation(args):
        return run_file_manager_cli(args)

    port_raw = _arg_value(args, "--port") or os.environ.get("PORT") or "0"
    port = int(port_raw) if port_raw.isdigit() else 0
    start_path = _arg_value(args, "--path")
    start_tool = _arg_value(args, "--tool")
    start_game = _arg_value(args, "--game")
    start_max = "--max" in args
    open_browser = ("--browser" in args) or ("-b" in args) or (os.environ.get("FM_OPEN_BROWSER") == "1")
    home = _arg_value(args, "--home")
    data_dir = _arg_value(args, "--data-dir")
    tool_dirs_raw = _arg_value(args, "--tool-dirs")
    tool_dirs = [p for p in tool_dirs_raw.split(os.pathsep) if p] if tool_dirs_raw else None
    reset_win = "--reset-window" in args

    if ("--server" in args) or ("-s" in args):
        if reset_win:
            reset_window_prefs(window_data_dir(home=home, data_dir=data_dir))
            print("📁 The remembered window was forgotten: the File Manager fills the screen next time.")
        ctx = create_context(home=home, data_dir=data_dir, tool_dirs=tool_dirs)
        srv = start_file_manager_server(port=port, context=ctx, start_path=start_path)
        print(f"📁 {APP_NAME} server running at: http://127.0.0.1:{srv.port}/", flush=True)
        print(f"READY:{srv.port}", flush=True)

        stop_ev = threading.Event()

        def _sig(_signum, _frame) -> None:
            stop_ev.set()

        signal.signal(signal.SIGINT, _sig)
        signal.signal(signal.SIGTERM, _sig)

        parent_pid_raw = _arg_value(args, "--parent-pid")
        parent_pid = int(parent_pid_raw) if (parent_pid_raw and parent_pid_raw.isdigit()) else 0

        try:
            while not stop_ev.is_set():
                if parent_pid:
                    try:
                        os.kill(parent_pid, 0)
                    except OSError:
                        break
                stop_ev.wait(0.5)
        finally:
            srv.stop()
        return 0

    w_raw = _arg_value(args, "--width")
    h_raw = _arg_value(args, "--height")
    app = create_file_manager_studio(
        port=port,
        start_path=start_path,
        home=home,
        data_dir=data_dir,
        tool_dirs=tool_dirs,
        width=int(w_raw) if (w_raw and w_raw.isdigit()) else None,
        height=int(h_raw) if (h_raw and h_raw.isdigit()) else None,
        reset_window=reset_win,
        start_tool=start_tool,
        start_game=start_game,
        start_max=start_max,
        open_browser=open_browser,
    )
    app["run"]()
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
