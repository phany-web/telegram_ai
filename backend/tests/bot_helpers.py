"""Test doubles for the Telegram Bot API.

`RecordingSession` replaces aiogram's HTTP session: every API call the bot makes is
recorded instead of being sent to Telegram, and a plausible result is returned.
"""

from __future__ import annotations

import itertools
from collections.abc import AsyncGenerator
from datetime import UTC, datetime
from typing import Any

from aiogram import Bot
from aiogram.client.session.base import BaseSession
from aiogram.methods import GetFile, TelegramMethod
from aiogram.types import CallbackQuery, Chat, File, Message, Update, Voice
from aiogram.types import Document as TgDocument
from aiogram.types import User as TgUser

BOT_TOKEN = "123456789:TEST_TOKEN_aaaaaaaaaaaaaaaaaaaaaaaaaaa"
BOT_ID = 123456789

_ids = itertools.count(1)


class RecordingSession(BaseSession):
    def __init__(self) -> None:
        super().__init__()
        self.requests: list[TelegramMethod[Any]] = []
        # method class -> exception to raise once, to simulate Telegram errors
        self.fail_next: dict[type, Exception] = {}
        # file_id -> raw bytes for bot.download_file in tests
        self.files: dict[str, bytes] = {}

    async def make_request(self, bot: Bot, method: TelegramMethod[Any], timeout: int | None = None) -> Any:
        self.requests.append(method)
        error = self.fail_next.pop(type(method), None)
        if error is not None:
            raise error
        if isinstance(method, GetFile):
            return File(
                file_id=method.file_id,
                file_unique_id=f"u_{method.file_id}",
                file_path=method.file_id,
            )
        if method.__returning__ is Message:
            return Message(
                message_id=next(_ids),
                date=datetime.now(UTC),
                chat=Chat(id=method.chat_id, type="private"),
                text=getattr(method, "text", None),
            )
        return True

    async def stream_content(self, url: str, *args: Any, **kwargs: Any) -> AsyncGenerator[bytes, None]:
        for file_id, payload in self.files.items():
            if url.endswith(file_id):
                yield payload
                return
        yield b""

    async def close(self) -> None:
        pass

    # --- helpers for assertions -----------------------------------------
    def of_type(self, method_cls: type) -> list[Any]:
        return [r for r in self.requests if isinstance(r, method_cls)]

    def clear(self) -> None:
        self.requests.clear()


def tg_user(user_id: int = 5001, *, language_code: str | None = "en", **kw: Any) -> TgUser:
    return TgUser(
        id=user_id,
        is_bot=False,
        first_name=kw.pop("first_name", "Dara"),
        last_name=kw.pop("last_name", None),
        username=kw.pop("username", "dara_test"),
        language_code=language_code,
        **kw,
    )


def message_update(text: str, user: TgUser, *, chat_type: str = "private") -> Update:
    chat_id = user.id if chat_type == "private" else -100500
    return Update(
        update_id=next(_ids),
        message=Message(
            message_id=next(_ids),
            date=datetime.now(UTC),
            chat=Chat(id=chat_id, type=chat_type),
            from_user=user,
            text=text,
        ),
    )


def callback_update(data: str, user: TgUser) -> Update:
    bot_user = TgUser(id=BOT_ID, is_bot=True, first_name="Bot")
    return Update(
        update_id=next(_ids),
        callback_query=CallbackQuery(
            id=str(next(_ids)),
            from_user=user,
            chat_instance="ci",
            data=data,
            message=Message(
                message_id=next(_ids),
                date=datetime.now(UTC),
                chat=Chat(id=user.id, type="private"),
                from_user=bot_user,
                text="previous screen",
            ),
        ),
    )


def document_update(file_id: str, file_name: str, file_size: int, user: TgUser) -> Update:
    return Update(
        update_id=next(_ids),
        message=Message(
            message_id=next(_ids),
            date=datetime.now(UTC),
            chat=Chat(id=user.id, type="private"),
            from_user=user,
            document=TgDocument(
                file_id=file_id,
                file_unique_id=f"u_{file_id}",
                file_name=file_name,
                file_size=file_size,
            ),
        ),
    )


def voice_update(file_id: str, user: TgUser, *, duration: int = 3) -> Update:
    return Update(
        update_id=next(_ids),
        message=Message(
            message_id=next(_ids),
            date=datetime.now(UTC),
            chat=Chat(id=user.id, type="private"),
            from_user=user,
            voice=Voice(
                file_id=file_id,
                file_unique_id=f"u_{file_id}",
                duration=duration,
                mime_type="audio/ogg",
            ),
        ),
    )
