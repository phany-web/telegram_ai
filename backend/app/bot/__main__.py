"""Run the bot with long polling (development).

    python -m app.bot

In production (BOT_MODE=webhook) Telegram sends updates to the API's webhook endpoint
instead, and this runner refuses to start so the two modes never compete for updates.
"""

from __future__ import annotations

import asyncio
import logging
import sys

from aiogram.exceptions import TelegramNetworkError, TelegramUnauthorizedError

from app.bot.factory import create_bot, create_dispatcher, set_bot_commands
from app.core.config import BotMode, get_settings
from app.core.logging import setup_logging
from app.database.redis import close_redis
from app.database.session import engine
from app.services.ai.registry import registry as ai_registry

logger = logging.getLogger("app.bot")


async def run_polling() -> None:
    bot = create_bot()
    dp = create_dispatcher()
    try:
        try:
            me = await bot.get_me()
        except TelegramUnauthorizedError:
            logger.error("Telegram rejected TELEGRAM_BOT_TOKEN. Check the token from @BotFather.")
            raise SystemExit(1) from None
        except TelegramNetworkError as exc:
            logger.error(
                "Cannot reach api.telegram.org (%s). If Telegram is blocked on this network, "
                "use a VPN or set TELEGRAM_PROXY in .env.",
                exc.message,
            )
            raise SystemExit(1) from None
        logger.info("Bot @%s (id %s) starting in polling mode", me.username, me.id)
        # Polling and a webhook can't be active together; remove any old webhook.
        await bot.delete_webhook(drop_pending_updates=False)
        await set_bot_commands(bot)
        await dp.start_polling(bot, allowed_updates=dp.resolve_used_update_types())
    finally:
        await dp.storage.close()
        await bot.session.close()
        await ai_registry.close()
        await close_redis()
        await engine.dispose()


def main() -> int:
    settings = get_settings()
    setup_logging(settings.log_level)
    if settings.bot_mode == BotMode.WEBHOOK:
        logger.error("BOT_MODE=webhook: updates are delivered to the API webhook; polling is disabled.")
        return 1
    try:
        asyncio.run(run_polling())
    except KeyboardInterrupt:
        logger.info("Bot stopped")
    return 0


if __name__ == "__main__":
    sys.exit(main())
