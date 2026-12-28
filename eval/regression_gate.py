"""
Regression Gate (Stage 4 -- the final MLOps piece)

Runs all three golden-set scorers and checks their results against
minimum acceptable thresholds. Exits non-zero if ANY score falls below
its threshold -- this is what a CI pipeline uses to block a merge.

This is the actual, literal implementation of "CI gate that blocks
regressions in hallucination rate" -- not a metaphor, the real mechanism.

Design decisions worth defending in an interview:

- Thresholds are hardcoded constants in this file, not computed dynamically
  (e.g. "must not drop more than X% from last run"). Why: a fixed minimum
  bar is simpler, more predictable, and avoids a subtle failure mode where
  a SLOW decline across many small commits never individually triggers a
  "regression from last run" check, but the cumulative drift still matters.
  A fixed floor catches that; a delta-only check would not.

- The deterministic check (fabricated_api) and the LLM-judgment checks
  (scope_creep, spec_deviation) have DIFFERENT thresholds. The deterministic
  check should essentially always be at or near 100% -- any drop is a real
  regression, not noise. The LLM-judgment checks have documented run-to-run
  variance (see TROUBLESHOOTING.md #15), so their thresholds are set lower
  and more conservatively, to avoid the gate flapping purely due to LLM
  sampling variance rather than an actual code regression.

- A REAL, CONSCIOUS TRADEOFF: this script makes live Gemini API calls
  (scope_creep and spec_deviation scorers), which cost real quota (free
  tier: 20 requests/day). Running this on EVERY push would burn quota fast
  and could make CI flaky simply from hitting rate limits. The workflow is
  deliberately scoped to run the fast, deterministic check on every push,
  and the full LLM-based gate only on manual trigger or a scheduled cadence.
  Even then, --full keeps to the "core" golden cases so that it fits the free
  quota; --all-cases runs the whole set when there is quota for it.

- IMPORT ROBUSTNESS (fixed after a real CI failure -- see TROUBLESHOOTING.md):
  this file inserts the project root onto sys.path explicitly, rather than
  relying on the caller to invoke it as `python -m eval.regression_gate`.
  When GitHub Actions ran `python eval/regression_gate.py` directly (a file
  path, not a module), Python did not add the project root to its import
  search path, so `from eval.scorer import ...` failed with
  ModuleNotFoundError -- the exact same "run as script vs. run as module"
  issue documented for local development, just surfacing in CI instead.
  Making the script self-sufficient (rather than depending on the exact
  invocation style) is more robust than fixing only the workflow file,
  since it also protects against someone invoking it differently later.
"""

import sys
import os

# Ensure the project root is importable regardless of how this script is
# invoked (`python eval/regression_gate.py` vs `python -m eval.regression_gate`
# vs from a different working directory, e.g. in CI).
sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.abspath(__file__))))

# Thresholds: minimum acceptable score to pass. See module docstring for
# why the deterministic and LLM-judgment checks use different bars.
THRESHOLDS = {
    "fabricated_api_accuracy": 0.95,   # deterministic -- should be ~100%, any real drop matters
    "scope_creep_accuracy": 0.60,      # LLM-judgment -- conservative floor given documented variance
    "spec_deviation_accuracy": 0.75,   # mostly test-execution (ground truth) + some LLM-judge fallback
}


def run_gate(include_llm_checks: bool = True, all_cases: bool = False, use_mlflow: bool = False) -> bool:
    """
    Run the regression gate. Returns True if all checks pass their
    thresholds, False if any fail.

    include_llm_checks=False skips the two LLM-dependent scorers entirely
    (scope_creep, spec_deviation) -- used for the fast, quota-free,
    every-push CI path. The fabricated_api check always runs, since it's
    fully deterministic and costs no API quota.

    all_cases=True runs the LLM checks on every golden case instead of the
    few "core" ones. use_mlflow=True logs each check's results to MLflow.
    """
    passed = True

    print("=" * 60)
    print("HALLUCHECK REGRESSION GATE")
    print("=" * 60)

    def report(title, results, threshold):
        nonlocal passed
        ok = results["accuracy"] >= threshold
        passed = passed and ok
        print_results(title, results)
        print(f"  {title}: {results['accuracy']:.2%} (threshold: {threshold:.2%}) "
              f"-- {'PASS' if ok else 'FAIL'}")

    # Fabricated API check -- always runs, deterministic, no API cost
    from eval import scorer
    from eval.metrics import print_results
    results = scorer.run_scorer()
    report("Fabricated API Check", results, THRESHOLDS["fabricated_api_accuracy"])
    if use_mlflow:
        scorer.log_to_mlflow(results)

    if include_llm_checks:
        from eval import scorer_scope_creep, scorer_spec_deviation

        results = scorer_scope_creep.run_scorer(core_only=not all_cases)
        report("Scope Creep Check", results, THRESHOLDS["scope_creep_accuracy"])
        if use_mlflow:
            scorer_scope_creep.log_to_mlflow(results)

        results = scorer_spec_deviation.run_scorer(core_only=not all_cases)
        report("Spec Deviation Check", results, THRESHOLDS["spec_deviation_accuracy"])
        if use_mlflow:
            scorer_spec_deviation.log_to_mlflow(results)

        if results["scoping_violations"]:
            print(f"\nWARNING: {len(results['scoping_violations'])} scoping "
                  f"violation(s) detected (see TROUBLESHOOTING.md #17)")
            passed = False
    else:
        print("\n(Skipping LLM-based checks -- fast/quota-free mode. "
              "Run with --full for the complete gate.)")

    print("\n" + "=" * 60)
    print(f"GATE RESULT: {'PASS' if passed else 'FAIL'}")
    print("=" * 60)

    return passed


if __name__ == "__main__":
    import argparse

    parser = argparse.ArgumentParser(description="HalluCheck regression gate")
    parser.add_argument("--full", action="store_true", help="also run the LLM-based checks (uses Gemini quota)")
    parser.add_argument("--all-cases", action="store_true",
                        help="with --full: every golden case, not just the core ones (about 80 Gemini calls)")
    parser.add_argument("--mlflow", action="store_true", help="log the results to MLflow")
    args = parser.parse_args()

    success = run_gate(include_llm_checks=args.full, all_cases=args.all_cases, use_mlflow=args.mlflow)
    sys.exit(0 if success else 1)
