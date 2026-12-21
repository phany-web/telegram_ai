"""Voice assistant service: audio -> transcription -> AI answer -> optional TTS."""

from __future__ import annotations

import logging
from dataclasses import dataclass

from sqlalchemy.ext.asyncio import AsyncSession

from app.core.config import get_settings
from app.models import AIModel, User
from app.models.enums import MessageRole, ModelType, RequestType
from app.repositories.ai import AIRepository
from app.services.ai.router import AIRouter, AIUnavailableError
from app.services.ai.types import ChatMessage

logger = logging.getLogger(__name__)

MAX_TTS_CHARS = 4000


class VoiceInputError(ValueError):
    """The audio file is empty or exceeds the size limit."""


@dataclass(slots=True)
class VoiceReply:
    transcript: str
    answer_text: str
    answer_model: AIModel
    audio_bytes: bytes | None = None
    audio_mime_type: str | None = None
    audio_filename: str | None = None


class VoiceService:
    def __init__(self, db: AsyncSession, router: AIRouter | None = None) -> None:
        self.db = db
        self.router = router or AIRouter(db)
        self.ai_repo = AIRepository(db)

    async def has_transcription_model(self) -> bool:
        return bool(await self.ai_repo.list_usable_models(ModelType.TRANSCRIPTION))

    async def has_tts_model(self) -> bool:
        return bool(await self.ai_repo.list_usable_models(ModelType.TTS))

    async def process_voice(
        self,
        user: User,
        audio_bytes: bytes,
        *,
        mime_type: str = "audio/ogg",
        filename: str = "voice.ogg",
        language: str | None = None,
        with_tts: bool = False,
    ) -> VoiceReply:
        max_bytes = get_settings().max_document_size_mb * 1024 * 1024
        if not audio_bytes:
            raise VoiceInputError("Audio is empty")
        if len(audio_bytes) > max_bytes:
            raise VoiceInputError("Audio file is too large")

        transcription = await self.router.transcribe_audio(
            audio_bytes,
            mime_type=mime_type,
            filename=filename,
            language=language,
            user_id=user.id,
        )

        system_prompt = (
            "You are a helpful voice assistant inside Telegram. Reply naturally and concisely "
            "in the same language the user spoke."
        )
        answer = await self.router.generate_text(
            [ChatMessage(role=MessageRole.USER, content=transcription.text)],
            request_type=RequestType.CHAT,
            user_id=user.id,
            system_prompt=system_prompt,
        )

        tts_bytes = tts_mime = tts_name = None
        if with_tts and await self.has_tts_model():
            try:
                tts = await self.router.text_to_speech(answer.text[:MAX_TTS_CHARS], user_id=user.id)
                tts_bytes = tts.audio_bytes
                tts_mime = tts.mime_type
                tts_name = tts.filename
            except AIUnavailableError:
                logger.warning("Optional TTS failed for user=%s; returning text reply only", user.id)

        return VoiceReply(
            transcript=transcription.text,
            answer_text=answer.text,
            answer_model=answer.model,
            audio_bytes=tts_bytes,
            audio_mime_type=tts_mime,
            audio_filename=tts_name,
        )
