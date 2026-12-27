"""SQLite store of tender ids already reported, used to dedupe across days."""
from __future__ import annotations

import sqlite3
from datetime import date
from pathlib import Path


class SeenStore:
    def __init__(self, path: str | Path):
        self.path = Path(path)
        self.path.parent.mkdir(parents=True, exist_ok=True)
        self._conn = sqlite3.connect(self.path)
        self._conn.execute(
            "CREATE TABLE IF NOT EXISTS seen (tender_id TEXT PRIMARY KEY, first_seen TEXT NOT NULL)"
        )
        self._conn.commit()

    def first_seen(self, tender_id: str) -> date | None:
        row = self._conn.execute("SELECT first_seen FROM seen WHERE tender_id = ?", (tender_id,)).fetchone()
        return date.fromisoformat(row[0]) if row else None

    def is_new(self, tender_id: str, on: date) -> bool:
        """New if never reported, or first reported on this same date (re-runs are idempotent)."""
        fs = self.first_seen(tender_id)
        return fs is None or fs >= on

    def mark_seen(self, tender_ids, on: date) -> None:
        self._conn.executemany(
            "INSERT INTO seen (tender_id, first_seen) VALUES (?, ?) "
            "ON CONFLICT(tender_id) DO UPDATE SET first_seen = MIN(first_seen, excluded.first_seen)",
            [(tid, on.isoformat()) for tid in tender_ids],
        )
        self._conn.commit()

    def count(self) -> int:
        return self._conn.execute("SELECT COUNT(*) FROM seen").fetchone()[0]

    def close(self) -> None:
        self._conn.close()

    def __enter__(self) -> "SeenStore":
        return self

    def __exit__(self, *exc) -> None:
        self.close()
