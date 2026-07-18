"""Pytest fixtures for clause_layer tests.

The ``db`` fixture wraps each test in an outer transaction opened with
``force_rollback=True``. Versioning functions use ``conn.transaction()``
internally, which becomes a nested SAVEPOINT — so their commits stay inside
the outer transaction and the fixture discards everything on teardown.
Each test therefore runs against the real shared Postgres in full isolation.
"""

from __future__ import annotations

import pytest

from clause_layer.db import connect


@pytest.fixture
def db():
    conn = connect(autocommit=False)
    try:
        with conn.transaction(force_rollback=True):
            yield conn
    finally:
        conn.close()
