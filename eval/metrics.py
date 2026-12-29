"""
Scoring shared by the three golden-set scorers.

Accuracy alone can look good while the tool misses what it exists to find, so
each check also reports precision, recall and F1 for its "problem" verdict:
- precision: of the things it flagged, how many were real problems?
- recall:    of the real problems, how many did it flag?
A metric is None when it is undefined (nothing flagged, or nothing to find).
"""

from collections import Counter

SPLITS = ("dev", "held_out")
UNDECIDED = ("unverified", "uncertain", "MISSING")


def compute(rows: list, positive) -> dict:
    """`rows` are dicts with "expected" and "actual"; `positive` is the verdict
    that means "problem", or a set of them. Accuracy needs the exact verdict;
    precision and recall only ask whether a problem was flagged."""
    positive = {positive} if isinstance(positive, str) else set(positive)
    tp = sum(r["expected"] in positive and r["actual"] in positive for r in rows)
    fp = sum(r["actual"] in positive and r["expected"] not in positive for r in rows)
    fn = sum(r["expected"] in positive and r["actual"] not in positive for r in rows)
    correct = sum(r["expected"] == r["actual"] for r in rows)
    return {
        "total": len(rows),
        "correct": correct,
        "accuracy": correct / len(rows) if rows else 0,
        "precision": tp / (tp + fp) if tp + fp else None,
        "recall": tp / (tp + fn) if tp + fn else None,
        "f1": 2 * tp / (2 * tp + fp + fn) if tp + fp + fn else None,
        "true_positives": tp,
        "false_positives": fp,
        "false_negatives": fn,
    }


def context(rows: list, positive) -> dict:
    """What precision and recall do not show: how many cases were left undecided,
    and what answering without looking would score."""
    problems = {positive} if isinstance(positive, str) else set(positive)
    undecided = [r for r in rows if r["actual"] in UNDECIDED]
    # On a tie, take the problem verdict: it is the harder baseline to beat.
    counts = Counter(r["expected"] for r in rows)
    common = max(counts, key=lambda label: (counts[label], label in problems, label)) if rows else None
    always = compute([{**r, "actual": common} for r in rows], positive)
    flag_all = compute([{**r, "actual": next(iter(problems))} for r in rows], positive)
    return {
        "unverified": {"count": len(undecided), "rate": len(undecided) / len(rows) if rows else 0,
                       "on_problems": sum(r["expected"] in problems for r in undecided)},
        "most_common": {"answer": common, "count": counts[common] if rows else 0,
                        **{k: always[k] for k in ("accuracy", "precision", "recall", "f1")}},
        "flag_everything_f1": flag_all["f1"],
    }


def shorten(text: str, limit: int = 220) -> str:
    text = " ".join(str(text).split())
    return text if len(text) <= limit else text[:limit].rsplit(" ", 1)[0] + " ..."


def examples(missed: list, alarms: list, undecided: list) -> list:
    """Up to 5, in the order they were drawn, not picked by hand: missed problems
    first, but at least one of every kind that occurred."""
    chosen = missed[:5 - min(len(alarms), 2) - min(len(undecided), 1)] + alarms[:2] + undecided[:1]
    rest = [w for w in missed + alarms + undecided if w not in chosen]
    return (chosen + rest)[:5]


def mistakes(missed: list, alarms: list, undecided: list) -> dict:
    """How many benchmark cases went wrong, and a few short examples. Result files
    are committed, and the datasets are not ours to republish, so nothing more is kept."""
    return {"missed": len(missed), "false_alarms": len(alarms), "undecided": len(undecided),
            "examples": [{k: shorten(v) for k, v in w.items()} for w in examples(missed, alarms, undecided)]}


def summarise(rows: list, positive, cases: int) -> dict:
    """Overall metrics, the same per split, and the rows that were wrong."""
    return {
        **compute(rows, positive),
        "cases": cases,
        "positive": [positive] if isinstance(positive, str) else sorted(positive),
        **context(rows, positive),
        "splits": {s: {**compute(part, positive), **context(part, positive)}
                   for s in SPLITS for part in [[r for r in rows if r["split"] == s]]},
        "mismatches": [r for r in rows if r["expected"] != r["actual"]],
    }


def for_mlflow(results: dict) -> dict:
    """Flat numeric metrics; undefined ones are left out, not logged as zero."""
    flat = {}
    for prefix, part in (("", results), *((f"{s}_", results["splits"][s]) for s in SPLITS)):
        for name in ("accuracy", "precision", "recall", "f1"):
            if part[name] is not None and part["total"]:
                flat[prefix + name] = part[name]
    return flat


def print_results(title: str, results: dict) -> None:
    def show(value):
        return "   n/a" if value is None else f"{value:6.1%}"

    print(f"\n{title}: {results['cases']} cases, {results['total']} labels "
          f"(positive = {' or '.join(results['positive'])})")
    print(f"  {'split':<9} {'labels':>6} {'accuracy':>9} {'precision':>10} {'recall':>7} {'F1':>7}")
    for name, m in (*results["splits"].items(), ("all", results)):
        if m["total"]:
            print(f"  {name:<9} {m['total']:>6} {show(m['accuracy']):>9} {show(m['precision']):>10} "
                  f"{show(m['recall']):>7} {show(m['f1']):>7}")

    # Naming the held-out misses would invite tuning on them.
    for m in results["mismatches"]:
        if m["split"] == "dev":
            print(f"  WRONG [{m['case']}] {m['item']}: expected={m['expected']}, actual={m['actual']}")
    hidden = sum(m["split"] == "held_out" for m in results["mismatches"])
    if hidden:
        print(f"  WRONG {hidden} held-out label(s), not named so that nobody tunes on them")


def scorer_main(check: str, title: str, run_scorer, log_to_mlflow, uses_llm: bool) -> dict:
    """The command line shared by all scorers: [--save] [--mlflow]"""
    import argparse
    import sys

    from eval.progress import QuotaReached

    parser = argparse.ArgumentParser(description=title)
    parser.add_argument("--save", action="store_true", help="store the scores in eval/results/latest.json")
    parser.add_argument("--mlflow", action="store_true", help="log the scores to MLflow")
    args = parser.parse_args()

    if uses_llm:
        from eval.progress import Progress
        try:
            results = run_scorer(progress=Progress(check))
        except QuotaReached as e:
            print(f"Stopped: {e}\nFinished cases are saved. Run the same command again to continue.")
            sys.exit(2)
    else:
        results = run_scorer()
    print_results(title, results)
    if args.save:
        from eval import results_file
        results_file.save(check, title, results, uses_llm)
    if args.mlflow:
        log_to_mlflow(results)
    return results
