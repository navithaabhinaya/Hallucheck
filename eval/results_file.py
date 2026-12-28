"""
eval/results/latest.json: the newest scores per check, shown on the
Evaluations page and in docs/evaluation.md. Only scorers write it.
"""

import json
from datetime import date
from pathlib import Path

import config

PATH = Path(__file__).parent / "results" / "latest.json"


def load() -> dict:
    return json.loads(PATH.read_text()) if PATH.exists() else {}


def load_benchmarks() -> dict:
    """Scores on public datasets, written by the eval.benchmark_* scripts."""
    return {p.stem.removeprefix("benchmark_"): json.loads(p.read_text())
            for p in sorted(PATH.parent.glob("benchmark_*.json"))}


def save(check: str, title: str, results: dict, uses_llm: bool) -> None:
    keep = ("cases", "total", "accuracy", "precision", "recall", "f1", "splits")
    everything = load()
    everything[check] = {
        "title": title,
        **{k: results[k] for k in keep},
        "positive": sorted(results["positive"]),
        "model": f"{config.LLM_PROVIDER}/{config.MODEL_NAME}" if uses_llm else None,
        "prompt_version": config.PROMPT_VERSION if uses_llm else None,
        "date": date.today().isoformat(),
        "wrong_dev": [m for m in results["mismatches"] if m["split"] == "dev"],
        "wrong_held_out_count": sum(m["split"] == "held_out" for m in results["mismatches"]),
    }
    PATH.parent.mkdir(exist_ok=True)
    PATH.write_text(json.dumps(everything, indent=2, sort_keys=True) + "\n")
