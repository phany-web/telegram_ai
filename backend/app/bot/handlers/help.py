"""/help."""

from __future__ import annotations

from aiogram import F, Router
from aiogram.filters import Command
from aiogram.types import CallbackQuery, Message

from app.bot.callbacks import MenuAction, MenuCallback
from app.bot.handlers.common import show_screen
from app.bot.i18n import t
from app.bot.keyboards.menus import back_to_menu_keyboard

router = Router(name="help")


@router.message(Command("help"))
@router.callback_query(MenuCallback.filter(F.action == MenuAction.HELP))
async def show_help(event: Message | CallbackQuery, lang: str) -> None:
    await show_screen(event, t(lang, "help.text"), back_to_menu_keyboard(lang))
