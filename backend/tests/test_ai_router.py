"""AI Router tests: real database, scripted fake providers."""

from __future__ import annotations

from decimal import Decimal

import pytest
from sqlalchemy import select

from app.models import UsageLog, User, UserSettings
from app.models.enums import MessageRole, ModelType, ProviderStatus, RequestStatus, RequestType
from app.services.ai.router import AIContentBlockedError, AIRouter, AIUnavailableError
from app.services.ai.types import (
    ChatMessage,
    ContentBlockedError,
    ModelNotFoundError,
    ProviderAuthError,
    ProviderQuotaError,
    ProviderRateLimitError,
    ProviderUnavailableError,
)
from tests.ai_helpers import FakeAdapter, FakeRegistry, make_model, make_provider, ok

pytestmark = pytest.mark.integration

MESSAGES = [ChatMessage(MessageRole.USER, "hello")]


def router_for(db, adapter: FakeAdapter, **overrides) -> AIRouter:
    router = AIRouter(db, FakeRegistry(adapter), retry_delay=0)
    for name, value in overrides.items():
        setattr(router, name, value)
    return router


async def ask(router: AIRouter, **kwargs):
    return await router.generate_text(MESSAGES, request_type=RequestType.CHAT, **kwargs)


async def usage(db) -> list[UsageLog]:
    return list(await db.scalars(select(UsageLog).order_by(UsageLog.id)))


async def make_user(db, telegram_id: int = 9001, default_model=None) -> User:
    user = User(telegram_id=telegram_id)
    db.add(user)
    await db.flush()
    db.add(UserSettings(user_id=user.id, default_model_id=default_model.id if default_model else None))
    await db.flush()
    return user


async def test_success_uses_default_model_and_logs_cost(db):
    provider = await make_provider(db)
    model = await make_model(db, provider, "main", default=True, prices=("2", "10"))
    adapter = FakeAdapter({"main": [ok("hi", input_tokens=1000, output_tokens=500)]})

    result = await ask(router_for(db, adapter))

    assert (result.text, result.model.id, result.used_fallback) == ("hi", model.id, False)
    [log] = await usage(db)
    assert log.status == RequestStatus.SUCCESS
    assert (log.input_tokens, log.output_tokens) == (1000, 500)
    assert log.estimated_cost == Decimal("0.007000")  # 1000*2/1M + 500*10/1M
    assert log.request_type == RequestType.CHAT and log.response_time_ms is not None


async def test_resolution_order_explicit_then_user_then_global(db):
    provider = await make_provider(db)
    global_default = await make_model(db, provider, "global", default=True)
    user_choice = await make_model(db, provider, "user-choice")
    explicit = await make_model(db, provider, "explicit")
    user = await make_user(db, default_model=user_choice)
    router = router_for(db, FakeAdapter())

    ids = [
        m.id for m in await router.resolve_candidates(ModelType.TEXT, model_id=explicit.id, user_id=user.id)
    ]
    assert ids == [explicit.id, user_choice.id, global_default.id]
    ids = [m.id for m in await router.resolve_candidates(ModelType.TEXT, user_id=user.id)]
    assert ids == [user_choice.id, global_default.id, explicit.id]


async def test_unusable_models_are_skipped(db):
    active = await make_provider(db, "Active")
    broken = await make_provider(db, "Broken", status=ProviderStatus.ERROR)
    good = await make_model(db, active, "good")
    disabled = await make_model(db, active, "disabled", enabled=False, fallback=good)
    on_broken = await make_model(db, broken, "on-broken", fallback=disabled)
    image = await make_model(db, active, "image", model_type=ModelType.IMAGE, fallback=on_broken)
    router = router_for(db, FakeAdapter())

    ids = [m.id for m in await router.resolve_candidates(ModelType.TEXT, model_id=image.id)]
    assert ids == [good.id]  # the chain is followed through unusable models


async def test_fallback_cycle_terminates(db):
    provider = await make_provider(db)
    a = await make_model(db, provider, "a")
    b = await make_model(db, provider, "b", fallback=a)
    a.fallback_model_id = b.id
    await db.flush()
    ids = [
        m.id for m in await router_for(db, FakeAdapter()).resolve_candidates(ModelType.TEXT, model_id=a.id)
    ]
    assert ids == [a.id, b.id]


async def test_transient_error_is_retried_on_same_model(db):
    provider = await make_provider(db)
    await make_model(db, provider, "main", default=True)
    adapter = FakeAdapter({"main": [ProviderUnavailableError("503"), ok()]})

    result = await ask(router_for(db, adapter))

    assert adapter.called_models == ["main", "main"]
    assert not result.used_fallback
    assert [log.status for log in await usage(db)] == [RequestStatus.ERROR, RequestStatus.SUCCESS]


@pytest.mark.parametrize(
    ("error", "status"),
    [
        (ProviderQuotaError("quota"), RequestStatus.QUOTA_EXCEEDED),
        (ProviderRateLimitError("slow down"), RequestStatus.RATE_LIMITED),
        (ModelNotFoundError("gone"), RequestStatus.ERROR),
    ],
)
async def test_quota_rate_limit_and_missing_model_fall_back_without_retry(db, error, status):
    provider = await make_provider(db)
    backup = await make_model(db, provider, "backup")
    await make_model(db, provider, "main", default=True, fallback=backup)
    adapter = FakeAdapter({"main": [error], "backup": [ok("from backup")]})

    result = await ask(router_for(db, adapter))

    assert adapter.called_models == ["main", "backup"]
    assert (result.text, result.used_fallback) == ("from backup", True)
    logs = await usage(db)
    assert logs[0].status == status and logs[0].error_code == error.code


async def test_auth_error_marks_provider_and_uses_other_provider(db):
    bad = await make_provider(db, "Bad key")
    good = await make_provider(db, "Good key")
    backup = await make_model(db, good, "backup")
    await make_model(db, bad, "main", default=True, fallback=backup)
    adapter = FakeAdapter({"main": [ProviderAuthError("invalid key")], "backup": [ok()]})

    result = await ask(router_for(db, adapter))

    assert result.used_fallback
    await db.refresh(bad)
    assert bad.status == ProviderStatus.ERROR
    assert bad.last_error == "invalid key"


async def test_content_blocked_stops_without_trying_other_models(db):
    provider = await make_provider(db)
    backup = await make_model(db, provider, "backup")
    await make_model(db, provider, "main", default=True, fallback=backup)
    adapter = FakeAdapter({"main": [ContentBlockedError("safety")], "backup": [ok()]})

    with pytest.raises(AIContentBlockedError):
        await ask(router_for(db, adapter))
    assert adapter.called_models == ["main"]


async def test_everything_failing_raises_unavailable_and_logs_each_attempt(db):
    provider = await make_provider(db)
    backup = await make_model(db, provider, "backup")
    await make_model(db, provider, "main", default=True, fallback=backup)
    adapter = FakeAdapter(
        {
            "main": [ProviderUnavailableError("down"), ProviderUnavailableError("down")],
            "backup": [ProviderQuotaError("empty")],
        }
    )

    with pytest.raises(AIUnavailableError) as exc:
        await ask(router_for(db, adapter))
    assert exc.value.reason == "quota_exceeded"
    assert len(await usage(db)) == 3  # two tries on main (1 retry), one on backup


async def test_no_model_configured(db):
    with pytest.raises(AIUnavailableError) as exc:
        await ask(router_for(db, FakeAdapter()))
    assert exc.value.reason == "no_model_configured"


async def test_slow_provider_times_out(db):
    provider = await make_provider(db)
    await make_model(db, provider, "main", default=True)
    adapter = FakeAdapter({"main": ["sleep", "sleep"]})

    with pytest.raises(AIUnavailableError) as exc:
        await ask(router_for(db, adapter, timeout=0.05))
    assert exc.value.reason == "timeout"
    assert [log.status for log in await usage(db)] == [RequestStatus.TIMEOUT, RequestStatus.TIMEOUT]


async def test_usage_is_attributed_to_user(db):
    provider = await make_provider(db)
    await make_model(db, provider, "main", default=True)
    user = await make_user(db)
    await ask(router_for(db, FakeAdapter({"main": [ok()]})), user_id=user.id)
    [log] = await usage(db)
    assert log.user_id == user.id


async def test_auto_switches_to_other_usable_text_model_without_explicit_fallback(db):
    provider = await make_provider(db)
    await make_model(db, provider, "main", default=True, order=1)
    other = await make_model(db, provider, "other", order=2)
    adapter = FakeAdapter({"main": [ProviderRateLimitError("busy")], "other": [ok("switched")]})

    result = await ask(router_for(db, adapter))

    assert adapter.called_models == ["main", "other"]
    assert (result.text, result.model.id, result.used_fallback) == ("switched", other.id, True)


async def test_empty_response_triggers_auto_fallback_to_next_model(db):
    provider = await make_provider(db)
    await make_model(db, provider, "main", default=True, order=1)
    other = await make_model(db, provider, "other", order=2)
    adapter = FakeAdapter({"main": [ok("   "), ok("")], "other": [ok("real answer")]})

    result = await ask(router_for(db, adapter))

    assert adapter.called_models == ["main", "main", "other"]
    assert (result.text, result.model.id, result.used_fallback) == ("real answer", other.id, True)
