"""Shared test fixtures.

Unit tests need nothing running. Tests marked `integration` need PostgreSQL and Redis
(`docker compose up -d postgres redis`); they use a separate `<db>_test` database that is
dropped and recreated, migrated with Alembic, so your development data is never touched.
They are skipped automatically when PostgreSQL is not reachable.
"""

from __future__ import annotations

import subprocess
import sys
from collections.abc import AsyncIterator
from pathlib import Path

import asyncpg
import pytest
from sqlalchemy.engine import make_url
from sqlalchemy.ext.asyncio import AsyncEngine, AsyncSession, async_sessionmaker, create_async_engine

from app.core.config import get_settings

BACKEND_DIR = Path(__file__).resolve().parents[1]


def _test_database_url() -> str:
    url = make_url(get_settings().sqlalchemy_database_url)
    return url.set(database=f"{url.database}_test").render_as_string(hide_password=False)


async def _recreate_test_database(url: str) -> None:
    parsed = make_url(url)
    conn = await asyncpg.connect(
        user=parsed.username,
        password=parsed.password,
        host=parsed.host,
        port=parsed.port,
        database="postgres",
        timeout=3,
    )
    try:
        await conn.execute(f'DROP DATABASE IF EXISTS "{parsed.database}" WITH (FORCE)')
        await conn.execute(f'CREATE DATABASE "{parsed.database}"')
    finally:
        await conn.close()


@pytest.fixture(scope="session")
async def migrated_engine() -> AsyncIterator[AsyncEngine]:
    url = _test_database_url()
    try:
        await _recreate_test_database(url)
    except (OSError, asyncpg.PostgresError, TimeoutError) as exc:
        pytest.skip(f"PostgreSQL not available for integration tests ({type(exc).__name__})")

    # Run the real migrations in a subprocess (Alembic's env.py starts its own event loop).
    result = subprocess.run(  # noqa: S603
        [sys.executable, "-m", "alembic", "-x", f"dburl={url}", "upgrade", "head"],
        cwd=BACKEND_DIR,
        capture_output=True,
        text=True,
        check=False,
    )
    assert result.returncode == 0, f"alembic upgrade failed:\n{result.stderr}"

    engine = create_async_engine(url)
    yield engine
    await engine.dispose()


@pytest.fixture
async def session_factory(
    migrated_engine: AsyncEngine,
) -> AsyncIterator[async_sessionmaker[AsyncSession]]:
    """Session factory bound to one connection whose transaction is rolled back after the test.

    Sessions from it may call commit(): with "create_savepoint" a commit only releases a
    savepoint, so nothing outlives the test.
    """
    async with migrated_engine.connect() as conn:
        transaction = await conn.begin()
        try:
            yield async_sessionmaker(
                bind=conn, expire_on_commit=False, join_transaction_mode="create_savepoint"
            )
        finally:
            await transaction.rollback()


@pytest.fixture
async def db(session_factory: async_sessionmaker[AsyncSession]) -> AsyncIterator[AsyncSession]:
    """A session whose changes are rolled back after each test."""
    async with session_factory() as session:
        yield session
