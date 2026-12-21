"""📄 Document Assistant: upload PDF/DOCX/TXT/CSV/XLSX, summarize, and ask questions."""

from __future__ import annotations

import io
from html import escape

from aiogram import F, Router
from aiogram.fsm.context import FSMContext
from aiogram.types import CallbackQuery, InlineKeyboardButton, InlineKeyboardMarkup, Message
from sqlalchemy.ext.asyncio import AsyncSession

from app.bot.callbacks import DocumentAction, DocumentCallback, MenuAction, MenuCallback
from app.bot.handlers.common import send_formatted_reply, send_typing_loop, show_screen
from app.bot.i18n import t
from app.bot.states import DocumentStates
from app.core.config import get_settings
from app.models import Document, User
from app.services.ai.registry import ProviderRegistry
from app.services.ai.router import AIContentBlockedError, AIRouter, AIUnavailableError
from app.services.documents.extractor import DocumentValidationError
from app.services.documents.service import DocumentEmptyError, DocumentNotFoundError, DocumentService

router = Router(name="documents")


def _documents_menu_keyboard(lang: str, docs: list[Document]) -> InlineKeyboardMarkup:
    rows: list[list[InlineKeyboardButton]] = []
    for doc in docs:
        label = f"📄 {doc.file_name[:38]} ({doc.chunk_count})"
        rows.append(
            [
                InlineKeyboardButton(
                    text=label,
                    callback_data=DocumentCallback(action=DocumentAction.SELECT, document_id=doc.id).pack(),
                )
            ]
        )
    rows.append(
        [
            InlineKeyboardButton(
                text=t(lang, "button.main_menu"),
                callback_data=MenuCallback(action=MenuAction.MAIN).pack(),
            )
        ]
    )
    return InlineKeyboardMarkup(inline_keyboard=rows)


def _document_actions_keyboard(lang: str, document_id: int) -> InlineKeyboardMarkup:
    return InlineKeyboardMarkup(
        inline_keyboard=[
            [
                InlineKeyboardButton(
                    text=t(lang, "button.summarize"),
                    callback_data=DocumentCallback(
                        action=DocumentAction.SUMMARIZE, document_id=document_id
                    ).pack(),
                ),
                InlineKeyboardButton(
                    text=t(lang, "button.delete"),
                    callback_data=DocumentCallback(
                        action=DocumentAction.DELETE, document_id=document_id
                    ).pack(),
                ),
            ],
            [
                InlineKeyboardButton(
                    text=t(lang, "button.my_documents"),
                    callback_data=DocumentCallback(action=DocumentAction.LIST).pack(),
                ),
                InlineKeyboardButton(
                    text=t(lang, "button.main_menu"),
                    callback_data=MenuCallback(action=MenuAction.MAIN).pack(),
                ),
            ],
        ]
    )


async def _render_documents_menu(
    callback: CallbackQuery,
    lang: str,
    user: User,
    db: AsyncSession,
    state: FSMContext,
    *,
    notice: str | None = None,
) -> None:
    await state.set_state(DocumentStates.waiting_file)
    await state.update_data(document_id=None)
    docs = await DocumentService(db).list_documents(user)
    max_mb = get_settings().max_document_size_mb
    text = t(lang, "doc.menu", max_mb=max_mb)
    await show_screen(callback, text, _documents_menu_keyboard(lang, docs), notice=notice)


@router.callback_query(MenuCallback.filter(F.action == MenuAction.DOCUMENT))
async def open_documents(
    callback: CallbackQuery, lang: str, user: User, db: AsyncSession, state: FSMContext
) -> None:
    await _render_documents_menu(callback, lang, user, db, state)


@router.callback_query(DocumentCallback.filter(F.action == DocumentAction.LIST))
async def list_documents(
    callback: CallbackQuery, lang: str, user: User, db: AsyncSession, state: FSMContext
) -> None:
    await _render_documents_menu(callback, lang, user, db, state)


@router.callback_query(DocumentCallback.filter(F.action == DocumentAction.SELECT))
async def select_document(
    callback: CallbackQuery,
    callback_data: DocumentCallback,
    lang: str,
    user: User,
    db: AsyncSession,
    state: FSMContext,
) -> None:
    doc = await DocumentService(db).repo.get(user.id, callback_data.document_id)
    if doc is None:
        await _render_documents_menu(callback, lang, user, db, state, notice=t(lang, "doc.not_found"))
        return
    await state.set_state(DocumentStates.asking)
    await state.update_data(document_id=doc.id)
    await show_screen(
        callback,
        t(lang, "doc.ready", name=escape(doc.file_name), chunks=doc.chunk_count),
        _document_actions_keyboard(lang, doc.id),
    )


@router.callback_query(DocumentCallback.filter(F.action == DocumentAction.SUMMARIZE))
async def summarize_document(
    callback: CallbackQuery,
    callback_data: DocumentCallback,
    lang: str,
    user: User,
    db: AsyncSession,
    state: FSMContext,
    ai_registry: ProviderRegistry | None = None,
) -> None:
    service = DocumentService(db, router=AIRouter(db, registry=ai_registry))
    await callback.answer()
    try:
        async with send_typing_loop(callback.bot, callback.from_user.id):
            answer = await service.summarize(user, callback_data.document_id, language=lang)
    except DocumentNotFoundError:
        await _render_documents_menu(callback, lang, user, db, state, notice=t(lang, "doc.not_found"))
        return
    except AIContentBlockedError:
        await callback.bot.send_message(callback.from_user.id, t(lang, "chat.blocked"))
        return
    except AIUnavailableError:
        await callback.bot.send_message(callback.from_user.id, t(lang, "chat.unavailable"))
        return

    if isinstance(callback.message, Message):
        await send_formatted_reply(
            callback.message,
            answer.text,
            reply_markup=_document_actions_keyboard(lang, answer.document.id),
        )


@router.callback_query(DocumentCallback.filter(F.action == DocumentAction.DELETE))
async def delete_document(
    callback: CallbackQuery,
    callback_data: DocumentCallback,
    lang: str,
    user: User,
    db: AsyncSession,
    state: FSMContext,
) -> None:
    deleted = await DocumentService(db).delete_document(user, callback_data.document_id)
    notice = t(lang, "doc.deleted") if deleted else t(lang, "doc.not_found")
    await _render_documents_menu(callback, lang, user, db, state, notice=notice)


@router.message(F.document)
async def handle_document_upload(
    message: Message,
    lang: str,
    user: User,
    db: AsyncSession,
    state: FSMContext,
) -> None:
    tg_doc = message.document
    if tg_doc is None or message.bot is None:
        return
    max_mb = get_settings().max_document_size_mb
    if tg_doc.file_size and tg_doc.file_size > max_mb * 1024 * 1024:
        await message.answer(t(lang, "doc.too_large", max_mb=max_mb))
        return

    buf = io.BytesIO()
    async with send_typing_loop(message.bot, message.chat.id):
        tg_file = await message.bot.get_file(tg_doc.file_id)
        await message.bot.download_file(tg_file.file_path, destination=buf)
        data = buf.getvalue()
        try:
            doc = await DocumentService(db).ingest(user, file_name=tg_doc.file_name or "document", data=data)
        except DocumentValidationError as exc:
            if exc.code == "too_large":
                await message.answer(t(lang, "doc.too_large", max_mb=max_mb))
            elif exc.code == "unsupported_type":
                await message.answer(t(lang, "doc.unsupported"))
            else:
                await message.answer(t(lang, "doc.invalid"))
            return
        except DocumentEmptyError:
            await message.answer(t(lang, "doc.empty"))
            return

    await state.set_state(DocumentStates.asking)
    await state.update_data(document_id=doc.id)
    await message.answer(
        t(lang, "doc.ready", name=escape(doc.file_name), chunks=doc.chunk_count),
        reply_markup=_document_actions_keyboard(lang, doc.id),
    )


@router.message(DocumentStates.asking, F.text & ~F.text.startswith("/"))
async def handle_document_question(
    message: Message,
    lang: str,
    user: User,
    db: AsyncSession,
    state: FSMContext,
    ai_registry: ProviderRegistry | None = None,
) -> None:
    data = await state.get_data()
    doc_id = data.get("document_id")
    if not isinstance(doc_id, int):
        await state.set_state(DocumentStates.waiting_file)
        await message.answer(t(lang, "doc.not_found"))
        return

    service = DocumentService(db, router=AIRouter(db, registry=ai_registry))
    try:
        async with send_typing_loop(message.bot, message.chat.id):
            answer = await service.ask(user, doc_id, message.text or "")
    except DocumentNotFoundError:
        await state.set_state(DocumentStates.waiting_file)
        await message.answer(t(lang, "doc.not_found"))
        return
    except DocumentValidationError:
        await message.answer(t(lang, "chat.too_long", limit=4000))
        return
    except AIContentBlockedError:
        await message.answer(t(lang, "chat.blocked"))
        return
    except AIUnavailableError:
        await message.answer(t(lang, "chat.unavailable"))
        return

    await send_formatted_reply(
        message,
        answer.text,
        reply_markup=_document_actions_keyboard(lang, answer.document.id),
    )
