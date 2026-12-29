"""
Scorer for the citations check. No LLM, but it asks Crossref, arXiv and the web.

"mismatch" and "not_found" are both the positive class. Accuracy needs the
exact verdict.

    python -m eval.scorer_citations [--save] [--mlflow]
"""

from documents.citations import check_citations
from eval.golden_set_citations import GOLDEN_SET
from eval.metrics import for_mlflow, scorer_main, summarise
from services.runtime import RunContext, use_run


def run_scorer() -> dict:
    rows = []
    for case in GOLDEN_SET:
        with use_run(RunContext(use_cache=False)):
            results = check_citations(case["text"])["results"]
        # Each case is one reference, so finding none or several is an error.
        actual = results[0].verdict if len(results) == 1 else f"{len(results)} references found"
        rows.append({"case": case["id"], "split": case["split"], "item": case["text"][:60],
                     "expected": case["expected"], "actual": actual})
    return summarise(rows, {"mismatch", "not_found"}, cases=len(GOLDEN_SET))


def log_to_mlflow(results: dict) -> None:
    from eval.tracker import log_run
    log_run(prompt_version="citations_v1", model_name="n/a_deterministic_check", metrics=for_mlflow(results))


if __name__ == "__main__":
    scorer_main("citations", "Citations check", run_scorer, log_to_mlflow, uses_llm=False)
