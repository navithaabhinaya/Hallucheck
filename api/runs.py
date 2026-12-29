"""
Runs checks in the background and stores their progress and results.

LLM checks can take longer than a web request should, so a request only queues
the run and the UI polls it. Two workers are enough for one user, and keep a
free-tier LLM quota from being hit by many runs at once.
"""

import time
import uuid
from collections import Counter
from concurrent.futures import ThreadPoolExecutor
from datetime import datetime, timezone
from typing import Callable, List

import config
from services import findings as fmt
from services import store
from services.runtime import RunContext, use_run

_workers = ThreadPoolExecutor(max_workers=2, thread_name_prefix="run")


def _counts(findings: List[dict]) -> dict:
    counter = Counter(f["verdict"] for f in findings)
    return {verdict: counter[verdict] for verdict in fmt.ORDER}


def start(kind: str, title: str, checks: List[str], uses_llm: bool,
          pipeline: Callable[[], dict], to_findings: Callable[[dict], list]) -> str:
    run = {
        "id": uuid.uuid4().hex, "kind": kind, "status": "queued",
        "created_at": datetime.now(timezone.utc).isoformat(), "title": " ".join(title.split())[:120],
        "findings": [], "counts": _counts([]), "errors": [], "notes": [], "checks": checks,
        "model": f"{config.LLM_PROVIDER}/{config.MODEL_NAME}" if uses_llm else None,
        "llm_calls": 0, "latency_ms": None, "trace": [],
    }
    store.save_run(run)
    _workers.submit(_execute, run, pipeline, to_findings)
    return run["id"]


def _execute(run: dict, pipeline, to_findings) -> None:
    def progress(context: RunContext) -> None:
        run.update(trace=context.trace(), llm_calls=context.llm_calls)
        store.update_run(run)

    context, started = RunContext(on_change=progress), time.perf_counter()
    run["status"] = "running"
    store.update_run(run)
    try:
        with use_run(context):
            state = pipeline()
        findings = fmt.to_dicts(to_findings(state))
        errors = fmt.errors(state)
        result = {"findings": findings, "counts": _counts(findings), "errors": errors, "notes": fmt.notes(state),
                  "status": "partial" if errors else "done"}
    except Exception as e:  # a bug must not leave the run "running" for ever
        result = {"status": "failed", "errors": [{"check": run["kind"], "message": f"The run crashed: {e!r}"}]}
    with context.lock:
        run.update(result, trace=context.trace(), llm_calls=context.llm_calls,
                   latency_ms=round((time.perf_counter() - started) * 1000))
        store.update_run(run)


def mark_interrupted() -> None:
    """Runs that were active when the API stopped will never finish."""
    for run in store.list_runs(limit=1000):
        if run["status"] in ("queued", "running"):
            run["status"] = "failed"
            run["errors"] = [{"check": run["kind"], "message": "HalluCheck was stopped during this run. Start it again"}]
            store.update_run(run)
