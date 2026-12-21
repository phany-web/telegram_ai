"""Opens one database session per Telegram update and commits it when the handler succeeds.

The session factory comes from the dispatcher's workflow data (`session_factory`), so tests
can pass their own factory to `dispatcher.feed_update(..., session_factory=...)`.
"""

from __future__ import annotations

from collections.abc import Awaitable, Callable
from typing import Any

from aiogram import BaseMiddleware
from aiogram.types import TelegramObject
from sqlalchemy.ext.asyncio import AsyncSession, async_sessionmaker


class DatabaseSessionMiddleware(BaseMiddleware):
    async def __call__(
        self,
        handler: Callable[[TelegramObject, dict[str, Any]], Awaitable[Any]],
        event: TelegramObject,
        data: dict[str, Any],
    ) -> Any:
        session_factory: async_sessionmaker[AsyncSession] = data["session_factory"]
        async with session_factory() as session:
            data["db"] = session
            result = await handler(event, data)
            # Leaving the block without commit (on an exception) rolls everything back.
            await session.commit()
            return result
