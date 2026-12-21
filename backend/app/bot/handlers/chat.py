"""💬 AI Chat: start a conversation, send messages, switch models, and start fresh chats."""

from __future__ import annotations

from html import escape

from aiogram import F, Router
from aiogram.filters import Command
from aiogram.fsm.context import FSMContext
from aiogram.types import CallbackQuery, InlineKeyboardButton, InlineKeyboardMarkup, Message
from sqlalchemy.ext.asyncio import AsyncSession

from app.bot.callbacks import ChatAction, ChatCallback, MenuAction, MenuCallback
from app.bot.handlers.common import (
    combine_with_reply_context,
    send_formatted_reply,
    send_typing_loop,
    show_screen,
)
from app.bot.handlers.models import current_model
from app.bot.i18n import t
from app.bot.states import ChatStates
from app.models import User
from app.models.enums import ModelType
from app.repositories.ai import AIRepository, is_usable
from app.repositories.conversations import ConversationRepository
from app.services.ai.registry import ProviderRegistry
from app.services.ai.router import AIContentBlockedError, AIRouter, AIUnavailableError
from app.services.chat import ChatInputError, ChatInputTooLongError, ChatService

router = Router(name="chat")


def chat_actions_keyboard(
    lang: str, *, include_main_menu: bool = True, include_tools: bool = True
) -> InlineKeyboardMarkup:
    rows = [
        [
            InlineKeyboardButton(
                text=t(lang, "button.new_chat"),
                callback_data=ChatCallback(action=ChatAction.NEW).pack(),
            ),
            InlineKeyboardButton(
                text=t(lang, "button.switch_model"),
                callback_data=MenuCallback(action=MenuAction.MODELS).pack(),
            ),
            InlineKeyboardButton(
                text=t(lang, "button.history"),
                callback_data=MenuCallback(action=MenuAction.HISTORY).pack(),
            ),
        ]
    ]
    if include_tools:
        rows.extend(
            [
                [
                    InlineKeyboardButton(
                        text=t(lang, "menu.academic"),
                        callback_data=MenuCallback(action=MenuAction.ACADEMIC).pack(),
                    ),
                ],
                [
                    InlineKeyboardButton(
                        text=t(lang, "menu.image"),
                        callback_data=MenuCallback(action=MenuAction.IMAGE).pack(),
                    ),
                    InlineKeyboardButton(
                        text=t(lang, "menu.document"),
                        callback_data=MenuCallback(action=MenuAction.DOCUMENT).pack(),
                    ),
                ],
                [
                    InlineKeyboardButton(
                        text=t(lang, "menu.translate"),
                        callback_data=MenuCallback(action=MenuAction.TRANSLATE).pack(),
                    ),
                    InlineKeyboardButton(
                        text=t(lang, "menu.coding"),
                        callback_data=MenuCallback(action=MenuAction.CODING).pack(),
                    ),
                ],
                [
                    InlineKeyboardButton(
                        text=t(lang, "menu.voice"),
                        callback_data=MenuCallback(action=MenuAction.VOICE).pack(),
                    ),
                ],
            ]
        )
    if include_main_menu:
        rows.append(
            [
                InlineKeyboardButton(
                    text=t(lang, "button.main_menu"),
                    callback_data=MenuCallback(action=MenuAction.MAIN).pack(),
                )
            ]
        )
    return InlineKeyboardMarkup(inline_keyboard=rows)


async def _display_model_name(
    db: AsyncSession, user: User, *, conversation_model_id: int | None = None
) -> str:
    repo = AIRepository(db)
    if conversation_model_id is not None:
        conv_model = await repo.get_model(conversation_model_id)
        if is_usable(conv_model, ModelType.TEXT):
            return conv_model.display_name
    usable = await repo.list_usable_models(ModelType.TEXT)
    selected = await current_model(repo, user, usable)
    return selected.display_name if selected else "—"


@router.callback_query(MenuCallback.filter(F.action == MenuAction.CHAT))
async def open_chat(
    callback: CallbackQuery, lang: str, user: User, db: AsyncSession, state: FSMContext
) -> None:
    await state.set_state(ChatStates.chatting)
    data = await state.get_data()
    conv_id = data.get("conversation_id")
    conv = await ConversationRepository(db).get(user.id, conv_id) if isinstance(conv_id, int) else None
    if conv is None and conv_id is not None:
        await state.update_data(conversation_id=None)

    model_name = await _display_model_name(db, user, conversation_model_id=conv.model_id if conv else None)
    if conv is not None:
        text = t(lang, "chat.ready_active", title=escape(conv.title), model=escape(model_name))
    else:
        text = t(lang, "chat.ready", model=escape(model_name))
    await show_screen(callback, text, chat_actions_keyboard(lang))


@router.message(Command("new"))
async def cmd_new_chat(message: Message, lang: str, user: User, db: AsyncSession, state: FSMContext) -> None:
    await state.set_state(ChatStates.chatting)
    await state.update_data(conversation_id=None)
    model_name = await _display_model_name(db, user)
    await message.answer(
        t(lang, "chat.new_started", model=escape(model_name)),
        reply_markup=chat_actions_keyboard(lang),
    )


@router.callback_query(ChatCallback.filter(F.action == ChatAction.NEW))
async def on_new_chat(
    callback: CallbackQuery, lang: str, user: User, db: AsyncSession, state: FSMContext
) -> None:
    await state.set_state(ChatStates.chatting)
    await state.update_data(conversation_id=None)
    model_name = await _display_model_name(db, user)
    await show_screen(
        callback,
        t(lang, "chat.new_started", model=escape(model_name)),
        chat_actions_keyboard(lang),
    )


@router.message(F.text & ~F.text.startswith("/"))
async def handle_chat_message(
    message: Message,
    lang: str,
    user: User,
    db: AsyncSession,
    state: FSMContext,
    ai_registry: ProviderRegistry | None = None,
) -> None:
    data = await state.get_data()
    conv_id = data.get("conversation_id") if isinstance(data.get("conversation_id"), int) else None

    user_text = combine_with_reply_context(message, message.text or "")
    service = ChatService(db, router=AIRouter(db, registry=ai_registry))
    try:
        async with send_typing_loop(message.bot, message.chat.id):
            reply = await service.send_message(user, user_text, conversation_id=conv_id)
    except ChatInputTooLongError as exc:
        await message.answer(t(lang, "chat.too_long", limit=exc.max_chars))
        return
    except ChatInputError:
        await message.answer(t(lang, "chat.empty"))
        return
    except AIContentBlockedError:
        await message.answer(t(lang, "chat.blocked"))
        return
    except AIUnavailableError:
        await message.answer(t(lang, "chat.unavailable"), reply_markup=chat_actions_keyboard(lang))
        return

    await state.set_state(ChatStates.chatting)
    await state.update_data(conversation_id=reply.conversation_id)

    footer = (
        t(lang, "chat.fallback_note", model=escape(reply.model.display_name)) if reply.used_fallback else None
    )
    await send_formatted_reply(
        message,
        reply.text,
        reply_markup=chat_actions_keyboard(lang, include_main_menu=False, include_tools=False),
        footer_html=footer,
    )
