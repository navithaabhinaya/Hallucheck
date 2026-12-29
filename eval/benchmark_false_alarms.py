"""
Fabricated-API check, false alarms: code that is known to be correct cannot
call an API that does not exist, so every "fabricated" verdict is a candidate
false alarm, to be checked by hand.

    python -m eval.benchmark_false_alarms

Data: the 164 correct solutions of HumanEvalPack (Python), and the 100
"expected: pass" rows of code_benchmark.jsonl. No LLM is used.
"""

import json
from collections import Counter
from datetime import date
from pathlib import Path

from agents.code_analyzer import analyze_code
from agents.fabricated_api_checker import check_fabricated_apis
from eval.stats import wilson

FOLDER = Path("data/benchmarks")


def load() -> list:
    import pyarrow.parquet

    rows = pyarrow.parquet.read_table(FOLDER / "humanevalpack_python.parquet").to_pylist()
    samples = [("humanevalpack", r["task_id"], r["declaration"] + r["canonical_solution"]) for r in rows]
    for line in (FOLDER / "code_benchmark.jsonl").read_text().splitlines():
        row = json.loads(line)
        if row["expected"] == "pass":
            samples.append(("code_benchmark", row["id"], row["code"]))
    return samples


def main() -> None:
    samples, verdicts, alarms, unparsed, with_library_use = load(), Counter(), [], [], 0
    for dataset, sample_id, code in samples:
        analysis = analyze_code(code)
        if not analysis.syntax_valid:
            unparsed.append(sample_id)
            continue
        imports, calls = check_fabricated_apis(analysis.imports, analysis.calls)
        found = [(f"import {r.module}", r) for r in imports] + [(r.call_name, r) for r in calls if not r.out_of_scope]
        with_library_use += bool(found)
        for target, r in found:
            verdicts[r.verdict.value] += 1
            if r.verdict.value == "fabricated":
                alarms.append({"dataset": dataset, "id": sample_id, "target": target, "reason": r.reason})

    flagged = len({a["id"] for a in alarms})
    summary = {
        "check": "fabricated_api", "samples": dict(Counter(d for d, _, _ in samples)),
        "samples_total": len(samples), "samples_using_a_library": with_library_use, "unparsed": unparsed,
        "verdicts": dict(verdicts), "samples_flagged": flagged,
        "flagged_rate_ci95": wilson(flagged, len(samples)), "alarms": alarms, "date": date.today().isoformat(),
    }
    Path("eval/results/benchmark_false_alarms.json").write_text(json.dumps(summary, indent=2) + "\n")
    print(json.dumps(summary, indent=2))


if __name__ == "__main__":
    main()
