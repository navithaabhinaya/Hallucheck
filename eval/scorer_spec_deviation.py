"""
Scorer for the Spec Deviation Checker (Stage 3, third slice)

Runs the REAL spec_deviation_checker against the golden set and measures
agreement with hand-labeled expected verdicts.

Two things this scorer checks, deliberately different from the other two
scorers:

1. Accuracy, precision, recall and F1 for each REQUESTED function, with
   "fail" as the positive class.

2. Scoping boundary check (regression test for entry #17's fix): for
   case_04, the golden set intentionally does NOT include an expected
   verdict for the helper function `_normalize_whitespace`. This scorer
   explicitly asserts that the checker's results contain ONLY the
   requested function and nothing else -- if a future prompt or logic
   change reintroduces the old bug (judging every function instead of
   just requested ones), this scorer will catch it as a scoping violation,
   not just silently ignore the extra unexpected entry.

Costs 2 Gemini calls per case without test cases, and none for the others:
    python -m eval.scorer_spec_deviation [--mlflow]
"""

import sys
import os
sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.abspath(__file__))))

from config import MODEL_NAME
from agents.spec_parser import ParsedSpec, parse_spec
from agents.code_analyzer import analyze_code
from agents.spec_deviation_checker import check_spec_deviation
from eval.golden_set_spec_deviation import GOLDEN_SET
from eval.metrics import for_mlflow, print_results, summarise


def run_scorer(core_only: bool = False) -> dict:
    """core_only keeps to the few cases that fit a free-tier Gemini quota."""
    cases = [c for c in GOLDEN_SET if c.get("core") or not core_only]
    rows = []
    scoping_violations = []  # cases where an unexpected function appeared
    method_counts = {"test_execution": 0, "llm_judge": 0}

    for case in cases:
        def add(item, expected, actual):
            rows.append({"case": case["id"], "split": case["split"],
                         "item": item, "expected": expected, "actual": actual})

        analysis = analyze_code(case["code"])
        if case.get("expected_syntax_error"):
            add("syntax", "syntax_error", "parsed" if analysis.syntax_valid else "syntax_error")
            continue

        # Only the LLM judge reads the parsed criteria, so don't spend a call
        # on parsing when test cases decide the result.
        spec = case["spec"]
        parsed_spec = ParsedSpec(raw_spec=spec) if case["test_cases"] else parse_spec(spec)
        results = {r.function_name: r for r in check_spec_deviation(
            parsed_spec, analysis.functions, case["code"], case["test_cases"]
        )}

        # Scoping boundary check: only the expected functions may be judged.
        unexpected = set(results) - set(case["expected_verdicts"])
        if unexpected:
            scoping_violations.append({"case": case["id"], "unexpected_functions": sorted(unexpected)})

        for name, expected in case["expected_verdicts"].items():
            result = results.get(name)
            if result:
                method_counts[result.method] += 1
            add(name, expected, result.verdict if result else "MISSING")

    return {
        **summarise(rows, positive="fail", cases=len(cases)),
        "method_counts": method_counts,
        "scoping_violations": scoping_violations,
    }


def log_to_mlflow(results: dict) -> None:
    """Log results that were already computed, so logging costs no extra LLM calls."""
    from eval.tracker import log_run

    log_run(
        prompt_version="spec_deviation_v1",
        model_name=MODEL_NAME,
        metrics={**for_mlflow(results), "scoping_violations": len(results["scoping_violations"])},
    )


if __name__ == "__main__":
    results = run_scorer()
    print_results("Spec deviation check", results)
    print(f"  Method breakdown: {results['method_counts']}")
    for v in results["scoping_violations"]:
        print(f"  SCOPING VIOLATION [{v['case']}] unexpected: {v['unexpected_functions']}")
    if "--mlflow" in sys.argv:
        log_to_mlflow(results)
