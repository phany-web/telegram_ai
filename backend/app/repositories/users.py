"""Database access for Telegram users."""

from __future__ import annotations

from dataclasses import dataclass

from sqlalchemy import delete, func, literal_column, select, update
from sqlalchemy.dialects.postgresql import insert
from sqlalchemy.ext.asyncio import AsyncSession

from app.models import Conversation, Document, ImageGeneration, Message, UsageLog, User, UserSettings
from app.models.enums import ResponseStyle


@dataclass(slots=True)
class TelegramProfile:
    """The parts of a Telegram user we store."""

    telegram_id: int
    username: str | None
    first_name: str | None
    last_name: str | None
    language: str


@dataclass(slots=True)
class UserProfileStats:
    conversations: int
    messages: int
    documents: int
    images: int
    total_requests: int


@dataclass(slots=True)
class DeletedUserData:
    conversations: int
    documents: int
    images: int


class UserRepository:
    def __init__(self, session: AsyncSession) -> None:
        self.session = session

    async def get_by_telegram_id(self, telegram_id: int) -> User | None:
        return await self.session.scalar(select(User).where(User.telegram_id == telegram_id))

    async def upsert_from_telegram(self, profile: TelegramProfile) -> tuple[User, bool]:
        """Create the user, or refresh their Telegram name fields and last activity.

        One atomic INSERT … ON CONFLICT statement, so two updates arriving at the same time
        for a brand-new user cannot create duplicates. Language and status are only set on
        insert: later updates never overwrite the user's own language choice or a ban.

        Returns (user, created).
        """
        now = func.now()
        stmt = (
            insert(User)
            .values(
                telegram_id=profile.telegram_id,
                username=profile.username,
                first_name=profile.first_name,
                last_name=profile.last_name,
                language=profile.language,
                last_active_at=now,
            )
            .on_conflict_do_update(
                index_elements=[User.telegram_id],
                set_={
                    "username": profile.username,
                    "first_name": profile.first_name,
                    "last_name": profile.last_name,
                    "last_active_at": now,
                    "updated_at": now,
                },
            )
            # In PostgreSQL, xmax = 0 means the row was inserted rather than updated.
            .returning(User, literal_column("(xmax = 0)").label("created"))
        )
        row = (await self.session.execute(stmt, execution_options={"populate_existing": True})).one()
        user, created = row[0], bool(row[1])

        if created:
            await self.session.execute(
                insert(UserSettings)
                .values(user_id=user.id, language=profile.language)
                .on_conflict_do_nothing(index_elements=[UserSettings.user_id])
            )
        return user, created

    async def set_language(self, user: User, language: str) -> None:
        user.language = language
        await self.session.execute(
            update(UserSettings).where(UserSettings.user_id == user.id).values(language=language)
        )
        await self.session.flush()

    async def get_settings(self, user_id: int) -> UserSettings:
        settings = await self.session.scalar(select(UserSettings).where(UserSettings.user_id == user_id))
        if settings is None:
            settings = UserSettings(user_id=user_id)
            self.session.add(settings)
            await self.session.flush()
        return settings

    async def set_response_style(self, user_id: int, style: ResponseStyle) -> UserSettings:
        settings = await self.get_settings(user_id)
        settings.response_style = style
        await self.session.flush()
        return settings

    async def set_save_history(self, user_id: int, save_history: bool) -> UserSettings:
        settings = await self.get_settings(user_id)
        settings.save_history = save_history
        await self.session.flush()
        return settings

    async def set_context_messages(self, user_id: int, count: int) -> UserSettings:
        settings = await self.get_settings(user_id)
        settings.context_messages = count
        await self.session.flush()
        return settings

    async def get_profile_stats(self, user_id: int) -> UserProfileStats:
        conversations = (
            await self.session.scalar(
                select(func.count()).select_from(Conversation).where(Conversation.user_id == user_id)
            )
            or 0
        )
        messages = (
            await self.session.scalar(
                select(func.count(Message.id))
                .join(Conversation, Message.conversation_id == Conversation.id)
                .where(Conversation.user_id == user_id)
            )
            or 0
        )
        documents = (
            await self.session.scalar(
                select(func.count()).select_from(Document).where(Document.user_id == user_id)
            )
            or 0
        )
        images = (
            await self.session.scalar(
                select(func.count()).select_from(ImageGeneration).where(ImageGeneration.user_id == user_id)
            )
            or 0
        )
        total_requests = (
            await self.session.scalar(
                select(func.count()).select_from(UsageLog).where(UsageLog.user_id == user_id)
            )
            or 0
        )
        return UserProfileStats(
            conversations=conversations,
            messages=messages,
            documents=documents,
            images=images,
            total_requests=total_requests,
        )

    async def delete_user_data(self, user_id: int) -> DeletedUserData:
        """Delete all conversations, messages, documents, chunks, and images owned by `user_id`."""
        conv_res = await self.session.execute(delete(Conversation).where(Conversation.user_id == user_id))
        doc_res = await self.session.execute(delete(Document).where(Document.user_id == user_id))
        img_res = await self.session.execute(
            delete(ImageGeneration).where(ImageGeneration.user_id == user_id)
        )
        await self.session.flush()
        return DeletedUserData(
            conversations=int(conv_res.rowcount or 0),
            documents=int(doc_res.rowcount or 0),
            images=int(img_res.rowcount or 0),
        )
