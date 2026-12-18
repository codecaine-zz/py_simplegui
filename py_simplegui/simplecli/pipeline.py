"""Sequential task execution pipeline for `py_simplegui.simplecli`."""

from __future__ import annotations

import asyncio
import inspect
import shutil
import sys
import time
from typing import Any, Callable

from .ansi import Ansi
from .types import PipelineStep


class Pipeline:
    """Sequential task execution pipeline with step timers and summary output."""

    def __init__(self, title: str, no_color: bool = False) -> None:
        self.title = title
        self.steps: list[PipelineStep] = []
        self.no_color = no_color

    def addStep(self, name: str, step_fn: Callable[[], Any]) -> "Pipeline":
        self.steps.append(PipelineStep(name=name, step_fn=step_fn))
        return self

    add_step = addStep
    step = addStep
    add = addStep

    def run(self) -> bool:
        cols = shutil.get_terminal_size((80, 24)).columns
        divider = "─" * min(60, cols)
        head = (
            f"▶ {self.title}"
            if self.no_color
            else f"{Ansi.bold(Ansi.cyan('▶'))} {Ansi.bold(self.title)}"
        )
        print(f"\n{head}")
        print(divider if self.no_color else Ansi.dim(divider))

        total_start = time.perf_counter()
        passed = 0
        failed = 0

        for idx, st in enumerate(self.steps, start=1):
            prefix = f"[{idx}/{len(self.steps)}] {st.name}"
            print(f"  ○ {prefix}...")
            step_start = time.perf_counter()
            ok = False
            caught = ""
            try:
                res = st.step_fn()
                if inspect.isawaitable(res):
                    res = asyncio.run(res)
                ok = bool(res)
            except Exception as exc:
                ok = False
                caught = str(exc)
            dur_ms = round((time.perf_counter() - step_start) * 1000)
            dur_str = f"({dur_ms} ms)" if self.no_color else Ansi.dim(f"({dur_ms} ms)")

            if ok:
                passed += 1
                check = "[OK]" if self.no_color else Ansi.green("✓")
                print(f"  {check} {prefix} {dur_str}")
            else:
                failed += 1
                cross = "[FAILED]" if self.no_color else Ansi.red("✖")
                badge = "[FAILED]" if self.no_color else Ansi.red("[FAILED]")
                print(f"  {cross} {prefix} {dur_str} {badge}")
                if caught:
                    msg = f"    {caught}"
                    print(msg if self.no_color else Ansi.red(msg), file=sys.stderr)
                break

        total_dur = f"{time.perf_counter() - total_start:.2f}"
        print(divider if self.no_color else Ansi.dim(divider))
        if failed == 0:
            tag = "SUCCESS" if self.no_color else Ansi.green(Ansi.bold("PIPELINE PASSED"))
            print(f"✨ {tag}: Completed {passed}/{len(self.steps)} steps in {total_dur}s\n")
            return True
        tag = "FAILED" if self.no_color else Ansi.red(Ansi.bold("PIPELINE FAILED"))
        print(f"✖ {tag}: Stopped at step {passed + 1}/{len(self.steps)} after {total_dur}s\n")
        return False
