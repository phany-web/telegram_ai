"""Async database engine and session factory.

Usage in FastAPI endpoints:

    async def endpoint(db: AsyncSession = Depends(get_db)): ...

Usage elsewhere (bot handlers, tasks):

    async with SessionLocal() as db: ...
"""

from __future__ import annotations

from collections.abc import AsyncIterator

from sqlalchemy import text
from sqlalchemy.ext.asyncio import AsyncEngine, AsyncSession, async_sessionmaker, create_async_engine

from app.core.config import get_settings, normalize_asyncpg_url


def create_engine(url: str | None = None) -> AsyncEngine:
    settings = get_settings()
    if url is not None:
        resolved_url, connect_args = normalize_asyncpg_url(url)
    else:
        resolved_url = settings.sqlalchemy_database_url
        connect_args = settings.sqlalchemy_connect_args
    return create_async_engine(
        resolved_url,
        echo=settings.database_echo,
        pool_size=settings.database_pool_size,
        max_overflow=settings.database_max_overflow,
        pool_pre_ping=True,  # transparently replace connections dropped by the server
        connect_args=connect_args,
    )


engine: AsyncEngine = create_engine()
SessionLocal = async_sessionmaker(engine, expire_on_commit=False, class_=AsyncSession)


async def get_db() -> AsyncIterator[AsyncSession]:
    async with SessionLocal() as session:
        yield session


async def check_database() -> bool:
    """Return True if the database answers a trivial query."""
    async with engine.connect() as conn:
        await conn.execute(text("SELECT 1"))
    return True
