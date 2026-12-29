"""
SQLite storage: run history, and a cache for LLM answers and lookups.

One file, one local user, no server. Each call opens its own connection, which
keeps it safe to use from the API's worker threads.
"""

import json
import sqlite3
import time
from contextlib import closing
from typing import Any, List, Optional

import config

SCHEMA = """
CREATE TABLE IF NOT EXISTS runs (
    id TEXT PRIMARY KEY, kind TEXT, status TEXT, created_at TEXT, data TEXT
);
CREATE TABLE IF NOT EXISTS cache (
    kind TEXT, key TEXT, value TEXT, created_at REAL, PRIMARY KEY (kind, key)
);
"""


def _connect() -> sqlite3.Connection:
    config.DATA_DIR.mkdir(parents=True, exist_ok=True, mode=0o700)
    db = sqlite3.connect(config.DATA_DIR / "hallucheck.db", timeout=10)
    db.executescript(SCHEMA)
    return db


# --- cache ---

def cache_get(kind: str, key: str, max_age_days: Optional[float] = None) -> Any:
    """The cached value, or None. Never raises: a broken cache is just a miss."""
    try:
        with closing(_connect()) as db:
            row = db.execute("SELECT value, created_at FROM cache WHERE kind = ? AND key = ?", (kind, key)).fetchone()
    except (sqlite3.Error, OSError):
        return None
    if row is None or (max_age_days and time.time() - row[1] > max_age_days * 86400):
        return None
    return json.loads(row[0])


def cache_put(kind: str, key: str, value: Any) -> None:
    """Only store definite answers. A failed lookup must never be cached."""
    try:
        with closing(_connect()) as db, db:
            db.execute("INSERT OR REPLACE INTO cache VALUES (?, ?, ?, ?)", (kind, key, json.dumps(value), time.time()))
    except (sqlite3.Error, OSError):
        pass


def cache_clear() -> int:
    with closing(_connect()) as db, db:
        return db.execute("DELETE FROM cache").rowcount


def cache_size() -> int:
    with closing(_connect()) as db:
        return db.execute("SELECT COUNT(*) FROM cache").fetchone()[0]


# --- runs ---

def save_run(run: dict) -> None:
    with closing(_connect()) as db, db:
        db.execute("INSERT OR REPLACE INTO runs VALUES (?, ?, ?, ?, ?)",
                   (run["id"], run["kind"], run["status"], run["created_at"], json.dumps(run)))


def update_run(run: dict) -> bool:
    """Like save_run, but a run the user has deleted stays deleted."""
    with closing(_connect()) as db, db:
        return db.execute("UPDATE runs SET status = ?, data = ? WHERE id = ?",
                          (run["status"], json.dumps(run), run["id"])).rowcount > 0


def get_run(run_id: str) -> Optional[dict]:
    with closing(_connect()) as db:
        row = db.execute("SELECT data FROM runs WHERE id = ?", (run_id,)).fetchone()
    return json.loads(row[0]) if row else None


def list_runs(limit: int = 100) -> List[dict]:
    with closing(_connect()) as db:
        rows = db.execute("SELECT data FROM runs ORDER BY created_at DESC LIMIT ?", (limit,)).fetchall()
    return [json.loads(r[0]) for r in rows]


def delete_run(run_id: str) -> bool:
    with closing(_connect()) as db, db:
        return db.execute("DELETE FROM runs WHERE id = ?", (run_id,)).rowcount > 0
