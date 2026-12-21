"""🗂 Conversation History: paginated list, preview, continue, and delete."""

from __future__ import annotations

import math
from html import escape

from aiogram import F, Router
from aiogram.fsm.context import FSMContext
from aiogram.types import CallbackQuery, InlineKeyboardButton, InlineKeyboardMarkup
from sqlalchemy.ext.asyncio import AsyncSession

from app.bot.callbacks import HistoryAction, HistoryCallback, MenuAction, MenuCallback
from app.bot.handlers.chat import chat_actions_keyboard
from app.bot.handlers.common import show_screen
from app.bot.i18n import t
from app.bot.states import ChatStates
from app.models import Message as DbMessage
from app.models import User
from app.models.enums import MessageRole
from app.repositories.conversations import ConversationRepository, ConversationSummary

router = Router(name="history")

HISTORY_PAGE_SIZE = 5
PREVIEW_MESSAGE_COUNT = 4
PREVIEW_CHAR_LIMIT = 220


def _truncate(text: str, limit: int) -> str:
    compact = " ".join(text.split())
    if len(compact) <= limit:
        return compact
    return compact[: limit - 1].rstrip() + "…"


def _history_list_keyboard(
    lang: str,
    items: list[ConversationSummary],
    *,
    page: int,
    total_pages: int,
) -> InlineKeyboardMarkup:
    rows: list[list[InlineKeyboardButton]] = []
    for item in items:
        title = _truncate(item.conversation.title, 40)
        label = f"💬 {title} ({item.message_count})"
        rows.append(
            [
                InlineKeyboardButton(
                    text=label,
                    callback_data=HistoryCallback(
                        action=HistoryAction.VIEW,
                        conversation_id=item.conversation.id,
                        page=page,
                    ).pack(),
                )
            ]
        )

    if total_pages > 1:
        nav: list[InlineKeyboardButton] = []
        if page > 1:
            nav.append(
                InlineKeyboardButton(
                    text=t(lang, "button.prev_page"),
                    callback_data=HistoryCallback(action=HistoryAction.LIST, page=page - 1).pack(),
                )
            )
        nav.append(
            InlineKeyboardButton(
                text=f"{page}/{total_pages}",
                callback_data=HistoryCallback(action=HistoryAction.LIST, page=page).pack(),
            )
        )
        if page < total_pages:
            nav.append(
                InlineKeyboardButton(
                    text=t(lang, "button.next_page"),
                    callback_data=HistoryCallback(action=HistoryAction.LIST, page=page + 1).pack(),
                )
            )
        rows.append(nav)

    rows.append(
        [
            InlineKeyboardButton(
                text=t(lang, "button.main_menu"),
                callback_data=MenuCallback(action=MenuAction.MAIN).pack(),
            )
        ]
    )
    return InlineKeyboardMarkup(inline_keyboard=rows)


def _empty_history_keyboard(lang: str) -> InlineKeyboardMarkup:
    return InlineKeyboardMarkup(
        inline_keyboard=[
            [
                InlineKeyboardButton(
                    text=t(lang, "menu.chat"),
                    callback_data=MenuCallback(action=MenuAction.CHAT).pack(),
                )
            ],
            [
                InlineKeyboardButton(
                    text=t(lang, "button.main_menu"),
                    callback_data=MenuCallback(action=MenuAction.MAIN).pack(),
                )
            ],
        ]
    )


def _conversation_detail_keyboard(lang: str, conversation_id: int, page: int) -> InlineKeyboardMarkup:
    return InlineKeyboardMarkup(
        inline_keyboard=[
            [
                InlineKeyboardButton(
                    text=t(lang, "button.continue_chat"),
                    callback_data=HistoryCallback(
                        action=HistoryAction.CONTINUE, conversation_id=conversation_id, page=page
                    ).pack(),
                ),
                InlineKeyboardButton(
                    text=t(lang, "button.delete"),
                    callback_data=HistoryCallback(
                        action=HistoryAction.DELETE, conversation_id=conversation_id, page=page
                    ).pack(),
                ),
            ],
            [
                InlineKeyboardButton(
                    text=t(lang, "button.back"),
                    callback_data=HistoryCallback(action=HistoryAction.LIST, page=page).pack(),
                ),
                InlineKeyboardButton(
                    text=t(lang, "button.main_menu"),
                    callback_data=MenuCallback(action=MenuAction.MAIN).pack(),
                ),
            ],
        ]
    )


def _confirm_delete_keyboard(lang: str, conversation_id: int, page: int) -> InlineKeyboardMarkup:
    return InlineKeyboardMarkup(
        inline_keyboard=[
            [
                InlineKeyboardButton(
                    text=t(lang, "button.confirm_delete"),
                    callback_data=HistoryCallback(
                        action=HistoryAction.CONFIRM_DELETE, conversation_id=conversation_id, page=page
                    ).pack(),
                ),
                InlineKeyboardButton(
                    text=t(lang, "button.cancel"),
                    callback_data=HistoryCallback(
                        action=HistoryAction.VIEW, conversation_id=conversation_id, page=page
                    ).pack(),
                ),
            ]
        ]
    )


def _format_preview(lang: str, messages: list[DbMessage]) -> str:
    if not messages:
        return t(lang, "history.no_messages")
    lines: list[str] = []
    for msg in messages:
        role_label = (
            t(lang, "history.role_user")
            if msg.role == MessageRole.USER
            else t(lang, "history.role_assistant")
        )
        snippet = escape(_truncate(msg.content, PREVIEW_CHAR_LIMIT))
        lines.append(f"<b>{role_label}:</b> {snippet}")
    return "\n\n".join(lines)


async def render_history_list(
    callback: CallbackQuery,
    lang: str,
    user: User,
    db: AsyncSession,
    *,
    page: int = 1,
    notice: str | None = None,
) -> None:
    repo = ConversationRepository(db)
    page = max(1, page)
    items, total = await repo.list_for_user(
        user.id, limit=HISTORY_PAGE_SIZE, offset=(page - 1) * HISTORY_PAGE_SIZE
    )
    if total == 0:
        await show_screen(callback, t(lang, "history.empty"), _empty_history_keyboard(lang), notice=notice)
        return

    total_pages = max(1, math.ceil(total / HISTORY_PAGE_SIZE))
    if page > total_pages:
        page = total_pages
        items, total = await repo.list_for_user(
            user.id, limit=HISTORY_PAGE_SIZE, offset=(page - 1) * HISTORY_PAGE_SIZE
        )

    await show_screen(
        callback,
        t(lang, "history.title", total=total),
        _history_list_keyboard(lang, items, page=page, total_pages=total_pages),
        notice=notice,
    )


@router.callback_query(MenuCallback.filter(F.action == MenuAction.HISTORY))
async def open_history(callback: CallbackQuery, lang: str, user: User, db: AsyncSession) -> None:
    await render_history_list(callback, lang, user, db, page=1)


@router.callback_query(HistoryCallback.filter(F.action == HistoryAction.LIST))
async def list_history_page(
    callback: CallbackQuery, callback_data: HistoryCallback, lang: str, user: User, db: AsyncSession
) -> None:
    await render_history_list(callback, lang, user, db, page=callback_data.page)


@router.callback_query(HistoryCallback.filter(F.action == HistoryAction.VIEW))
async def view_conversation(
    callback: CallbackQuery, callback_data: HistoryCallback, lang: str, user: User, db: AsyncSession
) -> None:
    repo = ConversationRepository(db)
    conv = await repo.get(user.id, callback_data.conversation_id)
    if conv is None:
        await render_history_list(
            callback, lang, user, db, page=callback_data.page, notice=t(lang, "history.not_found")
        )
        return

    count = await repo.count_messages(user.id, conv.id)
    recent = await repo.get_recent_messages(user.id, conv.id, limit=PREVIEW_MESSAGE_COUNT)
    model_name = conv.model.display_name if conv.model else "—"
    text = t(
        lang,
        "history.view",
        title=escape(conv.title),
        model=escape(model_name),
        count=count,
        preview=_format_preview(lang, recent),
    )
    await show_screen(callback, text, _conversation_detail_keyboard(lang, conv.id, callback_data.page))


@router.callback_query(HistoryCallback.filter(F.action == HistoryAction.CONTINUE))
async def continue_conversation(
    callback: CallbackQuery,
    callback_data: HistoryCallback,
    lang: str,
    user: User,
    db: AsyncSession,
    state: FSMContext,
) -> None:
    repo = ConversationRepository(db)
    conv = await repo.get(user.id, callback_data.conversation_id)
    if conv is None:
        await render_history_list(
            callback, lang, user, db, page=callback_data.page, notice=t(lang, "history.not_found")
        )
        return

    await state.set_state(ChatStates.chatting)
    await state.update_data(conversation_id=conv.id)
    model_name = conv.model.display_name if conv.model else "—"
    await show_screen(
        callback,
        t(lang, "chat.continued", title=escape(conv.title), model=escape(model_name)),
        chat_actions_keyboard(lang),
    )


@router.callback_query(HistoryCallback.filter(F.action == HistoryAction.DELETE))
async def ask_delete_conversation(
    callback: CallbackQuery, callback_data: HistoryCallback, lang: str, user: User, db: AsyncSession
) -> None:
    repo = ConversationRepository(db)
    conv = await repo.get(user.id, callback_data.conversation_id)
    if conv is None:
        await render_history_list(
            callback, lang, user, db, page=callback_data.page, notice=t(lang, "history.not_found")
        )
        return

    await show_screen(
        callback,
        t(lang, "history.confirm_delete", title=escape(conv.title)),
        _confirm_delete_keyboard(lang, conv.id, callback_data.page),
    )


@router.callback_query(HistoryCallback.filter(F.action == HistoryAction.CONFIRM_DELETE))
async def confirm_delete_conversation(
    callback: CallbackQuery,
    callback_data: HistoryCallback,
    lang: str,
    user: User,
    db: AsyncSession,
    state: FSMContext,
) -> None:
    repo = ConversationRepository(db)
    deleted = await repo.delete(user.id, callback_data.conversation_id)
    if not deleted:
        await render_history_list(
            callback, lang, user, db, page=callback_data.page, notice=t(lang, "history.not_found")
        )
        return

    data = await state.get_data()
    if data.get("conversation_id") == callback_data.conversation_id:
        await state.update_data(conversation_id=None)

    await render_history_list(
        callback, lang, user, db, page=callback_data.page, notice=t(lang, "history.deleted")
    )
