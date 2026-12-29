"""
Scores the claims check on the RAGTruth test split.

    python -m eval.benchmark_claims [--responses N]

Mapping RAGTruth to our labels:
- Each response is split into claims by our own splitter.
- RAGTruth marks character spans as hallucinated. A claim is hallucinated if it
  overlaps one: "Conflict" spans make it "contradicted", "Baseless Info" spans
  "unsupported" (contradicted if both). Any other claim is "supported".
- The score is binary: was a hallucinated claim flagged, whichever of the two
  verdicts it got? "unverified" does not count as flagged.

Only good-quality QA and Summary responses are used. Data2txt sources are
records, not documents. Responses are drawn at random (seed 42), and answers
are saved as they arrive, so a stopped run continues. Use the scores for
reporting only, never for tuning.
"""

import argparse
import json
import random
from datetime import date
from pathlib import Path

import config
from documents.claims import split_claims
from eval.metrics import context, mistakes
from eval.progress import Progress, QuotaReached
from eval.scorer_claims import PROBLEMS, judge
from eval.stats import cluster_intervals
from services.llm import exact_model

FOLDER = Path("data/benchmarks")
SEED = 42


def load() -> tuple:
    def read(name):
        return [json.loads(line) for line in (FOLDER / name).read_text().splitlines()]

    sources = {s["source_id"]: s for s in read("ragtruth_source_info.jsonl") if s["task_type"] in ("QA", "Summary")}
    responses = [r for r in read("ragtruth_response.jsonl")
                 if r["split"] == "test" and r["quality"] == "good" and r["source_id"] in sources]
    return responses, sources


def source_text(source: dict) -> str:
    info = source["source_info"]
    return info if isinstance(info, str) else info["passages"]


def label(claim, spans: list) -> str:
    kinds = {s["label_type"] for s in spans if s["start"] < claim.end and claim.start < s["end"]}
    if any("Conflict" in k for k in kinds):
        return "contradicted"
    return "unsupported" if kinds else "supported"


def main() -> None:
    parser = argparse.ArgumentParser()
    parser.add_argument("--responses", type=int, default=40)
    args = parser.parse_args()

    responses, sources = load()
    sample = random.Random(SEED).sample(responses, args.responses)
    progress, rows, done = Progress("ragtruth"), [], 0
    for response in sample:
        claims = split_claims(response["response"])
        text = source_text(sources[response["source_id"]])
        try:
            verdicts = progress.get_or_run([response["id"], text, [c.text for c in claims]],
                                           lambda: judge([c.text for c in claims], text)) if claims else []
        except QuotaReached as e:
            print(f"Stopped after {done} responses: {e}\nRun again to continue.")
            break
        done += 1
        for claim, verdict in zip(claims, verdicts):
            rows.append({"cluster": response["id"], "item": claim.text, "actual": verdict,
                         "expected": label(claim, response["labels"])})

    summary = {
        **cluster_intervals(rows, PROBLEMS), **context(rows, PROBLEMS), "check": "claims", "dataset": "RAGTruth test split, QA and Summary",
        "dataset_size": len(responses), "responses": done, "claims": len(rows), "sample_seed": SEED,
        "model": exact_model(), "prompt_version": config.version_of("claims"),
        "date": date.today().isoformat(),
        "mistakes": mistakes(
            [r for r in rows if r["expected"] in PROBLEMS and r["actual"] == "supported"],
            [r for r in rows if r["expected"] not in PROBLEMS and r["actual"] in PROBLEMS],
            [r for r in rows if r["expected"] in PROBLEMS and r["actual"] == "unverified"]),
    }
    Path("eval/results/benchmark_claims.json").write_text(json.dumps(summary, indent=2) + "\n")
    print(json.dumps({k: v for k, v in summary.items() if k != "mistakes"}, indent=2))


if __name__ == "__main__":
    main()
