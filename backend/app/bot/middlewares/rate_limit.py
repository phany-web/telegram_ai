"""Per-user sliding-window rate limiting and abuse cooldown middleware."""

from __future__ import annotations

from collections.abc import Awaitable, Callable
from typing import Any

from aiogram import BaseMiddleware
from aiogram.types import TelegramObject, Update
from sqlalchemy.ext.asyncio import AsyncSession

from app.bot.i18n import t
from app.core.config import get_settings
from app.models import User
from app.services.limits import RateLimiter, get_int_setting


class RateLimitMiddleware(BaseMiddleware):
    def __init__(self, limiter: RateLimiter | None = None) -> None:
        self.default_limiter = limiter

    async def __call__(
        self,
        handler: Callable[[TelegramObject, dict[str, Any]], Awaitable[Any]],
        event: TelegramObject,
        data: dict[str, Any],
    ) -> Any:
        user: User | None = data.get("user")
        if user is None:
            return await handler(event, data)

        # Allow tests to inject a custom limiter or disable rate limiting explicitly with False.
        limiter_override = data.get("rate_limiter")
        if limiter_override is False:
            return await handler(event, data)
        limiter: RateLimiter = limiter_override or self.default_limiter or RateLimiter()

        settings = get_settings()
        db: AsyncSession | None = data.get("db")
        rpm = (
            await get_int_setting(db, "user_rpm", settings.user_rate_limit_rpm)
            if db is not None
            else settings.user_rate_limit_rpm
        )
        decision = await limiter.check_user_limit(user.id, rpm=rpm)
        if not decision.allowed:
            lang = data.get("lang", user.language)
            key = "rate_limit.cooldown" if decision.in_cooldown else "rate_limit.exceeded"
            text = t(lang, key, seconds=decision.retry_after_seconds)
            await self._notify(event, text)
            return None

        return await handler(event, data)

    @staticmethod
    async def _notify(event: TelegramObject, text: str) -> None:
        if not isinstance(event, Update):
            return
        if event.message:
            await event.message.answer(text)
        elif event.callback_query:
            await event.callback_query.answer(text, show_alert=True)
