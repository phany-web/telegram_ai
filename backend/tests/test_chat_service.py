"""Integration tests for ConversationRepository and ChatService against real PostgreSQL."""

from __future__ import annotations

import pytest
from sqlalchemy import func, select

from app.models import Conversation, Message, User, UserSettings
from app.models.enums import MessageRole, ResponseStyle
from app.repositories.conversations import ConversationRepository
from app.repositories.users import TelegramProfile, UserRepository
from app.services.ai.router import AIContentBlockedError, AIRouter, AIUnavailableError
from app.services.ai.types import ContentBlockedError, ProviderUnavailableError
from app.services.chat import ChatInputError, ChatInputTooLongError, ChatService, make_conversation_title
from tests.ai_helpers import FakeAdapter, FakeRegistry, make_model, make_provider, ok

pytestmark = pytest.mark.integration


async def _make_user(db, tg_id: int, name: str = "User") -> User:
    user, _ = await UserRepository(db).upsert_from_telegram(
        TelegramProfile(
            telegram_id=tg_id, username=f"u{tg_id}", first_name=name, last_name=None, language="en"
        )
    )
    await db.flush()
    return user


# --- ConversationRepository & user isolation ----------------------------------


async def test_conversation_repository_enforces_user_isolation(db):
    alice = await _make_user(db, 8001, "Alice")
    bob = await _make_user(db, 8002, "Bob")
    repo = ConversationRepository(db)

    conv = await repo.create(alice.id, title="Alice secret")
    await repo.add_message(conv, role=MessageRole.USER, content="Private message")

    assert await repo.get(alice.id, conv.id) is not None
    assert await repo.get(bob.id, conv.id) is None
    assert await repo.update_title(bob.id, conv.id, "Hacked") is None
    assert await repo.set_model(bob.id, conv.id, None) is None
    assert await repo.delete(bob.id, conv.id) is False
    assert await repo.get_recent_messages(bob.id, conv.id, limit=10) == []
    assert await repo.count_messages(bob.id, conv.id) == 0

    bob_items, bob_total = await repo.list_for_user(bob.id)
    assert (bob_items, bob_total) == ([], 0)

    assert await repo.delete(alice.id, conv.id) is True
    assert await repo.get(alice.id, conv.id) is None


async def test_conversation_repository_pagination_and_message_counts(db):
    user = await _make_user(db, 8003)
    repo = ConversationRepository(db)

    convs = []
    for i in range(7):
        c = await repo.create(user.id, title=f"Chat {i}")
        for _ in range(i % 3):
            await repo.add_message(c, role=MessageRole.USER, content="hi")
        convs.append(c)

    page1, total = await repo.list_for_user(user.id, limit=5, offset=0)
    page2, total2 = await repo.list_for_user(user.id, limit=5, offset=5)
    assert total == total2 == 7
    assert len(page1) == 5
    assert len(page2) == 2
    assert {s.conversation.id for s in page1}.isdisjoint({s.conversation.id for s in page2})


# --- ChatService --------------------------------------------------------------


async def test_chat_service_creates_conversation_and_keeps_context_window(db):
    user = await _make_user(db, 8010)
    settings = await db.scalar(select(UserSettings).where(UserSettings.user_id == user.id))
    settings.context_messages = 2  # only last 2 messages should be sent as history
    settings.response_style = ResponseStyle.CONCISE
    await db.flush()

    provider = await make_provider(db)
    model = await make_model(db, provider, "flash", default=True)
    adapter = FakeAdapter({"flash": [ok("Answer 1"), ok("Answer 2"), ok("Answer 3")]})
    service = ChatService(db, router=AIRouter(db, registry=FakeRegistry(adapter), retry_delay=0))

    r1 = await service.send_message(user, "First question")
    assert r1.saved is True
    assert r1.conversation_id is not None
    assert r1.conversation_title == "First question"
    assert r1.model.id == model.id
    assert len(adapter.calls[0].messages) == 1
    assert "brief" in (adapter.calls[0].system_prompt or "").lower()

    r2 = await service.send_message(user, "Second question", conversation_id=r1.conversation_id)
    assert r2.conversation_id == r1.conversation_id
    assert [(m.role, m.content) for m in adapter.calls[1].messages] == [
        ("user", "First question"),
        ("assistant", "Answer 1"),
        ("user", "Second question"),
    ]

    # Third turn: context_messages=2 means only turn 2's user+assistant + turn 3's user are sent.
    await service.send_message(user, "Third question", conversation_id=r1.conversation_id)
    assert [(m.role, m.content) for m in adapter.calls[2].messages] == [
        ("user", "Second question"),
        ("assistant", "Answer 2"),
        ("user", "Third question"),
    ]


async def test_chat_service_respects_save_history_false(db):
    user = await _make_user(db, 8011)
    settings = await db.scalar(select(UserSettings).where(UserSettings.user_id == user.id))
    settings.save_history = False
    await db.flush()

    provider = await make_provider(db)
    await make_model(db, provider, "flash", default=True)
    adapter = FakeAdapter({"flash": [ok("Ephemeral answer")]})
    service = ChatService(db, router=AIRouter(db, registry=FakeRegistry(adapter), retry_delay=0))

    reply = await service.send_message(user, "Do not save this")
    assert reply.saved is False
    assert reply.conversation_id is None
    assert (
        await db.scalar(select(func.count()).select_from(Conversation).where(Conversation.user_id == user.id))
        == 0
    )


async def test_chat_service_ignores_other_users_conversation_id(db):
    alice = await _make_user(db, 8012)
    bob = await _make_user(db, 8013)
    alice_conv = await ConversationRepository(db).create(alice.id, title="Alice chat")
    await ConversationRepository(db).add_message(alice_conv, role=MessageRole.USER, content="Alice secret")

    provider = await make_provider(db)
    await make_model(db, provider, "flash", default=True)
    adapter = FakeAdapter({"flash": [ok("Bob reply")]})
    service = ChatService(db, router=AIRouter(db, registry=FakeRegistry(adapter), retry_delay=0))

    reply = await service.send_message(bob, "Hello", conversation_id=alice_conv.id)
    assert reply.conversation_id != alice_conv.id
    # Alice's message was never included in Bob's AI prompt.
    assert [m.content for m in adapter.calls[0].messages] == ["Hello"]


async def test_chat_service_validates_input_and_does_not_save_on_ai_failure(db, monkeypatch):
    user = await _make_user(db, 8014)
    provider = await make_provider(db)
    await make_model(db, provider, "flash", default=True)
    adapter = FakeAdapter(
        {
            "flash": [
                ProviderUnavailableError("down"),
                ProviderUnavailableError("down"),
                ContentBlockedError("blocked"),
            ]
        }
    )
    service = ChatService(db, router=AIRouter(db, registry=FakeRegistry(adapter), retry_delay=0))

    with pytest.raises(ChatInputError):
        await service.send_message(user, "   ")

    with pytest.raises(ChatInputTooLongError):
        await service.send_message(user, "a" * 9000)

    with pytest.raises(AIUnavailableError):
        await service.send_message(user, "Hello")

    with pytest.raises(AIContentBlockedError):
        await service.send_message(user, "Blocked prompt")

    # Failed AI calls must not leave orphaned conversations or unanswered messages behind.
    assert (
        await db.scalar(select(func.count()).select_from(Conversation).where(Conversation.user_id == user.id))
        == 0
    )
    assert await db.scalar(select(func.count()).select_from(Message)) == 0


def test_make_conversation_title():
    assert make_conversation_title("  Hello\n\nworld  ") == "Hello world"
    assert make_conversation_title("   ") == "New conversation"
    long_title = make_conversation_title("word " * 30, max_len=30)
    assert len(long_title) <= 30 and long_title.endswith("…")
