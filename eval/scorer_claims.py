"""
Scorer for the claims check.

"contradicted" and "unsupported" are both the positive class: each means the
text says something its source does not. Accuracy needs the exact verdict.

Costs 1 LLM call per case (8 calls):
    python -m eval.scorer_claims [--save] [--mlflow]
"""

from config import MODEL_NAME
from documents import pipeline
from documents.claims import Claim
from documents.extract import Document
from eval.golden_set_claims import GOLDEN_SET
from eval.metrics import for_mlflow, scorer_main, summarise
from eval.progress import QuotaReached
from services.runtime import RunContext, use_run

PROBLEMS = {"contradicted", "unsupported"}


def judge(claims: list, source: str) -> list:
    """Verdicts for ready-made claims, through every step except splitting."""
    state = {"source": Document("source", [source]), "claims": [Claim(c, 0, len(c)) for c in claims]}
    with use_run(RunContext(use_cache=False)) as run:
        for node in (pipeline.node_retrieve, pipeline.node_judge, pipeline.node_verify):
            state.update(node(state))
    if run.llm_down:
        raise QuotaReached(run.llm_down)
    return [r.verdict for r in state["results"]]


def run_scorer(progress=None) -> dict:
    rows = []
    for case in GOLDEN_SET:
        claims = [text for text, _, _ in case["claims"]]

        def compute():
            return judge(claims, case["source"])

        verdicts = progress.get_or_run([case["source"], claims], compute) if progress else compute()
        rows += [{"case": case["id"], "split": case["split"], "item": text, "expected": expected, "actual": actual}
                 for (text, expected, _), actual in zip(case["claims"], verdicts)]
    return summarise(rows, PROBLEMS, cases=len(GOLDEN_SET))


def log_to_mlflow(results: dict) -> None:
    from eval.tracker import log_run
    log_run(prompt_version="claims_v2", model_name=MODEL_NAME, metrics=for_mlflow(results))


if __name__ == "__main__":
    scorer_main("claims", "Claims check", run_scorer, log_to_mlflow, uses_llm=True)
