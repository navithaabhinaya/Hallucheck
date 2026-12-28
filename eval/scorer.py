"""
Scorer for the Fabricated API Checker (Stage 3)

Runs the REAL checker (agents/fabricated_api_checker.py) against the golden
set, compares against hand-labeled expected verdicts, and computes accuracy
per verdict type.

This is a 3-class problem (REAL / FABRICATED / UNVERIFIED), not binary, so
accuracy counts exact matches, while precision, recall and F1 treat
"fabricated" as the positive class: missing a real fabrication (recall) and
crying wolf on valid code (precision) are the two errors that matter.

    python -m eval.scorer [--mlflow]
"""

import sys
import os
sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.abspath(__file__))))

from agents.code_analyzer import analyze_code
from agents.fabricated_api_checker import check_fabricated_apis
from eval.golden_set_fabricated_api import GOLDEN_SET
from eval.metrics import for_mlflow, print_results, summarise


def run_scorer() -> dict:
    rows = []

    for case in GOLDEN_SET:
        def add(item, expected, actual):
            rows.append({"case": case["id"], "split": case["split"],
                         "item": item, "expected": expected, "actual": actual})

        analysis = analyze_code(case["code"])
        if case.get("expected_syntax_error"):
            add("syntax", "syntax_error", "parsed" if analysis.syntax_valid else "syntax_error")
            continue

        import_results, call_results = check_fabricated_apis(analysis.imports, analysis.calls)
        imports = {r.module: r.verdict.value for r in import_results}
        calls = {r.call_name: r.verdict.value for r in call_results}

        for call_name, expected in case["expected_calls"].items():
            add(call_name, expected, calls.get(call_name, "MISSING"))
        for module, expected in case.get("expected_imports", {}).items():
            add(f"import {module}", expected, imports.get(module, "MISSING"))

    return summarise(rows, positive="fabricated", cases=len(GOLDEN_SET))


def log_to_mlflow(results: dict) -> None:
    """Log results that were already computed, so logging costs no extra LLM calls."""
    from eval.tracker import log_run

    log_run(
        prompt_version="fabricated_api_v1",
        model_name="n/a_deterministic_check",
        metrics={**for_mlflow(results)},
    )


if __name__ == "__main__":
    results = run_scorer()
    print_results("Fabricated API check", results)
    if "--mlflow" in sys.argv:
        log_to_mlflow(results)
