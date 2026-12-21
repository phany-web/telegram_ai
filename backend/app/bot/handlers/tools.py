"""🌐 Translation and 💻 Coding Assistant bot handlers."""

from __future__ import annotations

from html import escape

from aiogram import F, Router
from aiogram.fsm.context import FSMContext
from aiogram.types import CallbackQuery, InlineKeyboardButton, InlineKeyboardMarkup, Message
from aiogram.utils.keyboard import InlineKeyboardBuilder
from sqlalchemy.ext.asyncio import AsyncSession

from app.bot.callbacks import CodingCallback, CodingMode, MenuAction, MenuCallback, TranslateCallback
from app.bot.handlers.common import send_formatted_reply, send_typing_loop, show_screen
from app.bot.i18n import t
from app.bot.states import CodingStates, TranslateStates
from app.models import User
from app.services.ai.registry import ProviderRegistry
from app.services.ai.router import AIContentBlockedError, AIRouter, AIUnavailableError
from app.services.tools import TRANSLATION_TARGETS, CodingService, ToolInputError, TranslationService

router = Router(name="tools")

_TRANSLATE_BUTTONS: list[tuple[str, str]] = [
    ("auto", "🔄 KM ↔ EN"),
    ("km", "🇰🇭 Khmer"),
    ("en", "🇬🇧 English"),
    ("fr", "🇫🇷 French"),
    ("ja", "🇯🇵 Japanese"),
    ("zh", "🇨🇳 Chinese"),
    ("ko", "🇰🇷 Korean"),
    ("th", "🇹🇭 Thai"),
]


def _translate_keyboard(lang: str, selected: str | None = None) -> InlineKeyboardMarkup:
    builder = InlineKeyboardBuilder()
    for code, label in _TRANSLATE_BUTTONS:
        prefix = "✅ " if code == selected else ""
        builder.button(text=f"{prefix}{label}", callback_data=TranslateCallback(target=code))
    builder.adjust(2)
    builder.row(
        InlineKeyboardButton(
            text=t(lang, "button.main_menu"), callback_data=MenuCallback(action=MenuAction.MAIN).pack()
        )
    )
    return builder.as_markup()


def _coding_keyboard(lang: str, selected: CodingMode = CodingMode.WRITE) -> InlineKeyboardMarkup:
    builder = InlineKeyboardBuilder()
    for mode in CodingMode:
        prefix = "✅ " if mode == selected else ""
        builder.button(
            text=f"{prefix}{t(lang, f'coding.mode.{mode.value}')}",
            callback_data=CodingCallback(mode=mode),
        )
    builder.adjust(2)
    builder.row(
        InlineKeyboardButton(
            text=t(lang, "button.main_menu"), callback_data=MenuCallback(action=MenuAction.MAIN).pack()
        )
    )
    return builder.as_markup()


# --- 🌐 Translation -----------------------------------------------------------


@router.callback_query(MenuCallback.filter(F.action == MenuAction.TRANSLATE))
async def open_translate(callback: CallbackQuery, lang: str, state: FSMContext) -> None:
    await state.set_state(TranslateStates.waiting_text)
    await state.update_data(translate_target="auto")
    await show_screen(callback, t(lang, "translate.choose"), _translate_keyboard(lang, "auto"))


@router.callback_query(TranslateCallback.filter())
async def pick_translate_target(
    callback: CallbackQuery, callback_data: TranslateCallback, lang: str, state: FSMContext
) -> None:
    target = callback_data.target
    if target not in TRANSLATION_TARGETS:
        await callback.answer()
        return
    await state.set_state(TranslateStates.waiting_text)
    await state.update_data(translate_target=target)
    await show_screen(
        callback,
        t(lang, "translate.ready", target=escape(TRANSLATION_TARGETS[target])),
        _translate_keyboard(lang, target),
    )


@router.message(TranslateStates.waiting_text, F.text & ~F.text.startswith("/"))
async def handle_translate_text(
    message: Message,
    lang: str,
    user: User,
    db: AsyncSession,
    state: FSMContext,
    ai_registry: ProviderRegistry | None = None,
) -> None:
    data = await state.get_data()
    target = str(data.get("translate_target") or "auto")
    service = TranslationService(db, router=AIRouter(db, registry=ai_registry))
    try:
        async with send_typing_loop(message.bot, message.chat.id):
            reply = await service.translate(user, message.text or "", target=target)
    except ToolInputError as exc:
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

    await send_formatted_reply(message, reply.text, reply_markup=_translate_keyboard(lang, target))


# --- 💻 Coding Assistant ------------------------------------------------------


@router.callback_query(MenuCallback.filter(F.action == MenuAction.CODING))
async def open_coding(callback: CallbackQuery, lang: str, state: FSMContext) -> None:
    await state.set_state(CodingStates.waiting_prompt)
    await state.update_data(coding_mode=CodingMode.WRITE.value)
    await show_screen(
        callback,
        t(lang, "coding.ready", mode=escape(t(lang, "coding.mode.write"))),
        _coding_keyboard(lang, CodingMode.WRITE),
    )


@router.callback_query(CodingCallback.filter())
async def pick_coding_mode(
    callback: CallbackQuery, callback_data: CodingCallback, lang: str, state: FSMContext
) -> None:
    mode = callback_data.mode
    await state.set_state(CodingStates.waiting_prompt)
    await state.update_data(coding_mode=mode.value)
    await show_screen(
        callback,
        t(lang, "coding.ready", mode=escape(t(lang, f"coding.mode.{mode.value}"))),
        _coding_keyboard(lang, mode),
    )


@router.message(CodingStates.waiting_prompt, F.text & ~F.text.startswith("/"))
async def handle_coding_prompt(
    message: Message,
    lang: str,
    user: User,
    db: AsyncSession,
    state: FSMContext,
    ai_registry: ProviderRegistry | None = None,
) -> None:
    data = await state.get_data()
    raw_mode = str(data.get("coding_mode") or CodingMode.WRITE.value)
    try:
        mode = CodingMode(raw_mode)
    except ValueError:
        mode = CodingMode.WRITE

    service = CodingService(db, router=AIRouter(db, registry=ai_registry))
    try:
        async with send_typing_loop(message.bot, message.chat.id):
            reply = await service.assist(user, message.text or "", mode=mode.value)
    except ToolInputError as exc:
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

    await send_formatted_reply(message, reply.text, reply_markup=_coding_keyboard(lang, mode))
