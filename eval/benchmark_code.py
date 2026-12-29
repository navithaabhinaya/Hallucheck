"""
Scores the spec-deviation LLM judge on data/benchmarks/code_benchmark.jsonl.

    python -m eval.benchmark_code [--limit N]

The judge gets the spec and the code only. The tests, the expected label and
the source model are never shown to it.

Rows run in a fixed random order (seed 42), so a run that is cut short is
still a random sample. Answers are saved as they come in: run it again to
continue, for example the next day on a free quota. Use the scores for
reporting only, never for tuning.
"""

import argparse
import json
import random
import time
from datetime import date
from pathlib import Path

import config
from agents.spec_deviation_checker import _extract_function_source, _used_code, run_llm_judge
from eval.metrics import context, mistakes
from eval.stats import with_intervals
from services.llm import exact_model
from services.runtime import RunContext, use_run

DATA = Path("data/benchmarks/code_benchmark.jsonl")
SEED = 42
UNREADABLE = "did not return valid JSON"  # with an enforced schema, this means cut off at the limit


def progress_file() -> Path:
    model = config.MODEL_NAME.replace("/", "_").replace(":", "_")
    return Path(f"data/benchmarks/results/code_{model}_{config.version_of("spec_deviation")}.jsonl")


def load_progress(path: Path) -> list:
    return [json.loads(line) for line in path.read_text().splitlines()] if path.exists() else []


def summarise(rows: list, dataset_size: int, specs: dict) -> dict:
    # "uncertain" is not "fail", so an uncertain answer on wrong code is a miss.
    scored = [{**r, "actual": r["verdict"]} for r in rows]
    result = with_intervals(scored, "fail")
    result.update(context(scored, "fail"))
    result.update({
        "check": "spec_deviation",
        "dataset": "code_benchmark.jsonl",
        "dataset_size": dataset_size,
        "sample_size": len(rows),
        "sample_seed": SEED,
        "model": exact_model(),
        "prompt_version": config.version_of("spec_deviation"),
        "max_answer_tokens": config.SPEC_DEVIATION_MAX_TOKENS,
        "cut_off": sum(UNREADABLE in r["reason"] for r in rows),
        "date": date.today().isoformat(),
        "mistakes": mistakes(*([{**{k: r[k] for k in ("id", "expected", "verdict", "reason")}, "spec": specs.get(r["id"], "")}
                                for r in rows if fits(r["expected"], r["verdict"])] for fits in (
            lambda truth, verdict: (truth, verdict) == ("fail", "pass"),
            lambda truth, verdict: (truth, verdict) == ("pass", "fail"),
            lambda truth, verdict: verdict == "uncertain"))),
    })
    return result


def main() -> None:
    parser = argparse.ArgumentParser()
    parser.add_argument("--limit", type=int, help="stop once this many rows are done")
    args = parser.parse_args()

    dataset = [json.loads(line) for line in DATA.read_text().splitlines()]
    order = random.Random(SEED).sample(dataset, len(dataset))[:args.limit]
    path = progress_file()
    path.parent.mkdir(parents=True, exist_ok=True)
    finished = {r["id"] for r in load_progress(path)}

    for row in order:
        if row["id"] in finished:
            continue
        name, code = row["function_name"], row["code"]
        source = _extract_function_source(code, name)
        start = time.time()
        with use_run(RunContext(use_cache=False)) as run:
            result = run_llm_judge(name, source, row["spec"], _used_code(code, name, source))
        if run.llm_down:
            print(f"Stopped at {row['id']}: {run.llm_down}\nRun again to continue.")
            break
        with path.open("a") as f:
            f.write(json.dumps({"id": row["id"], "expected": row["expected"], "verdict": result.verdict,
                                "reason": result.reason, "seconds": round(time.time() - start, 1)}) + "\n")

    wanted = {r["id"] for r in order}
    rows = [r for r in load_progress(path) if r["id"] in wanted]
    summary = summarise(rows, len(dataset), {r["id"]: r["spec"] for r in dataset})
    # The first 100 are also scored alone, to compare with the superseded run (docs/evaluation.md).
    first = {r["id"] for r in order[:100]}
    summary["first_100"] = {k: v for k, v in summarise([r for r in rows if r["id"] in first], len(dataset), {}).items()
                            if k != "mistakes"}
    Path("eval/results/benchmark_code.json").write_text(json.dumps(summary, indent=2) + "\n")
    print(json.dumps({k: v for k, v in summary.items() if k not in ("mistakes", "first_100")}, indent=2))


if __name__ == "__main__":
    main()
