"""Registers the Telegram user on every update and stops banned or deactivated users.

Handlers receive:
    user: User            the database row for the sender
    is_new_user: bool     True on the user's very first interaction
    lang: str             interface language code
"""

from __future__ import annotations

import logging
from collections.abc import Awaitable, Callable
from typing import Any

from aiogram import BaseMiddleware
from aiogram.enums import ChatType
from aiogram.types import Chat, TelegramObject, Update
from aiogram.types import User as TelegramUser
from sqlalchemy.ext.asyncio import AsyncSession

from app.bot.i18n import normalize_language, t
from app.models.enums import UserStatus
from app.repositories.users import TelegramProfile, UserRepository

logger = logging.getLogger(__name__)

_BLOCKED_MESSAGES = {UserStatus.BANNED: "account.banned", UserStatus.INACTIVE: "account.inactive"}


class UserMiddleware(BaseMiddleware):
    async def __call__(
        self,
        handler: Callable[[TelegramObject, dict[str, Any]], Awaitable[Any]],
        event: TelegramObject,
        data: dict[str, Any],
    ) -> Any:
        tg_user: TelegramUser | None = data.get("event_from_user")
        chat: Chat | None = data.get("event_chat")
        if tg_user is None or tg_user.is_bot:
            # Updates without a human sender (e.g. channel posts) are ignored.
            return None
        if chat is None or chat.type != ChatType.PRIVATE:
            # The assistant is personal (conversations and documents belong to one user),
            # so it only works in private chats and does not register people from groups.
            return None

        db: AsyncSession = data["db"]
        user, created = await UserRepository(db).upsert_from_telegram(
            TelegramProfile(
                telegram_id=tg_user.id,
                username=tg_user.username,
                first_name=tg_user.first_name,
                last_name=tg_user.last_name,
                language=normalize_language(tg_user.language_code),
            )
        )
        if created:
            logger.info("New user registered: id=%s", user.id)

        if user.status in _BLOCKED_MESSAGES:
            await self._notify_blocked(event, t(user.language, _BLOCKED_MESSAGES[user.status]))
            return None

        data["user"] = user
        data["is_new_user"] = created
        data["lang"] = user.language
        return await handler(event, data)

    @staticmethod
    async def _notify_blocked(event: TelegramObject, text: str) -> None:
        if not isinstance(event, Update):
            return
        if event.message:
            await event.message.answer(text)
        elif event.callback_query:
            await event.callback_query.answer(text, show_alert=True)
