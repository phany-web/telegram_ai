"""AI chat service: validates input, manages conversation context, calls AI Router, persists messages."""

from __future__ import annotations

import re
from dataclasses import dataclass

from sqlalchemy import select
from sqlalchemy.ext.asyncio import AsyncSession

from app.core.config import get_settings
from app.models import AIModel, User, UserSettings
from app.models.enums import ConversationType, MessageRole, RequestType, ResponseStyle
from app.repositories.conversations import ConversationRepository
from app.services.ai.router import AIRouter
from app.services.ai.types import ChatMessage

DEFAULT_CONVERSATION_TITLE = "New conversation"
MAX_CONTEXT_MESSAGES = 50

_STYLE_INSTRUCTIONS: dict[ResponseStyle, str] = {
    ResponseStyle.BALANCED: "Provide clear, helpful, well-balanced answers.",
    ResponseStyle.CONCISE: "Keep your answers brief, direct, and to the point.",
    ResponseStyle.DETAILED: "Provide thorough, well-structured explanations with helpful examples.",
}


class ChatInputError(ValueError):
    """The user's message cannot be sent to the AI."""


class ChatInputTooLongError(ChatInputError):
    """The user's message exceeds the maximum allowed character length."""

    def __init__(self, max_chars: int) -> None:
        super().__init__(f"Message exceeds {max_chars} characters")
        self.max_chars = max_chars


@dataclass(slots=True)
class ChatReply:
    text: str
    conversation_id: int | None
    conversation_title: str | None
    model: AIModel
    input_tokens: int
    output_tokens: int
    used_fallback: bool
    saved: bool


def build_system_prompt(style: ResponseStyle) -> str:
    return (
        "You are a helpful AI assistant inside Telegram. "
        "Always reply in the same language the user writes in. "
        f"{_STYLE_INSTRUCTIONS.get(style, _STYLE_INSTRUCTIONS[ResponseStyle.BALANCED])}"
    )


def make_conversation_title(text: str, max_len: int = 80) -> str:
    """Derive a clean single-line title from the user's first message."""
    collapsed = re.sub(r"\s+", " ", text).strip()
    if not collapsed:
        return DEFAULT_CONVERSATION_TITLE
    if len(collapsed) <= max_len:
        return collapsed
    return collapsed[: max_len - 1].rstrip() + "…"


class ChatService:
    def __init__(self, db: AsyncSession, router: AIRouter | None = None) -> None:
        self.db = db
        self.router = router or AIRouter(db)
        self.conversations = ConversationRepository(db)

    async def send_message(
        self,
        user: User,
        text: str,
        *,
        conversation_id: int | None = None,
        model_id: int | None = None,
    ) -> ChatReply:
        cleaned = text.strip()
        if not cleaned:
            raise ChatInputError("Message cannot be empty")
        max_chars = get_settings().max_chat_input_chars
        if len(cleaned) > max_chars:
            raise ChatInputTooLongError(max_chars)

        user_settings = await self.db.scalar(select(UserSettings).where(UserSettings.user_id == user.id))
        save_history = user_settings.save_history if user_settings is not None else True
        style = user_settings.response_style if user_settings is not None else ResponseStyle.BALANCED
        context_limit = user_settings.context_messages if user_settings is not None else 20
        context_limit = max(1, min(context_limit, MAX_CONTEXT_MESSAGES))

        # Always scope conversation lookup to `user.id` so another user's id is ignored.
        conv = await self.conversations.get(user.id, conversation_id) if conversation_id is not None else None

        messages: list[ChatMessage] = []
        if conv is not None:
            recent = await self.conversations.get_recent_messages(user.id, conv.id, limit=context_limit)
            for msg in recent:
                if msg.role in (MessageRole.USER, MessageRole.ASSISTANT):
                    messages.append(ChatMessage(role=msg.role.value, content=msg.content))
        messages.append(ChatMessage(role="user", content=cleaned))

        requested_model_id = model_id if model_id is not None else (conv.model_id if conv else None)

        result = await self.router.generate_text(
            messages,
            request_type=RequestType.CHAT,
            user_id=user.id,
            model_id=requested_model_id,
            system_prompt=build_system_prompt(style),
        )

        if save_history:
            if conv is None:
                # Don't pin a temporary fallback model as the conversation's permanent model.
                conv_model_id = (
                    requested_model_id if result.used_fallback else (requested_model_id or result.model.id)
                )
                conv = await self.conversations.create(
                    user.id,
                    title=make_conversation_title(cleaned),
                    model_id=conv_model_id,
                    conversation_type=ConversationType.CHAT,
                )
            elif conv.title == DEFAULT_CONVERSATION_TITLE:
                conv.title = make_conversation_title(cleaned)

            await self.conversations.add_message(conv, role=MessageRole.USER, content=cleaned)
            await self.conversations.add_message(
                conv,
                role=MessageRole.ASSISTANT,
                content=result.text,
                model_id=result.model.id,
                input_tokens=result.input_tokens,
                output_tokens=result.output_tokens,
            )

        return ChatReply(
            text=result.text,
            conversation_id=conv.id if (save_history and conv is not None) else None,
            conversation_title=conv.title if (save_history and conv is not None) else None,
            model=result.model,
            input_tokens=result.input_tokens,
            output_tokens=result.output_tokens,
            used_fallback=result.used_fallback,
            saved=save_history,
        )
