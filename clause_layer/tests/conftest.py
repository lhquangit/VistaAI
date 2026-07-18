"""Pytest fixtures for clause_layer tests.

The ``db`` fixture wraps each test in an outer transaction opened with
``force_rollback=True``. Versioning functions use ``conn.transaction()``
internally, which becomes a nested SAVEPOINT — so their commits stay inside
the outer transaction and the fixture discards everything on teardown.
Each test therefore runs against the real shared Postgres in full isolation.
"""

from __future__ import annotations

import pytest


@pytest.fixture
def db():
    # Import trễ: chỉ test dùng fixture này mới cần psycopg + Postgres sống.
    # Test offline (gap/clause/frame/analyze) thu thập được mà không cần psycopg.
    from clause_layer.db import connect

    conn = connect(autocommit=False)
    try:
        with conn.transaction(force_rollback=True):
            yield conn
    finally:
        conn.close()
