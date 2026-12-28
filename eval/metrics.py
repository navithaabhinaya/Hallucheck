"""
Scoring shared by the three golden-set scorers.

Accuracy alone can look good while the tool misses what it exists to find, so
each check also reports precision, recall and F1 for its "problem" verdict:
- precision: of the things it flagged, how many were real problems?
- recall:    of the real problems, how many did it flag?
A metric is None when it is undefined (nothing flagged, or nothing to find).
"""

SPLITS = ("dev", "held_out")


def compute(rows: list, positive: str) -> dict:
    """`rows` are dicts with "expected" and "actual"; `positive` is the problem verdict."""
    tp = sum(r["expected"] == positive == r["actual"] for r in rows)
    fp = sum(r["actual"] == positive != r["expected"] for r in rows)
    fn = sum(r["expected"] == positive != r["actual"] for r in rows)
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


def summarise(rows: list, positive: str, cases: int) -> dict:
    """Overall metrics, the same per split, and the rows that were wrong."""
    return {
        **compute(rows, positive),
        "cases": cases,
        "positive": positive,
        "splits": {s: compute([r for r in rows if r["split"] == s], positive) for s in SPLITS},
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
          f"(positive = {results['positive']})")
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
