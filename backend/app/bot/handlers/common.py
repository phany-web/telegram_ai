"""Helpers shared by handlers."""

from __future__ import annotations

import asyncio
import logging
from collections.abc import AsyncIterator
from contextlib import asynccontextmanager, suppress

from aiogram import Bot
from aiogram.enums import ChatAction, ParseMode
from aiogram.exceptions import TelegramBadRequest
from aiogram.types import CallbackQuery, InlineKeyboardMarkup, Message

from app.bot.formatting import TELEGRAM_MESSAGE_LIMIT, format_and_split_telegram_html, split_markdown

logger = logging.getLogger(__name__)


def combine_with_reply_context(message: Message, text: str) -> str:
    """Include the text/caption of a replied-to Telegram message so the AI sees what the user refers to."""
    replied = message.reply_to_message
    if replied is None:
        return text
    quoted = (replied.text or replied.caption or "").strip()
    if not quoted:
        return text
    return f"[Replied-to message]\n{quoted}\n\n[User message]\n{text}"


async def show_screen(
    event: Message | CallbackQuery,
    text: str,
    reply_markup: InlineKeyboardMarkup | None = None,
    *,
    notice: str | None = None,
) -> None:
    """Show a menu screen.

    For a button press the bot edits the message the button belongs to, so navigating
    menus doesn't flood the chat. For a typed command it sends a new message.
    `notice` is shown as a short pop-up on button presses, or above the text for commands.
    """
    if isinstance(event, Message):
        await event.answer(f"{notice}\n\n{text}" if notice else text, reply_markup=reply_markup)
        return

    message = event.message
    edited = False
    if isinstance(message, Message):
        try:
            await message.edit_text(text, reply_markup=reply_markup)
            edited = True
        except TelegramBadRequest as exc:
            edited = "message is not modified" in exc.message
            if not edited:
                logger.debug("Edit failed, sending a new message instead: %s", exc.message)
    if not edited:
        # The original message is gone, too old or not editable: send a fresh one.
        await event.bot.send_message(event.from_user.id, text, reply_markup=reply_markup)
    await event.answer(notice)


@asynccontextmanager
async def send_typing_loop(
    bot: Bot | None,
    chat_id: int,
    *,
    action: ChatAction = ChatAction.TYPING,
    interval: float = 4.0,
) -> AsyncIterator[None]:
    """Keep a Telegram chat action (e.g. 'typing...', 'uploading photo...') alive while waiting."""
    if bot is None:
        yield
        return

    async def _loop() -> None:
        while True:
            try:
                await bot.send_chat_action(chat_id=chat_id, action=action)
            except Exception:  # noqa: BLE001 - chat action is best-effort
                logger.debug("Could not send chat action", exc_info=True)
                return
            await asyncio.sleep(interval)

    task = asyncio.create_task(_loop())
    try:
        yield
    finally:
        task.cancel()
        with suppress(asyncio.CancelledError):
            await task


async def send_formatted_reply(
    message: Message,
    markdown_text: str,
    *,
    reply_markup: InlineKeyboardMarkup | None = None,
    footer_html: str | None = None,
) -> None:
    """Send an AI Markdown reply as one or more Telegram-safe HTML messages.

    If Telegram rejects HTML entities for any chunk, falls back to plain text so the
    user never loses the AI's answer.
    """
    chunks = format_and_split_telegram_html(markdown_text)
    if footer_html:
        combined = f"{chunks[-1]}\n\n{footer_html}"
        if len(combined) <= TELEGRAM_MESSAGE_LIMIT:
            chunks[-1] = combined
        else:
            chunks.append(footer_html)

    last_index = len(chunks) - 1
    plain_chunks: list[str] | None = None
    for idx, html_chunk in enumerate(chunks):
        markup = reply_markup if idx == last_index else None
        try:
            await message.answer(html_chunk, parse_mode=ParseMode.HTML, reply_markup=markup)
        except TelegramBadRequest as exc:
            logger.warning("Telegram rejected formatted HTML (%s); falling back to plain text", exc.message)
            if plain_chunks is None:
                plain_chunks = split_markdown(markdown_text)
            fallback_text = plain_chunks[min(idx, len(plain_chunks) - 1)]
            await message.answer(fallback_text, parse_mode=None, reply_markup=markup)
