"""
What one run is doing: its steps, its LLM calls, and whether the LLM is down.

The pipelines wrap each LangGraph node in `traced()`. The active run travels in
a context variable, so checkers don't need a "run" parameter, and it works from
LangGraph's worker threads because LangGraph copies the context into them.
"""

import threading
import time
from contextlib import contextmanager
from contextvars import ContextVar
from dataclasses import asdict, dataclass, field
from datetime import datetime, timezone
from typing import Callable, List, Optional


@dataclass
class Step:
    name: str
    status: str = "pending"          # pending | running | done | error | skipped
    started_at: Optional[str] = None
    duration_ms: Optional[int] = None
    llm_calls: int = 0
    error: Optional[str] = None


@dataclass
class RunContext:
    steps: List[Step] = field(default_factory=list)
    use_cache: bool = True
    llm_calls: int = 0
    llm_down: Optional[str] = None   # once set, later LLM calls in this run fail fast
    on_change: Callable[["RunContext"], None] = lambda run: None
    lock: threading.RLock = field(default_factory=threading.RLock)

    def step(self, name: str) -> Step:
        with self.lock:
            for step in self.steps:
                if step.name == name:
                    return step
            self.steps.append(Step(name))
            return self.steps[-1]

    def count_llm_call(self, step: Optional[Step]) -> None:
        with self.lock:
            self.llm_calls += 1
            if step:
                step.llm_calls += 1

    def trace(self) -> list:
        with self.lock:
            return [asdict(s) for s in self.steps]


_run: ContextVar[Optional[RunContext]] = ContextVar("run", default=None)
_step: ContextVar[Optional[Step]] = ContextVar("step", default=None)


def current_run() -> Optional[RunContext]:
    return _run.get()


def current_step() -> Optional[Step]:
    return _step.get()


@contextmanager
def use_run(run: RunContext):
    token = _run.set(run)
    try:
        yield run
    finally:
        _run.reset(token)


def ensure_run():
    """The active run, or a new one when a pipeline is called on its own."""
    return use_run(current_run() or RunContext())


def plan(names: List[str]) -> None:
    """Announce the steps up front, so a UI can list them before they start."""
    run = current_run()
    if run:
        for name in names:
            run.step(name)
        run.on_change(run)


def traced(name: str, node: Callable[[dict], dict]) -> Callable[[dict], dict]:
    """Record a node's status, duration and LLM calls. A node reports its own
    failure by returning a "..._error" key."""

    def wrapper(state: dict) -> dict:
        run = current_run()
        if run is None:
            return node(state)
        step = run.step(name)
        step.status, step.started_at = "running", datetime.now(timezone.utc).isoformat()
        run.on_change(run)
        token, start = _step.set(step), time.perf_counter()
        try:
            update = node(state)
            step.error = next((v for k, v in update.items() if k.endswith("_error") and v), None)
            step.status = "error" if step.error else "done"
            return update
        except Exception as e:
            step.status, step.error = "error", str(e)
            raise
        finally:
            step.duration_ms = round((time.perf_counter() - start) * 1000)
            _step.reset(token)
            run.on_change(run)

    return wrapper


def finish_skipped() -> None:
    """Mark steps that never ran, for example after a syntax error."""
    run = current_run()
    if run:
        for step in run.steps:
            if step.status == "pending":
                step.status = "skipped"
        run.on_change(run)
