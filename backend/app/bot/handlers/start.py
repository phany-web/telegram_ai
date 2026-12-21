"""/start, /menu and the main menu screen."""

from __future__ import annotations

from html import escape

from aiogram import F, Router
from aiogram.filters import Command, CommandStart
from aiogram.fsm.context import FSMContext
from aiogram.types import CallbackQuery, Message

from app.bot.callbacks import MenuAction, MenuCallback
from app.bot.handlers.common import show_screen
from app.bot.i18n import t
from app.bot.keyboards.menus import main_menu_keyboard
from app.models import User

router = Router(name="start")


@router.message(CommandStart())
async def cmd_start(message: Message, user: User, is_new_user: bool, lang: str, state: FSMContext) -> None:
    await state.clear()  # /start always leaves any unfinished flow
    name = escape(user.first_name or user.username or "")
    key = "welcome.new" if is_new_user else "welcome.back"
    await message.answer(t(lang, key, name=name), reply_markup=main_menu_keyboard(lang))


@router.message(Command("menu"))
async def cmd_menu(message: Message, lang: str, state: FSMContext) -> None:
    await state.clear()
    await message.answer(t(lang, "menu.title"), reply_markup=main_menu_keyboard(lang))


@router.callback_query(MenuCallback.filter(F.action == MenuAction.MAIN))
async def on_main_menu(callback: CallbackQuery, lang: str, state: FSMContext) -> None:
    await state.clear()
    await show_screen(callback, t(lang, "menu.title"), main_menu_keyboard(lang))
