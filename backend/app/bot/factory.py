"""Builds the Bot and Dispatcher used by both polling (development) and webhook (production)."""

from __future__ import annotations

import logging

from aiogram import Bot, Dispatcher
from aiogram.client.default import DefaultBotProperties
from aiogram.client.session.aiohttp import AiohttpSession
from aiogram.client.session.base import BaseSession
from aiogram.enums import ParseMode
from aiogram.fsm.storage.base import BaseStorage
from aiogram.fsm.storage.redis import RedisStorage
from aiogram.types import BotCommand, ErrorEvent
from sqlalchemy.ext.asyncio import AsyncSession, async_sessionmaker

from app.bot.handlers import get_routers
from app.bot.i18n import SUPPORTED_LANGUAGES, normalize_language, t
from app.bot.middlewares.database import DatabaseSessionMiddleware
from app.bot.middlewares.rate_limit import RateLimitMiddleware
from app.bot.middlewares.user import UserMiddleware
from app.core.config import get_settings

logger = logging.getLogger(__name__)

COMMANDS = ["start", "new", "model", "academic", "menu", "language", "help"]


def create_bot(token: str | None = None, session: BaseSession | None = None) -> Bot:
    if token is None:
        secret = get_settings().telegram_bot_token
        if secret is None:
            raise RuntimeError(
                "TELEGRAM_BOT_TOKEN is not set. Get a token from @BotFather and add it to .env"
            )
        token = secret.get_secret_value()
    if session is None:
        proxy = get_settings().telegram_proxy
        if proxy is not None:
            # Only for networks where api.telegram.org is blocked (http://, socks5://).
            session = AiohttpSession(proxy=proxy.get_secret_value())
    return Bot(
        token=token,
        session=session,
        # HTML is easier to escape safely than Telegram's MarkdownV2.
        default=DefaultBotProperties(parse_mode=ParseMode.HTML, link_preview_is_disabled=True),
    )


def create_storage() -> BaseStorage:
    """FSM state (e.g. "waiting for an image prompt") lives in Redis, so it survives restarts."""
    return RedisStorage.from_url(get_settings().redis_url)


def create_dispatcher(
    storage: BaseStorage | None = None,
    session_factory: async_sessionmaker[AsyncSession] | None = None,
) -> Dispatcher:
    if session_factory is None:
        from app.database.session import SessionLocal

        session_factory = SessionLocal

    dp = Dispatcher(storage=storage or create_storage(), session_factory=session_factory)
    # Order matters: DB session -> user registration/ban check -> rate limit.
    dp.update.outer_middleware(DatabaseSessionMiddleware())
    dp.update.outer_middleware(UserMiddleware())
    dp.update.outer_middleware(RateLimitMiddleware())
    dp.include_routers(*get_routers())
    dp.errors.register(on_error)
    return dp


async def on_error(event: ErrorEvent) -> bool:
    """Log unexpected errors and tell the user something went wrong, without details."""
    logger.error("Error while handling update %s", event.update.update_id, exc_info=event.exception)
    update = event.update
    user = update.message.from_user if update.message else None
    if update.callback_query:
        user = update.callback_query.from_user
    if user is None:
        return True
    text = t(normalize_language(user.language_code), "error.generic")
    try:
        if update.callback_query:
            await update.callback_query.answer(text, show_alert=True)
        elif update.message:
            await update.message.answer(text)
    except Exception:  # noqa: BLE001 - the user may have blocked the bot; nothing else to do
        logger.warning("Could not send the error message to the user")
    return True


async def set_bot_commands(bot: Bot) -> None:
    """Register the command list shown in Telegram's menu, in each supported language."""
    for lang in SUPPORTED_LANGUAGES:
        commands = [BotCommand(command=c, description=t(lang, f"command.{c}")) for c in COMMANDS]
        # English is also the default for every language we don't translate.
        await bot.set_my_commands(commands, language_code=None if lang == "en" else lang)
