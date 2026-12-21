"""Translation and Coding Assistant services built on top of the AI Router."""

from __future__ import annotations

from dataclasses import dataclass

from sqlalchemy.ext.asyncio import AsyncSession

from app.core.config import get_settings
from app.models import AIModel, User
from app.models.enums import MessageRole, RequestType
from app.services.ai.router import AIRouter
from app.services.ai.types import ChatMessage

TRANSLATION_TARGETS: dict[str, str] = {
    "auto": "Auto (Khmer ↔ English)",
    "km": "Khmer",
    "en": "English",
    "fr": "French",
    "ja": "Japanese",
    "zh": "Chinese",
    "ko": "Korean",
    "th": "Thai",
}

_CODING_PROMPTS: dict[str, str] = {
    "write": (
        "You are an expert software engineer. Write clean, idiomatic, well-structured code "
        "in fenced Markdown code blocks with brief, clear explanations. Reply in the user's language."
    ),
    "explain": (
        "You are an expert software engineer. Explain the provided code or concept clearly, "
        "step by step, highlighting key logic and edge cases. Reply in the user's language."
    ),
    "debug": (
        "You are an expert debugger. Identify the root cause of the bug or error, explain why it "
        "happens, and provide a clean corrected version in a fenced code block. Reply in the user's language."
    ),
    "review": (
        "You are a senior code reviewer. Review the code for bugs, security issues, edge cases, "
        "and readability, and suggest concrete improvements. Reply in the user's language."
    ),
}


class ToolInputError(ValueError):
    """The input text is empty or exceeds the allowed length."""

    def __init__(self, message: str, *, max_chars: int | None = None) -> None:
        super().__init__(message)
        self.max_chars = max_chars


@dataclass(slots=True)
class ToolReply:
    text: str
    model: AIModel
    used_fallback: bool


def _validate_text(text: str) -> str:
    cleaned = text.strip()
    if not cleaned:
        raise ToolInputError("Input cannot be empty")
    max_chars = get_settings().max_chat_input_chars
    if len(cleaned) > max_chars:
        raise ToolInputError(f"Input exceeds {max_chars} characters", max_chars=max_chars)
    return cleaned


class TranslationService:
    def __init__(self, db: AsyncSession, router: AIRouter | None = None) -> None:
        self.db = db
        self.router = router or AIRouter(db)

    async def translate(self, user: User, text: str, *, target: str = "auto") -> ToolReply:
        cleaned = _validate_text(text)
        if target not in TRANSLATION_TARGETS:
            target = "auto"

        if target == "auto":
            system_prompt = (
                "You are a professional translator. If the input text is in Khmer, translate it into "
                "natural English. Otherwise, translate it into natural Khmer. Return only the translation, "
                "preserving formatting and tone."
            )
        else:
            target_name = TRANSLATION_TARGETS[target]
            system_prompt = (
                f"You are a professional translator. Translate the user's text into natural {target_name}. "
                "Return only the translation, preserving formatting and tone."
            )

        result = await self.router.generate_text(
            [ChatMessage(role=MessageRole.USER, content=cleaned)],
            request_type=RequestType.TRANSLATION,
            user_id=user.id,
            system_prompt=system_prompt,
        )
        return ToolReply(text=result.text, model=result.model, used_fallback=result.used_fallback)


class CodingService:
    def __init__(self, db: AsyncSession, router: AIRouter | None = None) -> None:
        self.db = db
        self.router = router or AIRouter(db)

    async def assist(self, user: User, prompt: str, *, mode: str = "write") -> ToolReply:
        cleaned = _validate_text(prompt)
        system_prompt = _CODING_PROMPTS.get(mode, _CODING_PROMPTS["write"])
        result = await self.router.generate_text(
            [ChatMessage(role=MessageRole.USER, content=cleaned)],
            request_type=RequestType.CODING,
            user_id=user.id,
            system_prompt=system_prompt,
        )
        return ToolReply(text=result.text, model=result.model, used_fallback=result.used_fallback)
