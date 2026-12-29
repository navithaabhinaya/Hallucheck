"""
Saves each LLM answer of an evaluation as it arrives, so a run that is stopped
(for example by a daily quota) continues where it left off. A changed model,
prompt version or case starts that case again. Failures are not saved.
"""

import hashlib
import json
from pathlib import Path

import config

FOLDER = Path("data/benchmarks/results")


class QuotaReached(Exception):
    """The LLM became unavailable; run the same command again to continue."""


class Progress:
    def __init__(self, name: str):
        model = config.MODEL_NAME.replace("/", "_").replace(":", "_")
        self.path = FOLDER / f"{name}_{config.LLM_PROVIDER}_{model}_{config.version_of(name)}.jsonl"
        self.rows = {}
        if self.path.exists():
            for line in self.path.read_text().splitlines():
                row = json.loads(line)
                self.rows[row["key"]] = row["value"]

    def get_or_run(self, case, compute):
        """`compute` returns a JSON value, or raises to leave the case undone."""
        key = hashlib.sha256(json.dumps(case, sort_keys=True, default=repr).encode()).hexdigest()[:16]
        if key not in self.rows:
            value = compute()
            self.path.parent.mkdir(parents=True, exist_ok=True)
            with self.path.open("a") as f:
                f.write(json.dumps({"key": key, "value": value}) + "\n")
            self.rows[key] = value
        return self.rows[key]
