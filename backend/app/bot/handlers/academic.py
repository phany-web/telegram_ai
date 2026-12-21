"""🎓 All-in-One Academic English Studio bot handler."""

from __future__ import annotations

from html import escape

from aiogram import F, Router
from aiogram.enums import ChatAction as TelegramChatAction
from aiogram.filters import Command
from aiogram.fsm.context import FSMContext
from aiogram.types import BufferedInputFile, CallbackQuery, InlineKeyboardMarkup, Message
from sqlalchemy.ext.asyncio import AsyncSession

from app.bot.callbacks import AcademicCallback, MenuAction, MenuCallback
from app.bot.handlers.common import (
    combine_with_reply_context,
    send_formatted_reply,
    send_typing_loop,
    show_screen,
)
from app.bot.i18n import t
from app.bot.keyboards.menus import back_to_chat_keyboard
from app.bot.states import AcademicStates
from app.models import User
from app.services.academic import AcademicInputError, AcademicMode, AcademicService
from app.services.ai.registry import ProviderRegistry
from app.services.ai.router import AIContentBlockedError, AIRouter, AIUnavailableError
from app.services.documents.generator import FileGenerationService, detect_requested_file_format

router = Router(name="academic")


def academic_keyboard(lang: str) -> InlineKeyboardMarkup:
    return back_to_chat_keyboard(lang)


@router.message(Command("academic"))
async def cmd_academic(message: Message, lang: str, state: FSMContext) -> None:
    await state.set_state(AcademicStates.waiting_text)
    await state.update_data(academic_mode=AcademicMode.ALL.value)
    await message.answer(t(lang, "academic.all_ready"), reply_markup=academic_keyboard(lang))


@router.callback_query(MenuCallback.filter(F.action == MenuAction.ACADEMIC))
async def open_academic(callback: CallbackQuery, lang: str, state: FSMContext) -> None:
    await state.set_state(AcademicStates.waiting_text)
    await state.update_data(academic_mode=AcademicMode.ALL.value)
    await show_screen(callback, t(lang, "academic.all_ready"), academic_keyboard(lang))


@router.callback_query(AcademicCallback.filter())
async def pick_academic_mode(callback: CallbackQuery, lang: str, state: FSMContext) -> None:
    # Keep compatibility with any older mode buttons still visible in chat history.
    await state.set_state(AcademicStates.waiting_text)
    await state.update_data(academic_mode=AcademicMode.ALL.value)
    await show_screen(callback, t(lang, "academic.all_ready"), academic_keyboard(lang))


@router.message(AcademicStates.waiting_text, F.text & ~F.text.startswith("/"))
async def handle_academic_text(
    message: Message,
    lang: str,
    user: User,
    db: AsyncSession,
    state: FSMContext,
    ai_registry: ProviderRegistry | None = None,
) -> None:
    raw_text = message.text or ""
    user_text = combine_with_reply_context(message, raw_text)

    requested_fmt = detect_requested_file_format(raw_text)
    if requested_fmt is not None:
        gen_service = FileGenerationService(db, router=AIRouter(db, registry=ai_registry))
        try:
            async with send_typing_loop(
                message.bot, message.chat.id, action=TelegramChatAction.UPLOAD_DOCUMENT
            ):
                generated = await gen_service.generate_from_prompt(user, user_text, file_format=requested_fmt)
        except AIContentBlockedError:
            await message.answer(t(lang, "chat.blocked"))
            return
        except AIUnavailableError:
            await message.answer(t(lang, "chat.unavailable"))
            return
        caption = t(
            lang,
            "file.generated_caption",
            title=escape(generated.title),
            fmt=escape(generated.format_label),
        )
        await message.answer_document(
            BufferedInputFile(generated.data, filename=generated.filename),
            caption=caption,
        )
        return

    service = AcademicService(db, router=AIRouter(db, registry=ai_registry))
    try:
        async with send_typing_loop(message.bot, message.chat.id):
            reply = await service.assist(user, user_text, mode=AcademicMode.ALL)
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

    await send_formatted_reply(message, reply.text, reply_markup=academic_keyboard(lang))
