"""
Scorer for the Scope Creep Checker (Stage 3, second slice)

Runs the REAL scope_creep_checker against the golden set and measures
agreement with hand-labeled expected verdicts.

Important framing difference from the fabricated-API scorer: this checker
is LLM-judgment-based, not deterministic. Even at temperature=0, don't
expect literally 100% agreement across model versions/providers the way we
saw with the fully-deterministic fabricated-API check. The metric here is
"how well does the judge agree with a reasonable human reviewer" -- which
is genuinely closer to how real LLM-as-judge evaluation is scored in
practice (see: the MLflow GenAI guide's Correctness/RelevanceToQuery
built-in judges -- same underlying idea).

Precision, recall and F1 treat "scope_creep" as the positive class. Precision
drops when legitimate helpers are flagged, which is what would make the check
useless in practice; recall drops when real scope creep is missed.

Costs 2 Gemini calls per case:
    python -m eval.scorer_scope_creep [--save] [--mlflow]
"""

import sys
import os
sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.abspath(__file__))))

from config import MODEL_NAME
from agents.spec_parser import parse_spec
from agents.code_analyzer import analyze_code
from agents.scope_creep_checker import check_scope_creep
from eval.golden_set_scope_creep import GOLDEN_SET
from eval.progress import QuotaReached
from services.llm import LLMBadOutput, LLMUnavailable
from services.runtime import RunContext, use_run
from eval.metrics import for_mlflow, scorer_main, summarise


def _judge(case: dict, functions: list) -> dict:
    try:
        with use_run(RunContext(use_cache=False)):
            results = check_scope_creep(parse_spec(case["spec"]), functions)
    except LLMUnavailable as e:
        raise QuotaReached(str(e)) from e
    except LLMBadOutput:  # a real outcome of this model, so it is scored
        return {f.qualname: "uncertain" for f in functions}
    return {r.function_name: r.verdict for r in results}


def run_scorer(core_only: bool = False, progress=None) -> dict:
    """core_only keeps to the few cases that fit a free-tier Gemini quota."""
    cases = [c for c in GOLDEN_SET if c.get("core") or not core_only]
    rows = []

    for case in cases:
        def add(item, expected, actual):
            rows.append({"case": case["id"], "split": case["split"],
                         "item": item, "expected": expected, "actual": actual})

        analysis = analyze_code(case["code"])
        if case.get("expected_syntax_error"):
            add("syntax", "syntax_error", "parsed" if analysis.syntax_valid else "syntax_error")
            continue

        inputs = [case["spec"], case["code"]]
        actual = (progress.get_or_run(inputs, lambda: _judge(case, analysis.functions)) if progress
                  else _judge(case, analysis.functions))
        for name, expected in case["expected_verdicts"].items():
            add(name, expected, actual.get(name, "MISSING"))

    return summarise(rows, positive="scope_creep", cases=len(cases))


def log_to_mlflow(results: dict) -> None:
    """Log results that were already computed, so logging costs no extra LLM calls."""
    from eval.tracker import log_run

    log_run(
        prompt_version="scope_creep_v1",
        model_name=MODEL_NAME,
        metrics={**for_mlflow(results)},
    )


if __name__ == "__main__":
    scorer_main("scope_creep", "Scope creep check", run_scorer, log_to_mlflow, uses_llm=True)
