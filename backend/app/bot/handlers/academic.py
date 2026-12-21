"""🎓 Academic English Studio bot handlers (Essay, Grammar, Paraphrase, IELTS, Vocab, Citations)."""

from __future__ import annotations

from html import escape

from aiogram import F, Router
from aiogram.filters import Command
from aiogram.fsm.context import FSMContext
from aiogram.types import CallbackQuery, InlineKeyboardMarkup, Message
from aiogram.utils.keyboard import InlineKeyboardBuilder
from sqlalchemy.ext.asyncio import AsyncSession

from app.bot.callbacks import AcademicCallback, MenuAction, MenuCallback
from app.bot.handlers.common import send_formatted_reply, send_typing_loop, show_screen
from app.bot.i18n import t
from app.bot.keyboards.menus import back_to_chat_row
from app.bot.states import AcademicStates
from app.models import User
from app.services.academic import AcademicInputError, AcademicMode, AcademicService
from app.services.ai.registry import ProviderRegistry
from app.services.ai.router import AIContentBlockedError, AIRouter, AIUnavailableError

router = Router(name="academic")


def academic_keyboard(lang: str, selected: AcademicMode = AcademicMode.ESSAY) -> InlineKeyboardMarkup:
    builder = InlineKeyboardBuilder()
    for mode in AcademicMode:
        prefix = "✅ " if mode == selected else ""
        builder.button(
            text=f"{prefix}{t(lang, f'academic.mode.{mode.value}')}",
            callback_data=AcademicCallback(mode=mode),
        )
    builder.adjust(2)
    builder.row(*back_to_chat_row(lang))
    return builder.as_markup()


def _mode_screen_text(lang: str, mode: AcademicMode) -> str:
    return t(
        lang,
        "academic.ready",
        mode=escape(t(lang, f"academic.mode.{mode.value}")),
        hint=t(lang, f"academic.hint.{mode.value}"),
    )


@router.message(Command("academic"))
async def cmd_academic(message: Message, lang: str, state: FSMContext) -> None:
    mode = AcademicMode.ESSAY
    await state.set_state(AcademicStates.waiting_text)
    await state.update_data(academic_mode=mode.value)
    await message.answer(_mode_screen_text(lang, mode), reply_markup=academic_keyboard(lang, mode))


@router.callback_query(MenuCallback.filter(F.action == MenuAction.ACADEMIC))
async def open_academic(callback: CallbackQuery, lang: str, state: FSMContext) -> None:
    mode = AcademicMode.ESSAY
    await state.set_state(AcademicStates.waiting_text)
    await state.update_data(academic_mode=mode.value)
    await show_screen(callback, _mode_screen_text(lang, mode), academic_keyboard(lang, mode))


@router.callback_query(AcademicCallback.filter())
async def pick_academic_mode(
    callback: CallbackQuery,
    callback_data: AcademicCallback,
    lang: str,
    state: FSMContext,
) -> None:
    mode = callback_data.mode
    await state.set_state(AcademicStates.waiting_text)
    await state.update_data(academic_mode=mode.value)
    await show_screen(callback, _mode_screen_text(lang, mode), academic_keyboard(lang, mode))


@router.message(AcademicStates.waiting_text, F.text & ~F.text.startswith("/"))
async def handle_academic_text(
    message: Message,
    lang: str,
    user: User,
    db: AsyncSession,
    state: FSMContext,
    ai_registry: ProviderRegistry | None = None,
) -> None:
    data = await state.get_data()
    raw_mode = str(data.get("academic_mode") or AcademicMode.ESSAY.value)
    try:
        mode = AcademicMode(raw_mode)
    except ValueError:
        mode = AcademicMode.ESSAY

    service = AcademicService(db, router=AIRouter(db, registry=ai_registry))
    try:
        async with send_typing_loop(message.bot, message.chat.id):
            reply = await service.assist(user, message.text or "", mode=mode)
    except AcademicInputError as exc:
        if exc.max_chars:
            await message.answer(t(lang, "chat.too_long", limit=exc.max_chars))
        else:
            await message.answer(t(lang, "chat.empty"))
        return
    except AIContentBlockedError:
        await message.answer(t(lang, "chat.blocked"))
        return
    except AIUnavailableError:
        await message.answer(t(lang, "chat.unavailable"))
        return

    await send_formatted_reply(message, reply.text, reply_markup=academic_keyboard(lang, mode))
