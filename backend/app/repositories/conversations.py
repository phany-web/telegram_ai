"""Database access for conversations and messages.

Every query takes `user_id` and filters by `Conversation.user_id == user_id` so one user
can never read, continue, modify, or delete another user's conversations or messages.
"""

from __future__ import annotations

from dataclasses import dataclass

from sqlalchemy import delete, func, select
from sqlalchemy.ext.asyncio import AsyncSession
from sqlalchemy.orm import selectinload

from app.models import Conversation, Message
from app.models.enums import ConversationType, MessageRole


@dataclass(slots=True)
class ConversationSummary:
    conversation: Conversation
    message_count: int


class ConversationRepository:
    def __init__(self, session: AsyncSession) -> None:
        self.session = session

    async def create(
        self,
        user_id: int,
        *,
        title: str = "New conversation",
        model_id: int | None = None,
        conversation_type: ConversationType = ConversationType.CHAT,
    ) -> Conversation:
        conv = Conversation(
            user_id=user_id,
            title=title[:200],
            model_id=model_id,
            conversation_type=conversation_type,
        )
        self.session.add(conv)
        await self.session.flush()
        return conv

    async def get(self, user_id: int, conversation_id: int) -> Conversation | None:
        return await self.session.scalar(
            select(Conversation)
            .options(selectinload(Conversation.model))
            .where(Conversation.id == conversation_id, Conversation.user_id == user_id)
        )

    async def get_latest(
        self, user_id: int, *, conversation_type: ConversationType = ConversationType.CHAT
    ) -> Conversation | None:
        return await self.session.scalar(
            select(Conversation)
            .options(selectinload(Conversation.model))
            .where(
                Conversation.user_id == user_id,
                Conversation.conversation_type == conversation_type,
            )
            .order_by(Conversation.updated_at.desc(), Conversation.id.desc())
            .limit(1)
        )

    async def list_for_user(
        self, user_id: int, *, limit: int = 5, offset: int = 0
    ) -> tuple[list[ConversationSummary], int]:
        total = (
            await self.session.scalar(
                select(func.count()).select_from(Conversation).where(Conversation.user_id == user_id)
            )
            or 0
        )
        if total == 0:
            return [], 0

        msg_counts = (
            select(Message.conversation_id, func.count(Message.id).label("cnt"))
            .group_by(Message.conversation_id)
            .subquery()
        )
        stmt = (
            select(Conversation, func.coalesce(msg_counts.c.cnt, 0))
            .outerjoin(msg_counts, Conversation.id == msg_counts.c.conversation_id)
            .options(selectinload(Conversation.model))
            .where(Conversation.user_id == user_id)
            .order_by(Conversation.updated_at.desc(), Conversation.id.desc())
            .offset(offset)
            .limit(limit)
        )
        rows = (await self.session.execute(stmt)).all()
        return [ConversationSummary(conversation=row[0], message_count=int(row[1])) for row in rows], total

    async def update_title(self, user_id: int, conversation_id: int, title: str) -> Conversation | None:
        conv = await self.get(user_id, conversation_id)
        if conv is None:
            return None
        conv.title = title.strip()[:200] or "New conversation"
        await self.session.flush()
        return conv

    async def set_model(
        self, user_id: int, conversation_id: int, model_id: int | None
    ) -> Conversation | None:
        conv = await self.get(user_id, conversation_id)
        if conv is None:
            return None
        conv.model_id = model_id
        await self.session.flush()
        return conv

    async def delete(self, user_id: int, conversation_id: int) -> bool:
        result = await self.session.execute(
            delete(Conversation).where(Conversation.id == conversation_id, Conversation.user_id == user_id)
        )
        await self.session.flush()
        return bool(result.rowcount)

    async def add_message(
        self,
        conversation: Conversation,
        *,
        role: MessageRole,
        content: str,
        model_id: int | None = None,
        input_tokens: int | None = None,
        output_tokens: int | None = None,
    ) -> Message:
        msg = Message(
            conversation_id=conversation.id,
            role=role,
            content=content,
            model_id=model_id,
            input_tokens=input_tokens,
            output_tokens=output_tokens,
        )
        self.session.add(msg)
        conversation.updated_at = func.now()
        await self.session.flush()
        return msg

    async def get_recent_messages(
        self, user_id: int, conversation_id: int, *, limit: int = 20
    ) -> list[Message]:
        """Return the latest `limit` messages of the user's conversation in chronological order."""
        if limit <= 0:
            return []
        stmt = (
            select(Message)
            .join(Conversation, Message.conversation_id == Conversation.id)
            .where(Conversation.id == conversation_id, Conversation.user_id == user_id)
            .order_by(Message.id.desc())
            .limit(limit)
        )
        rows = list(await self.session.scalars(stmt))
        rows.reverse()
        return rows

    async def count_messages(self, user_id: int, conversation_id: int) -> int:
        return (
            await self.session.scalar(
                select(func.count(Message.id))
                .join(Conversation, Message.conversation_id == Conversation.id)
                .where(Conversation.id == conversation_id, Conversation.user_id == user_id)
            )
            or 0
        )
