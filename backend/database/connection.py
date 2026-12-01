"""Database access.

Two interchangeable backends with the same small interface:
  * SqliteDatabase      - standard library, used for local demo mode and tests
  * SqlAlchemyDatabase  - PostgreSQL (Neon, Render, Docker) through SQLAlchemy + psycopg

Interface: fetch_all, fetch_one, execute, execute_batch, read_df, write_df, close.
Application SQL is written once, with named `:parameters`, and runs on both.
"""
from __future__ import annotations

import threading

import pandas as pd

from backend.core.config import get_settings, normalize_database_url
from backend.database.sqlite_db import SqliteDatabase


class SqlAlchemyDatabase:
    def __init__(self, url: str):
        from sqlalchemy import create_engine, text  # imported lazily: not needed in SQLite mode

        self._text = text
        self.engine = create_engine(url, pool_pre_ping=True, pool_size=5, max_overflow=5)
        self.dialect = self.engine.dialect.name

    def fetch_all(self, sql: str, params: dict | None = None) -> list[dict]:
        with self.engine.connect() as conn:
            return [dict(r) for r in conn.execute(self._text(sql), params or {}).mappings().all()]

    def fetch_one(self, sql: str, params: dict | None = None) -> dict | None:
        with self.engine.connect() as conn:
            row = conn.execute(self._text(sql), params or {}).mappings().first()
            return dict(row) if row is not None else None

    def execute(self, sql: str, params: dict | None = None) -> int:
        with self.engine.begin() as conn:
            return conn.execute(self._text(sql), params or {}).rowcount

    def execute_batch(self, statements: list[tuple[str, dict | None]]) -> list[dict | None]:
        results: list[dict | None] = []
        with self.engine.begin() as conn:  # one transaction; rolls back on any error
            for sql, params in statements:
                res = conn.execute(self._text(sql), params or {})
                row = res.mappings().first() if res.returns_rows else None
                results.append(dict(row) if row is not None else None)
        return results

    def read_df(self, sql: str, params: dict | None = None) -> pd.DataFrame:
        with self.engine.connect() as conn:
            return pd.read_sql_query(self._text(sql), conn, params=params or None)

    def write_df(self, df: pd.DataFrame, table: str, chunksize: int | None = None) -> None:
        # PostgreSQL allows 65,535 bind parameters per statement.
        rows_per_insert = max(100, 30_000 // max(len(df.columns), 1))
        df.to_sql(table, self.engine, if_exists="append", index=False,
                  chunksize=chunksize or rows_per_insert, method="multi")

    def close(self) -> None:
        self.engine.dispose()


def create_database(url: str):
    url = normalize_database_url(url)
    if url.startswith("sqlite"):
        return SqliteDatabase(url)
    return SqlAlchemyDatabase(url)


_db = None
_db_lock = threading.Lock()


def get_database():
    """Process-wide database handle (created on first use)."""
    global _db
    if _db is None:
        with _db_lock:
            if _db is None:
                _db = create_database(get_settings().database_url)
    return _db


def reset_database_handle() -> None:
    """Forget the cached handle (used by tests)."""
    global _db
    _db = None
