"""Provider/model administration and the provider registry."""

from __future__ import annotations

import httpx
import pytest
from sqlalchemy import select, text

from app.core import security
from app.models import AIModel
from app.models.enums import ModelType, ProviderStatus, ProviderType
from app.services.ai import management
from app.services.ai.gemini import GeminiProvider
from app.services.ai.registry import ProviderRegistry
from app.services.ai.types import ModelInfo, ProviderAuthError
from tests.ai_helpers import TEST_KEY, FakeAdapter, FakeRegistry, make_model, make_provider

pytestmark = pytest.mark.integration


@pytest.fixture(autouse=True)
def _encryption_key(monkeypatch):
    # Use a test key for encrypt/decrypt instead of the developer's ENCRYPTION_KEY.
    real_encrypt, real_decrypt = security.encrypt_secret, security.decrypt_secret
    monkeypatch.setattr(management, "encrypt_secret", lambda v: real_encrypt(v, key=TEST_KEY))
    monkeypatch.setattr("app.services.ai.registry.decrypt_secret", lambda v: real_decrypt(v, key=TEST_KEY))


async def test_save_provider_key_stores_encrypted_and_replaces(db):
    record = await management.save_provider_key(db, ProviderType.OPENAI, "sk-first-key-0001")
    raw = await db.scalar(
        text("SELECT encrypted_api_key FROM ai_providers WHERE id = :id"), {"id": record.id}
    )
    assert "sk-first" not in raw
    assert record.api_key_hint == "0001"
    assert record.status == ProviderStatus.DISABLED  # not usable until tested

    again = await management.save_provider_key(db, ProviderType.OPENAI, "sk-second-key-0002")
    assert again.id == record.id and again.api_key_hint == "0002"


async def test_test_provider_activates_or_marks_error(db):
    record = await make_provider(db, status=ProviderStatus.DISABLED)

    class Failing(FakeAdapter):
        async def list_models(self):
            raise ProviderAuthError("API key not valid")

    assert await management.test_provider(db, record, FakeRegistry(Failing())) == "API key not valid"
    assert record.status == ProviderStatus.ERROR and record.last_error == "API key not valid"

    assert await management.test_provider(db, record, FakeRegistry(FakeAdapter())) is None
    assert record.status == ProviderStatus.ACTIVE and record.last_error is None
    assert record.last_health_check_at is not None


AVAILABLE = [
    ModelInfo("gemini-fast", "Gemini Fast", ModelType.TEXT, context_window=1000),
    ModelInfo("mystery-model", "Mystery", None),
]


async def test_add_model_validates_against_provider(db):
    record = await make_provider(db)
    registry = FakeRegistry(FakeAdapter(models=AVAILABLE))

    model = await management.add_model(db, record, registry, "gemini-fast", make_default=True)
    assert (model.display_name, model.model_type, model.max_context_tokens) == (
        "Gemini Fast",
        ModelType.TEXT,
        1000,
    )
    assert model.is_enabled and model.is_default

    with pytest.raises(management.ModelValidationError, match="not offered"):
        await management.add_model(db, record, registry, "invented-model")
    with pytest.raises(management.ModelValidationError, match="pass the type"):
        await management.add_model(db, record, registry, "mystery-model")


async def test_only_one_default_per_type(db):
    record = await make_provider(db)
    first = await make_model(db, record, "first", default=True)
    second = await make_model(db, record, "second")
    image = await make_model(db, record, "img", model_type=ModelType.IMAGE, default=True)

    await management.set_default_model(db, second)
    await db.refresh(first)
    await db.refresh(image)
    assert (first.is_default, second.is_default, image.is_default) == (False, True, True)
    defaults = await db.scalars(select(AIModel).where(AIModel.is_default.is_(True)))
    assert len(list(defaults)) == 2


async def test_fallback_validation(db):
    record = await make_provider(db)
    text_model = await make_model(db, record, "text")
    image_model = await make_model(db, record, "img", model_type=ModelType.IMAGE)
    with pytest.raises(management.ModelValidationError):
        await management.set_fallback(db, text_model, text_model)
    with pytest.raises(management.ModelValidationError):
        await management.set_fallback(db, text_model, image_model)


async def test_registry_caches_and_rebuilds_on_key_change(db):
    record = await make_provider(db)
    registry = ProviderRegistry(transport=httpx.MockTransport(lambda r: httpx.Response(200, json={})))
    first = await registry.get(record)
    assert isinstance(first, GeminiProvider)
    assert await registry.get(record) is first

    record.encrypted_api_key = security.encrypt_secret("new-key", key=TEST_KEY)
    rebuilt = await registry.get(record)
    assert rebuilt is not first
    assert rebuilt._client.headers["x-goog-api-key"] == "new-key"
    await registry.close()


async def test_registry_without_key_raises_auth_error(db):
    record = await make_provider(db)
    record.encrypted_api_key = None
    with pytest.raises(ProviderAuthError):
        await ProviderRegistry().get(record)
