"""Production Telegram webhook endpoint (BOT_MODE=webhook).

Validates the `X-Telegram-Bot-Api-Secret-Token` header with constant-time comparison
before feeding the update into the aiogram dispatcher.
"""

from __future__ import annotations

import hmac
import logging
from typing import Any

from aiogram import Bot, Dispatcher
from aiogram.types import Update
from fastapi import APIRouter, Header, HTTPException, Request, status

from app.core.config import BotMode, get_settings
from app.database.session import SessionLocal

logger = logging.getLogger(__name__)

router = APIRouter(tags=["telegram-webhook"])


def _verify_secret(provided: str | None, expected: str | None) -> bool:
    if not expected:
        return True
    if not provided:
        return False
    return hmac.compare_digest(provided, expected)


@router.post("/telegram/webhook")
async def telegram_webhook(
    request: Request,
    x_telegram_bot_api_secret_token: str | None = Header(default=None),
) -> dict[str, Any]:
    settings = get_settings()
    if settings.bot_mode != BotMode.WEBHOOK:
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail="Webhook mode is disabled")

    expected_secret = (
        settings.webhook_secret_token.get_secret_value() if settings.webhook_secret_token else None
    )
    if not _verify_secret(x_telegram_bot_api_secret_token, expected_secret):
        logger.warning("Rejected Telegram webhook with invalid secret token")
        raise HTTPException(status_code=status.HTTP_403_FORBIDDEN, detail="Invalid webhook secret")

    bot: Bot | None = getattr(request.app.state, "telegram_bot", None)
    dp: Dispatcher | None = getattr(request.app.state, "telegram_dp", None)
    if bot is None or dp is None:
        raise HTTPException(
            status_code=status.HTTP_503_SERVICE_UNAVAILABLE, detail="Telegram bot is not initialized"
        )

    payload = await request.json()
    try:
        update = Update.model_validate(payload, context={"bot": bot})
    except Exception as exc:  # noqa: BLE001
        raise HTTPException(status_code=status.HTTP_400_BAD_REQUEST, detail="Invalid update") from exc

    session_factory = getattr(request.app.state, "session_factory", SessionLocal)
    await dp.feed_update(bot, update, session_factory=session_factory)
    return {"ok": True}
