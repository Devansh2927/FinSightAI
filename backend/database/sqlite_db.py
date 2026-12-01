"""SQLite backend: zero-setup local mode and the test database. Standard library only.

It exposes the same small interface as the PostgreSQL backend (see connection.py), and
all application SQL uses named `:parameters` that both engines understand.
"""
from __future__ import annotations

import sqlite3
import threading

import pandas as pd


def sqlite_path_from_url(url: str) -> str:
    path = url.split("sqlite:///", 1)[-1] if url.startswith("sqlite:") else url
    return path or ":memory:"


class SqliteDatabase:
    dialect = "sqlite"

    def __init__(self, url: str = "sqlite:///:memory:"):
        self.path = sqlite_path_from_url(url)
        self._conn = sqlite3.connect(self.path, check_same_thread=False)
        self._conn.row_factory = sqlite3.Row
        self._conn.execute("PRAGMA foreign_keys=ON")
        if self.path != ":memory:":
            self._conn.execute("PRAGMA journal_mode=WAL")
        self._lock = threading.RLock()

    def fetch_all(self, sql: str, params: dict | None = None) -> list[dict]:
        with self._lock:
            return [dict(r) for r in self._conn.execute(sql, params or {}).fetchall()]

    def fetch_one(self, sql: str, params: dict | None = None) -> dict | None:
        with self._lock:
            row = self._conn.execute(sql, params or {}).fetchone()
            return dict(row) if row is not None else None

    def execute(self, sql: str, params: dict | None = None) -> int:
        with self._lock:
            cur = self._conn.execute(sql, params or {})
            self._conn.commit()
            return cur.rowcount

    def execute_batch(self, statements: list[tuple[str, dict | None]]) -> list[dict | None]:
        """Run several statements in ONE transaction. Returns the first row of each
        statement that produces rows (for INSERT ... RETURNING), else None."""
        with self._lock:
            results: list[dict | None] = []
            try:
                for sql, params in statements:
                    cur = self._conn.execute(sql, params or {})
                    row = cur.fetchone() if cur.description is not None else None
                    results.append(dict(row) if row is not None else None)
                self._conn.commit()
            except Exception:
                self._conn.rollback()
                raise
            return results

    def read_df(self, sql: str, params: dict | None = None) -> pd.DataFrame:
        with self._lock:
            return pd.read_sql_query(sql, self._conn, params=params or None)

    def write_df(self, df: pd.DataFrame, table: str, chunksize: int = 5000) -> None:
        with self._lock:
            df.to_sql(table, self._conn, if_exists="append", index=False, chunksize=chunksize)
            self._conn.commit()

    def close(self) -> None:
        with self._lock:
            self._conn.close()
