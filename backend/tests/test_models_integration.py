"""Database schema tests against real PostgreSQL, using the Alembic-migrated test database."""

import pytest
from sqlalchemy import select, text
from sqlalchemy.exc import IntegrityError

from app.core.security import decrypt_secret, encrypt_secret, generate_encryption_key
from app.models import (
    AIModel,
    AIProvider,
    Conversation,
    Message,
    UsageLog,
    User,
    UserSettings,
)
from app.models.enums import (
    MessageRole,
    ModelType,
    ProviderStatus,
    ProviderType,
    RequestStatus,
    RequestType,
    UserStatus,
)

pytestmark = pytest.mark.integration


async def _user(db, telegram_id: int = 1001) -> User:
    user = User(telegram_id=telegram_id, username=f"u{telegram_id}", first_name="Test")
    db.add(user)
    await db.flush()
    return user


async def _provider(db) -> AIProvider:
    provider = AIProvider(name="Gemini", provider_type=ProviderType.GEMINI, status=ProviderStatus.ACTIVE)
    db.add(provider)
    await db.flush()
    return provider


async def test_user_defaults(db):
    user = await _user(db)
    await db.refresh(user)
    assert user.status == UserStatus.ACTIVE
    assert user.language == "en"
    assert user.created_at is not None


async def test_telegram_id_is_unique(db):
    await _user(db, 42)
    with pytest.raises(IntegrityError):
        await _user(db, 42)


async def test_invalid_enum_value_rejected_by_check_constraint(db):
    with pytest.raises(IntegrityError):
        await db.execute(text("INSERT INTO users (telegram_id, status) VALUES (7, 'premium')"))


async def test_one_settings_row_per_user(db):
    user = await _user(db)
    db.add(UserSettings(user_id=user.id))
    await db.flush()
    db.add(UserSettings(user_id=user.id))
    with pytest.raises(IntegrityError):
        await db.flush()


async def test_deleting_user_cascades_conversations_and_messages(db):
    user = await _user(db)
    conversation = Conversation(user_id=user.id, title="Hello")
    db.add(conversation)
    await db.flush()
    db.add(Message(conversation_id=conversation.id, role=MessageRole.USER, content="hi"))
    db.add(
        UsageLog(user_id=user.id, request_type=RequestType.CHAT, status=RequestStatus.SUCCESS, input_tokens=5)
    )
    await db.flush()

    await db.execute(text("DELETE FROM users WHERE id = :id"), {"id": user.id})
    db.expunge_all()

    assert (await db.scalars(select(Conversation))).all() == []
    assert (await db.scalars(select(Message))).all() == []
    # Usage statistics survive, detached from the deleted user.
    log = (await db.scalars(select(UsageLog))).one()
    assert log.user_id is None
    assert log.input_tokens == 5


async def test_model_identifier_unique_per_provider(db):
    provider = await _provider(db)
    db.add(
        AIModel(provider_id=provider.id, model_identifier="m-1", display_name="M1", model_type=ModelType.TEXT)
    )
    await db.flush()
    db.add(
        AIModel(
            provider_id=provider.id, model_identifier="m-1", display_name="dup", model_type=ModelType.TEXT
        )
    )
    with pytest.raises(IntegrityError):
        await db.flush()


async def test_only_one_default_model_per_type(db):
    provider = await _provider(db)
    db.add_all(
        [
            AIModel(
                provider_id=provider.id,
                model_identifier="text-a",
                display_name="A",
                model_type=ModelType.TEXT,
                is_default=True,
            ),
            AIModel(
                provider_id=provider.id,
                model_identifier="image-a",
                display_name="I",
                model_type=ModelType.IMAGE,
                is_default=True,
            ),
            AIModel(
                provider_id=provider.id,
                model_identifier="text-b",
                display_name="B",
                model_type=ModelType.TEXT,
                is_default=False,
            ),
        ]
    )
    await db.flush()  # one default text + one default image is fine
    db.add(
        AIModel(
            provider_id=provider.id,
            model_identifier="text-c",
            display_name="C",
            model_type=ModelType.TEXT,
            is_default=True,
        )
    )
    with pytest.raises(IntegrityError):
        await db.flush()


async def test_model_capabilities_default_and_fallback(db):
    provider = await _provider(db)
    primary = AIModel(
        provider_id=provider.id, model_identifier="p", display_name="P", model_type=ModelType.TEXT
    )
    backup = AIModel(
        provider_id=provider.id,
        model_identifier="b",
        display_name="B",
        model_type=ModelType.TEXT,
        capabilities=["streaming"],
    )
    db.add_all([primary, backup])
    await db.flush()
    primary.fallback_model_id = backup.id
    await db.flush()
    await db.refresh(primary)
    assert primary.capabilities == []
    assert primary.fallback_model_id == backup.id


async def test_provider_api_key_stored_encrypted(db):
    key = generate_encryption_key()
    provider = AIProvider(
        name="OpenAI",
        provider_type=ProviderType.OPENAI,
        encrypted_api_key=encrypt_secret("sk-live-abc123", key=key),
        api_key_hint="c123",
    )
    db.add(provider)
    await db.flush()
    raw = (
        await db.execute(
            text("SELECT encrypted_api_key FROM ai_providers WHERE id = :id"), {"id": provider.id}
        )
    ).scalar_one()
    assert "sk-live" not in raw
    assert decrypt_secret(raw, key=key) == "sk-live-abc123"
