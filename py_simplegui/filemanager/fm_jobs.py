"""Background jobs hub and persistent File Manager operation history.

Ported from `bun_rad_studio/src/features/filemanager/fmJobs.ts`, `fmOpHistory.ts`, and `fmFileOps.ts`.
"""
from __future__ import annotations

import copy
import json
import os
import queue
import secrets
import shutil
import subprocess
import threading
import time
from collections import deque
from pathlib import Path
from typing import Any, Callable, Optional

from .fm_core import atomic_write_bytes
from .fm_paths import FmError, describe_fs_error

MAX_TAIL = 8000
MAX_JOBS = 30
MAX_HISTORY = 100


class StepSkip(Exception):
    """Signals a step intentionally skipped by conflict policy rather than failed."""

    def __init__(self, message: str) -> None:
        super().__init__(message)
        self.message = message


def last_lines(text: str, count: int = 1) -> str:
    import re
    cleaned = re.sub(r"\x1b\[[0-9;?]*[A-Za-z]", "", text or "")
    lines = [ln.strip() for ln in re.split(r"\r?\n|\r", cleaned) if ln.strip()]
    return "\n".join(lines[-count:])[:400]


def _history_file(data_dir: str) -> str:
    return os.path.join(data_dir, "file_manager_history.json")


def load_history(ctx, active_job_ids: Optional[set[str]] = None) -> list[dict[str, Any]]:
    path = _history_file(ctx.data_dir)
    try:
        items = json.loads(Path(path).read_text("utf-8"))
        if not isinstance(items, list):
            return []
        active = active_job_ids or set()
        out = []
        for it in items:
            if isinstance(it, dict):
                copy_it = dict(it)
                if copy_it.get("state") in ("running", "waiting") and copy_it.get("id") not in active:
                    copy_it["state"] = "cancelled"
                out.append(copy_it)
        return out
    except Exception:
        return []


def clear_history(ctx) -> int:
    path = _history_file(ctx.data_dir)
    items = load_history(ctx)
    removed = len(items)
    try:
        os.unlink(path)
    except FileNotFoundError:
        pass
    return removed


def _save_history_entry(data_dir: str, entry: dict[str, Any]) -> None:
    os.makedirs(data_dir, exist_ok=True)
    path = _history_file(data_dir)
    try:
        items = json.loads(Path(path).read_text("utf-8"))
        if not isinstance(items, list):
            items = []
    except Exception:
        items = []
    items = [it for it in items if isinstance(it, dict) and it.get("id") != entry.get("id")]
    items.append(entry)
    items = items[-MAX_HISTORY:]
    atomic_write_bytes(path, json.dumps(items, indent=2).encode("utf-8"), mode=0o600)


def history_hooks(data_dir: str) -> dict[str, Callable[[dict[str, Any]], None]]:
    lock = threading.Lock()

    def _record(view: dict[str, Any]) -> None:
        if view.get("kind") not in ("copy", "move", "rename", "delete"):
            return
        with lock:
            entry = {
                "id": view["id"],
                "kind": view["kind"],
                "title": view["title"],
                "state": view["state"],
                "startedAt": view["startedAt"],
                "finishedAt": view["finishedAt"],
                "total": view["total"],
                "done": view["done"],
                "failed": view["failed"],
                "skipped": view["skipped"],
                "items": [s.get("item") for s in view.get("steps", []) if s.get("item")],
            }
            _save_history_entry(data_dir, entry)

    return {"onStart": _record, "onFinish": _record}


class JobHub:
    def __init__(self, max_running: int = 2, hooks: Optional[dict[str, Any]] = None) -> None:
        self._max_running = max(1, max_running)
        self._hooks = hooks or {}
        self._lock = threading.Lock()
        self._jobs: list[dict[str, Any]] = []
        self._waiting: queue.Queue[str] = queue.Queue()
        self._running = 0

    def _trim_locked(self) -> None:
        while len(self._jobs) > MAX_JOBS:
            idx = next((i for i, j in enumerate(self._jobs) if j["view"]["state"] not in ("running", "waiting")), -1)
            if idx < 0:
                break
            self._jobs.pop(idx)

    def start(self, spec: dict[str, Any]) -> dict[str, Any]:
        jid = secrets.token_hex(8)
        steps_spec = spec.get("steps") or []
        steps_view = []
        for s in steps_spec:
            it = s.get("item")
            steps_view.append({
                "label": s.get("label", "Step"),
                "state": "waiting",
                "message": "",
                "output": None,
                "item": (
                    {"source": it["source"], "destination": it.get("destination"), "bytes": None, "files": None}
                    if it
                    else None
                ),
                "skipReason": None,
            })
        view = {
            "id": jid,
            "kind": spec.get("kind", "mixed"),
            "title": spec.get("title", "Background job"),
            "state": "waiting",
            "total": len(steps_spec),
            "done": 0,
            "failed": 0,
            "skipped": 0,
            "progress": {
                "measuring": False,
                "bytesDone": 0,
                "bytesTotal": None,
                "filesDone": 0,
                "filesTotal": None,
            },
            "retryable": bool(spec.get("retryable", False)),
            "retryOf": spec.get("retryOf"),
            "retriedBy": None,
            "current": "",
            "steps": steps_view,
            "outputs": [],
            "log": "",
            "startedAt": int(time.time() * 1000),
            "finishedAt": None,
        }
        internal = {
            "view": view,
            "spec": spec,
            "cancelled": threading.Event(),
            "done_event": threading.Event(),
            "proc": None,
        }
        with self._lock:
            self._jobs.append(internal)
            self._trim_locked()
        self._schedule(internal)
        return dict(view)

    def _schedule(self, internal: dict[str, Any]) -> None:
        with self._lock:
            if self._running < self._max_running:
                self._running += 1
                t = threading.Thread(target=self._run_job, args=(internal,), daemon=True)
                t.start()
            else:
                self._waiting.put(internal["view"]["id"])

    def _run_job(self, internal: dict[str, Any]) -> None:
        view = internal["view"]
        spec = internal["spec"]
        cancel_ev: threading.Event = internal["cancelled"]
        try:
            view["state"] = "running"
            on_start = self._hooks.get("onStart")
            if on_start:
                try:
                    on_start(view)
                except Exception:
                    pass

            for idx, step_spec in enumerate(spec.get("steps", [])):
                sv = view["steps"][idx]
                if cancel_ev.is_set():
                    sv["state"] = "skipped"
                    sv["skipReason"] = "cancelled"
                    sv["message"] = "Cancelled."
                    view["skipped"] += 1
                    continue

                with self._lock:
                    sv["state"] = "running"
                    view["current"] = sv["label"]
                output = step_spec.get("output")
                try:
                    work = step_spec.get("work")
                    argv = step_spec.get("argv")
                    if work is not None:
                        def _log(msg: str) -> None:
                            with self._lock:
                                view["log"] = (view["log"] + msg)[-MAX_TAIL:]

                        def _prog_bytes(n: int) -> None:
                            with self._lock:
                                view["progress"]["bytesDone"] += n

                        def _prog_files(n: int = 1) -> None:
                            with self._lock:
                                view["progress"]["filesDone"] += n

                        def _prog_item(patch: dict[str, Any]) -> None:
                            with self._lock:
                                if sv["item"] is None:
                                    sv["item"] = {}
                                sv["item"].update(patch)

                        res_msg = work(cancel_ev, _log, {
                            "bytes": _prog_bytes,
                            "files": _prog_files,
                            "item": _prog_item,
                        })
                        with self._lock:
                            if res_msg:
                                sv["message"] = str(res_msg)
                            sv["state"] = "done"
                            sv["output"] = output
                            if output:
                                view["outputs"].append(output)
                            view["done"] += 1
                    elif argv:
                        step_timeout = float(step_spec.get("timeout") or 300.0)
                        step_deadline = time.monotonic() + step_timeout
                        proc = subprocess.Popen(
                            argv,
                            cwd=step_spec.get("cwd") or None,
                            stdout=subprocess.PIPE,
                            stderr=subprocess.STDOUT,
                            text=True,
                        )
                        with self._lock:
                            internal["proc"] = proc
                        out_lines: deque[str] = deque(maxlen=200)
                        timed_out = False
                        try:
                            assert proc.stdout is not None
                            for line in proc.stdout:
                                out_lines.append(line)
                                with self._lock:
                                    view["log"] = (view["log"] + line)[-MAX_TAIL:]
                                if cancel_ev.is_set() or time.monotonic() > step_deadline:
                                    timed_out = time.monotonic() > step_deadline and not cancel_ev.is_set()
                                    proc.terminate()
                                    break
                        finally:
                            try:
                                if proc.stdout is not None:
                                    proc.stdout.close()
                            except OSError:
                                pass
                            rem = max(0.5, step_deadline - time.monotonic())
                            try:
                                code = proc.wait(timeout=min(5.0, rem))
                            except subprocess.TimeoutExpired:
                                proc.terminate()
                                try:
                                    code = proc.wait(timeout=2.0)
                                except subprocess.TimeoutExpired:
                                    proc.kill()
                                    code = proc.wait(timeout=2.0)
                                timed_out = True
                            with self._lock:
                                internal["proc"] = None
                        if cancel_ev.is_set():
                            raise InterruptedError("Cancelled.")
                        if timed_out:
                            raise TimeoutError(f"Step timed out after {step_timeout:.0f}s.")
                        if code != 0:
                            err_txt = last_lines("".join(out_lines))
                            explain = step_spec.get("explain")
                            msg = explain(err_txt, code) if explain else (err_txt or f"Exited with code {code}")
                            raise RuntimeError(msg)
                        with self._lock:
                            sv["state"] = "done"
                            sv["output"] = output
                            if output:
                                view["outputs"].append(output)
                            view["done"] += 1
                    else:
                        with self._lock:
                            sv["state"] = "done"
                            view["done"] += 1
                except StepSkip as sk:
                    sv["state"] = "skipped"
                    sv["skipReason"] = "policy"
                    sv["message"] = sk.message
                    view["skipped"] += 1
                except Exception as exc:
                    if cancel_ev.is_set():
                        sv["state"] = "skipped"
                        sv["skipReason"] = "cancelled"
                        sv["message"] = "Cancelled."
                        view["skipped"] += 1
                    else:
                        sv["state"] = "failed"
                        sv["message"] = describe_fs_error(exc)["message"]
                        view["failed"] += 1
                        if output and os.path.exists(output):
                            try:
                                if os.path.isdir(output):
                                    shutil.rmtree(output, ignore_errors=True)
                                else:
                                    os.unlink(output)
                            except OSError:
                                pass

            view["current"] = ""
            view["finishedAt"] = int(time.time() * 1000)
            if cancel_ev.is_set():
                view["state"] = "cancelled"
            elif view["failed"] > 0:
                view["state"] = "failed"
            else:
                view["state"] = "done"
        finally:
            internal["done_event"].set()
            on_finish = self._hooks.get("onFinish")
            if on_finish:
                try:
                    on_finish(view)
                except Exception:
                    pass
            with self._lock:
                self._running = max(0, self._running - 1)
                while self._running < self._max_running and not self._waiting.empty():
                    nxt_id = self._waiting.get_nowait()
                    nxt = next((j for j in self._jobs if j["view"]["id"] == nxt_id), None)
                    if nxt and nxt["view"]["state"] == "waiting":
                        self._running += 1
                        threading.Thread(target=self._run_job, args=(nxt,), daemon=True).start()

    def list(self) -> list[dict[str, Any]]:
        with self._lock:
            return [copy.deepcopy(j["view"]) for j in self._jobs]

    def cancel(self, job_id: str) -> bool:
        with self._lock:
            target = next((j for j in self._jobs if j["view"]["id"] == job_id), None)
            if not target or target["view"]["state"] not in ("waiting", "running"):
                return False
            target["cancelled"].set()
            proc = target.get("proc")
            if proc is not None:
                try:
                    proc.terminate()
                except Exception:
                    pass
            return True

    def retry(self, job_id: str) -> Optional[dict[str, Any]]:
        with self._lock:
            orig = next((j for j in self._jobs if j["view"]["id"] == job_id), None)
            if not orig or not orig["view"].get("retryable"):
                return None
            retry_steps = []
            for sv, step_spec in zip(orig["view"]["steps"], orig["spec"].get("steps", [])):
                if sv["state"] == "failed" or (sv["state"] == "skipped" and sv.get("skipReason") == "cancelled"):
                    retry_steps.append(step_spec)
            if not retry_steps:
                return None
        new_view = self.start({
            **orig["spec"],
            "steps": retry_steps,
            "retryOf": orig["view"]["id"],
        })
        orig["view"]["retriedBy"] = new_view["id"]
        return new_view

    def clear_finished(self) -> int:
        with self._lock:
            before = len(self._jobs)
            self._jobs = [j for j in self._jobs if j["view"]["state"] in ("waiting", "running")]
            return before - len(self._jobs)

    def cancel_all(self) -> None:
        with self._lock:
            ids = [j["view"]["id"] for j in self._jobs]
        for jid in ids:
            self.cancel(jid)

    def when_done(self, job_id: str, timeout: float = 30.0) -> Optional[dict[str, Any]]:
        with self._lock:
            target = next((j for j in self._jobs if j["view"]["id"] == job_id), None)
        if not target:
            return None
        target["done_event"].wait(timeout)
        with self._lock:
            return copy.deepcopy(target["view"])


def create_job_hub(max_running: int = 2, hooks: Optional[dict[str, Any]] = None) -> JobHub:
    return JobHub(max_running=max_running, hooks=hooks)
