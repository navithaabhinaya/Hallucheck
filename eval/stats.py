"""95% confidence intervals for benchmark scores."""

import math
import random

from eval.metrics import compute


def wilson(successes: int, total: int) -> list | None:
    """Wilson score interval for a proportion; reliable for small samples."""
    if not total:
        return None
    z, p = 1.96, successes / total
    centre = p + z * z / (2 * total)
    spread = z * math.sqrt(p * (1 - p) / total + z * z / (4 * total * total))
    return [(centre - spread) / (1 + z * z / total), (centre + spread) / (1 + z * z / total)]


def bootstrap_f1(rows: list, positive: str, rounds: int = 2000) -> list:
    """Percentile bootstrap: F1 is not a simple proportion, so resample instead."""
    rng = random.Random(42)
    scores = sorted(compute(rng.choices(rows, k=len(rows)), positive)["f1"] or 0 for _ in range(rounds))
    return [scores[int(rounds * 0.025)], scores[int(rounds * 0.975)]]


def with_intervals(rows: list, positive: str) -> dict:
    m = compute(rows, positive)
    tp, fp, fn = m["true_positives"], m["false_positives"], m["false_negatives"]
    return {**m, "ci95": {
        "accuracy": wilson(m["correct"], m["total"]),
        "precision": wilson(tp, tp + fp),
        "recall": wilson(tp, tp + fn),
        "f1": bootstrap_f1(rows, positive) if rows else None,
    }}


def cluster_intervals(rows: list, positive, rounds: int = 1000) -> dict:
    """For rows that come in groups (claims from one response), which are not
    independent: resample whole groups, or the intervals would be too narrow."""
    groups = {}
    for row in rows:
        groups.setdefault(row["cluster"], []).append(row)
    groups, rng = list(groups.values()), random.Random(42)
    samples = [compute([r for g in rng.choices(groups, k=len(groups)) for r in g], positive)
               for _ in range(rounds)] if groups else []
    intervals = {}
    for name in ("accuracy", "precision", "recall", "f1"):
        values = sorted(s[name] for s in samples if s[name] is not None)
        intervals[name] = [values[int(len(values) * 0.025)], values[int(len(values) * 0.975)]] if values else None
    return {**compute(rows, positive), "ci95": intervals}
