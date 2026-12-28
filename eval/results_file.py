"""
eval/results/latest.json: the newest scores per check, shown on the
Evaluations page and in docs/evaluation.md. Only scorers write it.
"""

import json
from datetime import date
from pathlib import Path

import config
from services.llm import exact_model

PATH = Path(__file__).parent / "results" / "latest.json"


def load() -> dict:
    return _current(json.loads(PATH.read_text())) if PATH.exists() else {}


def _current(results: dict) -> dict:
    """Drops LLM scores of an older version of their check: they say nothing about this one."""
    return {name: r for name, r in results.items()
            if r.get("prompt_version") in (None, config.version_of(r.get("check", name)))}


def load_benchmarks() -> dict:
    """Scores on public datasets, written by the eval.benchmark_* scripts."""
    return _current({p.stem.removeprefix("benchmark_"): json.loads(p.read_text())
                     for p in sorted(PATH.parent.glob("benchmark_*.json"))})


def load_superseded() -> dict:
    """The code benchmark's first run, kept only for the before-and-after comparison."""
    return json.loads((PATH.parent / "superseded_code_first_100.json").read_text())


def save(check: str, title: str, results: dict, uses_llm: bool) -> None:
    keep = ("cases", "total", "accuracy", "precision", "recall", "f1", "splits", "unverified", "most_common", "flag_everything_f1")
    everything = load()
    everything[check] = {
        "title": title,
        **{k: results[k] for k in keep},
        # Only for spec deviation: how many verdicts came from test runs, and from the model
        "methods": results.get("method_counts"),
        "model_only": results.get("model_only"),
        "positive": sorted(results["positive"]),
        "model": exact_model() if uses_llm else None,
        "prompt_version": config.version_of(check) if uses_llm else None,
        "date": date.today().isoformat(),
        "wrong_dev": [m for m in results["mismatches"] if m["split"] == "dev"],
        "wrong_held_out_count": sum(m["split"] == "held_out" for m in results["mismatches"]),
    }
    PATH.parent.mkdir(exist_ok=True)
    PATH.write_text(json.dumps(everything, indent=2, sort_keys=True) + "\n")
