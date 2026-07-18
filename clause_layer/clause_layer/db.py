"""Postgres connection + migration runner for the Clause Versioning Layer.

Connects to the SAME Postgres/pgvector instance SAG uses (database `sag`).
psycopg3, synchronous, dict rows — so `resolver`/`versioning` can write plain
`conn.execute(sql, params).fetchall()` and map rows via `Model.from_row`.
"""

from __future__ import annotations

import os
from collections.abc import Iterator
from contextlib import contextmanager
from pathlib import Path

import psycopg
from psycopg.rows import dict_row

MIGRATIONS_DIR = Path(__file__).resolve().parent.parent / "migrations"


def dsn() -> str:
    """Build a libpq DSN from env.

    Priority: CLAUSE_DATABASE_URL, else standard PG* vars with dev defaults
    matching SAG's Postgres override (user/db `sag`, host `localhost:5432`).
    Password must come from the environment (never hard-coded).
    """
    url = os.getenv("CLAUSE_DATABASE_URL") or os.getenv("DATABASE_URL")
    if url:
        return url
    host = os.getenv("PGHOST", "localhost")
    port = os.getenv("PGPORT", "5432")
    user = os.getenv("PGUSER", "sag")
    password = os.getenv("PGPASSWORD", "")
    database = os.getenv("PGDATABASE", "sag")
    auth = f"{user}:{password}" if password else user
    return f"postgresql://{auth}@{host}:{port}/{database}"


def connect(*, autocommit: bool = False) -> psycopg.Connection:
    """Open a connection with dict rows. Caller owns closing / txn scope."""
    return psycopg.connect(dsn(), row_factory=dict_row, autocommit=autocommit)


@contextmanager
def get_conn(*, autocommit: bool = False) -> Iterator[psycopg.Connection]:
    """Context-managed connection; commits on clean exit, rolls back on error."""
    conn = connect(autocommit=autocommit)
    try:
        yield conn
        if not autocommit:
            conn.commit()
    except Exception:
        if not autocommit:
            conn.rollback()
        raise
    finally:
        conn.close()


def migrate(conn: psycopg.Connection | None = None) -> list[str]:
    """Apply every `migrations/*.sql` in filename order. Idempotent.

    Returns the list of applied filenames. Each file manages its own
    transaction (BEGIN/COMMIT), so we run with autocommit here.
    """
    files = sorted(MIGRATIONS_DIR.glob("*.sql"))
    applied: list[str] = []

    def _run(c: psycopg.Connection) -> None:
        prev = c.autocommit
        c.autocommit = True
        try:
            for f in files:
                c.execute(f.read_text(encoding="utf-8"))
                applied.append(f.name)
        finally:
            c.autocommit = prev

    if conn is not None:
        _run(conn)
    else:
        with connect(autocommit=True) as c:
            _run(c)
    return applied


if __name__ == "__main__":
    names = migrate()
    print(f"applied migrations: {names}")
