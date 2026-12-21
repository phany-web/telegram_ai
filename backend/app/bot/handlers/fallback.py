"""Catch-all handlers. This router must be included last."""

from __future__ import annotations

from aiogram import Router
from aiogram.types import CallbackQuery, Message

from app.bot.i18n import t
from app.bot.keyboards.menus import main_menu_keyboard

router = Router(name="fallback")


@router.message()
async def unknown_message(message: Message, lang: str) -> None:
    await message.answer(t(lang, "fallback.text"), reply_markup=main_menu_keyboard(lang))


@router.callback_query()
async def unknown_callback(callback: CallbackQuery) -> None:
    # Buttons from an old version of a menu: just stop the loading spinner.
    await callback.answer()
