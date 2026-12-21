"""Academic English specialized studio service (Essay, Grammar, Paraphrase, IELTS, Vocab, Citation)."""

from __future__ import annotations

from dataclasses import dataclass

from sqlalchemy.ext.asyncio import AsyncSession

from app.core.config import get_settings
from app.models import AIModel, User
from app.models.enums import MessageRole, RequestType
from app.services.academic.knowledge_base import AcademicKnowledgeBase, get_knowledge_base
from app.services.academic.prompts import AcademicMode, build_academic_mode_prompt
from app.services.ai.router import AIRouter
from app.services.ai.types import ChatMessage


class AcademicInputError(ValueError):
    """The user's input is empty or exceeds the maximum length."""

    def __init__(self, message: str, *, max_chars: int | None = None) -> None:
        super().__init__(message)
        self.max_chars = max_chars


@dataclass(slots=True)
class AcademicReply:
    text: str
    model: AIModel
    used_fallback: bool
    mode: AcademicMode


class AcademicService:
    def __init__(
        self,
        db: AsyncSession,
        router: AIRouter | None = None,
        knowledge_base: AcademicKnowledgeBase | None = None,
    ) -> None:
        self.db = db
        self.router = router or AIRouter(db)
        self.kb = knowledge_base or get_knowledge_base()

    async def assist(
        self,
        user: User,
        text: str,
        *,
        mode: AcademicMode = AcademicMode.ESSAY,
    ) -> AcademicReply:
        cleaned = text.strip()
        if not cleaned:
            raise AcademicInputError("Input cannot be empty")
        max_chars = get_settings().max_chat_input_chars
        if len(cleaned) > max_chars:
            raise AcademicInputError(f"Input exceeds {max_chars} characters", max_chars=max_chars)

        kb_query = f"{mode.value} {cleaned[:500]}"
        kb_context = self.kb.format_context(kb_query, top_k=3)
        system_prompt = build_academic_mode_prompt(mode, knowledge_context=kb_context)

        result = await self.router.generate_text(
            [ChatMessage(role=MessageRole.USER, content=cleaned)],
            request_type=RequestType.CHAT,
            user_id=user.id,
            system_prompt=system_prompt,
        )
        return AcademicReply(
            text=result.text,
            model=result.model,
            used_fallback=result.used_fallback,
            mode=mode,
        )
