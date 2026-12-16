"""Shared test fixtures.

Tests that need the database use the local PostgreSQL (docker compose up -d).
Each test runs inside a transaction that is rolled back at the end, so the
tests never leave rows behind, even though the code under test calls commit().
"""

from collections.abc import Iterator

import pytest
from sqlalchemy.orm import Session

from app.database import engine
from app.dependencies import limiter
from app.services import answer_cache


@pytest.fixture(autouse=True)
def empty_answer_cache() -> Iterator[None]:
    """Every test starts with an empty answer cache, so answers never leak between tests."""
    answer_cache.clear()
    yield
    answer_cache.clear()


@pytest.fixture(autouse=True)
def fresh_rate_limits() -> Iterator[None]:
    """Every test starts with no requests counted, so rate limits (login 5/minute)
    never block a test because of requests made by earlier tests."""
    limiter.reset()
    yield
    limiter.reset()


@pytest.fixture
def db() -> Iterator[Session]:
    connection = engine.connect()
    outer = connection.begin()
    # "create_savepoint": the code's commit() only ends a savepoint inside our
    # outer transaction, which is rolled back below.
    session = Session(bind=connection, join_transaction_mode="create_savepoint")
    try:
        yield session
    finally:
        session.close()
        outer.rollback()
        connection.close()
