"""Image generation service: validates prompt, calls AI Router, records ImageGeneration."""

from __future__ import annotations

from dataclasses import dataclass

from sqlalchemy.ext.asyncio import AsyncSession

from app.models import AIModel, User
from app.models.enums import ModelType
from app.repositories.ai import AIRepository
from app.repositories.media import ImageRepository
from app.services.ai.router import AIContentBlockedError, AIRouter, AIUnavailableError

MAX_IMAGE_PROMPT_CHARS = 2000


class ImageInputError(ValueError):
    """The user's image prompt is invalid."""


class ImagePromptTooLongError(ImageInputError):
    def __init__(self, max_chars: int = MAX_IMAGE_PROMPT_CHARS) -> None:
        super().__init__(f"Prompt exceeds {max_chars} characters")
        self.max_chars = max_chars


@dataclass(slots=True)
class GeneratedImage:
    record_id: int
    data: bytes
    mime_type: str
    model: AIModel
    revised_prompt: str | None
    used_fallback: bool


class ImageService:
    def __init__(self, db: AsyncSession, router: AIRouter | None = None) -> None:
        self.db = db
        self.router = router or AIRouter(db)
        self.images = ImageRepository(db)
        self.ai_repo = AIRepository(db)

    async def has_available_model(self) -> bool:
        return bool(await self.ai_repo.list_usable_models(ModelType.IMAGE))

    async def generate(self, user: User, prompt: str) -> GeneratedImage:
        cleaned = prompt.strip()
        if not cleaned:
            raise ImageInputError("Prompt cannot be empty")
        if len(cleaned) > MAX_IMAGE_PROMPT_CHARS:
            raise ImagePromptTooLongError(MAX_IMAGE_PROMPT_CHARS)

        record = await self.images.create(user.id, cleaned)
        try:
            result = await self.router.generate_image(cleaned, user_id=user.id)
        except (AIContentBlockedError, AIUnavailableError) as exc:
            await self.images.mark_failed(record, str(exc))
            raise

        await self.images.mark_completed(
            record,
            provider_id=result.model.provider_id,
            model_id=result.model.id,
        )
        return GeneratedImage(
            record_id=record.id,
            data=result.data,
            mime_type=result.mime_type,
            model=result.model,
            revised_prompt=result.revised_prompt,
            used_fallback=result.used_fallback,
        )

    async def record_telegram_file_id(self, user_id: int, record_id: int, file_id: str) -> None:
        await self.images.set_telegram_file_id(user_id, record_id, file_id)
