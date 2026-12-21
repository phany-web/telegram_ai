"""🎙 Voice Assistant: voice/audio message -> transcription -> AI answer -> optional TTS."""

from __future__ import annotations

import io
from html import escape

from aiogram import F, Router
from aiogram.enums import ChatAction
from aiogram.fsm.context import FSMContext
from aiogram.types import (
    BufferedInputFile,
    CallbackQuery,
    InlineKeyboardButton,
    InlineKeyboardMarkup,
    Message,
)
from sqlalchemy.ext.asyncio import AsyncSession

from app.bot.callbacks import MenuAction, MenuCallback, VoiceCallback
from app.bot.handlers.common import send_formatted_reply, send_typing_loop, show_screen
from app.bot.i18n import t
from app.bot.keyboards.menus import back_to_menu_keyboard
from app.bot.states import VoiceStates
from app.models import User
from app.services.ai.registry import ProviderRegistry
from app.services.ai.router import AIContentBlockedError, AIRouter, AIUnavailableError
from app.services.voice.service import VoiceInputError, VoiceService

router = Router(name="voice")


def _voice_keyboard(lang: str, *, has_tts: bool, tts_enabled: bool) -> InlineKeyboardMarkup:
    rows: list[list[InlineKeyboardButton]] = []
    if has_tts:
        key = "voice.tts_on" if tts_enabled else "voice.tts_off"
        rows.append(
            [
                InlineKeyboardButton(
                    text=t(lang, key),
                    callback_data=VoiceCallback(action="toggle_tts").pack(),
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


@router.callback_query(MenuCallback.filter(F.action == MenuAction.VOICE))
async def open_voice(callback: CallbackQuery, lang: str, db: AsyncSession, state: FSMContext) -> None:
    service = VoiceService(db)
    if not await service.has_transcription_model():
        await show_screen(callback, t(lang, "voice.no_model"), back_to_menu_keyboard(lang))
        return
    has_tts = await service.has_tts_model()
    data = await state.get_data()
    tts_enabled = bool(data.get("voice_tts", False)) and has_tts
    await state.set_state(VoiceStates.waiting_audio)
    await state.update_data(voice_tts=tts_enabled)
    await show_screen(
        callback,
        t(lang, "voice.ready"),
        _voice_keyboard(lang, has_tts=has_tts, tts_enabled=tts_enabled),
    )


@router.callback_query(VoiceCallback.filter(F.action == "toggle_tts"))
async def toggle_voice_tts(callback: CallbackQuery, lang: str, db: AsyncSession, state: FSMContext) -> None:
    service = VoiceService(db)
    has_tts = await service.has_tts_model()
    data = await state.get_data()
    tts_enabled = (not bool(data.get("voice_tts", False))) if has_tts else False
    await state.update_data(voice_tts=tts_enabled)
    await show_screen(
        callback,
        t(lang, "voice.ready"),
        _voice_keyboard(lang, has_tts=has_tts, tts_enabled=tts_enabled),
    )


@router.message(F.voice | F.audio)
async def handle_voice_message(
    message: Message,
    lang: str,
    user: User,
    db: AsyncSession,
    state: FSMContext,
    ai_registry: ProviderRegistry | None = None,
) -> None:
    if message.bot is None:
        return
    media = message.voice or message.audio
    if media is None:
        return

    service = VoiceService(db, router=AIRouter(db, registry=ai_registry))
    if not await service.has_transcription_model():
        await message.answer(t(lang, "voice.no_model"), reply_markup=back_to_menu_keyboard(lang))
        return

    data = await state.get_data()
    with_tts = bool(data.get("voice_tts", False))
    mime_type = getattr(media, "mime_type", None) or "audio/ogg"
    filename = getattr(media, "file_name", None) or "voice.ogg"

    buf = io.BytesIO()
    try:
        async with send_typing_loop(message.bot, message.chat.id, action=ChatAction.TYPING):
            tg_file = await message.bot.get_file(media.file_id)
            await message.bot.download_file(tg_file.file_path, destination=buf)
            reply = await service.process_voice(
                user,
                buf.getvalue(),
                mime_type=mime_type,
                filename=filename,
                with_tts=with_tts,
            )
    except VoiceInputError:
        await message.answer(t(lang, "voice.invalid"))
        return
    except AIContentBlockedError:
        await message.answer(t(lang, "chat.blocked"))
        return
    except AIUnavailableError:
        await message.answer(t(lang, "chat.unavailable"))
        return

    has_tts = await service.has_tts_model()
    combined_md = f"🎙 **{t(lang, 'voice.transcript_label')}:** {reply.transcript}\n\n{reply.answer_text}"
    await send_formatted_reply(
        message,
        combined_md,
        reply_markup=_voice_keyboard(lang, has_tts=has_tts, tts_enabled=with_tts),
    )
    if reply.audio_bytes:
        audio_file = BufferedInputFile(reply.audio_bytes, filename=reply.audio_filename or "reply.mp3")
        await message.answer_audio(
            audio=audio_file,
            caption=t(lang, "voice.audio_caption", model=escape(reply.answer_model.display_name)),
        )
