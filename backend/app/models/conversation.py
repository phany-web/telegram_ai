"""Conversations and their messages.

Every query on these tables must filter by `user_id` (directly or via the conversation)
so one user's messages can never be read by another user.
"""

from __future__ import annotations

from typing import TYPE_CHECKING

from sqlalchemy import ForeignKey, Index, Integer, String, Text
from sqlalchemy.orm import Mapped, mapped_column, relationship

from app.database.base import Base, CreatedAtMixin, IdMixin, TimestampMixin
from app.models.enums import ConversationType, MessageRole, db_enum

if TYPE_CHECKING:
    from app.models.ai import AIModel
    from app.models.user import User


class Conversation(IdMixin, TimestampMixin, Base):
    __tablename__ = "conversations"
    __table_args__ = (Index("ix_conversations_user_id_updated_at", "user_id", "updated_at"),)

    user_id: Mapped[int] = mapped_column(ForeignKey("users.id", ondelete="CASCADE"))
    title: Mapped[str] = mapped_column(String(200), default="New conversation")
    model_id: Mapped[int | None] = mapped_column(ForeignKey("ai_models.id", ondelete="SET NULL"), index=True)
    conversation_type: Mapped[ConversationType] = mapped_column(
        db_enum(ConversationType, "conversation_type"),
        default=ConversationType.CHAT,
        server_default=ConversationType.CHAT.value,
    )

    user: Mapped[User] = relationship(back_populates="conversations")
    model: Mapped[AIModel | None] = relationship()
    messages: Mapped[list[Message]] = relationship(
        back_populates="conversation",
        cascade="all, delete-orphan",
        passive_deletes=True,
        order_by="Message.id",
    )


class Message(IdMixin, CreatedAtMixin, Base):
    __tablename__ = "messages"
    __table_args__ = (Index("ix_messages_conversation_id_created_at", "conversation_id", "created_at"),)

    conversation_id: Mapped[int] = mapped_column(ForeignKey("conversations.id", ondelete="CASCADE"))
    role: Mapped[MessageRole] = mapped_column(db_enum(MessageRole, "message_role"))
    content: Mapped[str] = mapped_column(Text)
    # Which model produced an assistant message.
    model_id: Mapped[int | None] = mapped_column(ForeignKey("ai_models.id", ondelete="SET NULL"))
    input_tokens: Mapped[int | None] = mapped_column(Integer)
    output_tokens: Mapped[int | None] = mapped_column(Integer)

    conversation: Mapped[Conversation] = relationship(back_populates="messages")
