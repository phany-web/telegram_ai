"""Integration tests for Phase 9: rate limits, abuse cooldown, quotas, concurrency, and system logs."""

from __future__ import annotations

import logging
import uuid

import httpx
import pytest
from aiogram import Dispatcher, Router
from aiogram.filters import Command
from aiogram.fsm.storage.memory import MemoryStorage
from aiogram.methods import SendMessage
from aiogram.types import Message

from app.api.deps import get_db
from app.bot.factory import create_bot
from app.bot.i18n import t
from app.bot.middlewares.database import DatabaseSessionMiddleware
from app.bot.middlewares.rate_limit import RateLimitMiddleware
from app.bot.middlewares.user import UserMiddleware
from app.core.security import hash_password
from app.main import create_app
from app.models import AdminUser, SystemSetting, UsageLog
from app.models.enums import AdminRole, AdminStatus, MessageRole, RequestStatus, RequestType
from app.services.ai.router import AIRouter, AIUnavailableError
from app.services.ai.types import ChatMessage
from app.services.limits import ConcurrencyLimitError, RateLimiter
from tests.ai_helpers import FakeAdapter, FakeRegistry, make_model, make_provider, ok
from tests.bot_helpers import BOT_TOKEN, RecordingSession, message_update, tg_user

pytestmark = pytest.mark.integration


def _fresh_limiter() -> RateLimiter:
    # Unique key prefix per test so Redis keys never collide across tests.
    return RateLimiter(prefix=f"test_rl_{uuid.uuid4().hex[:8]}")


async def test_user_rate_limit_and_abuse_cooldown():
    limiter = _fresh_limiter()
    # Allow 2 requests per minute; 2 violations trigger a 60s cooldown.
    assert (await limiter.check_user_limit(101, rpm=2, violation_threshold=2, cooldown_seconds=60)).allowed
    assert (await limiter.check_user_limit(101, rpm=2, violation_threshold=2, cooldown_seconds=60)).allowed

    # 3rd request -> rate limited (violation #1, not yet in cooldown).
    d3 = await limiter.check_user_limit(101, rpm=2, violation_threshold=2, cooldown_seconds=60)
    assert not d3.allowed and not d3.in_cooldown

    # 4th request -> violation #2 -> triggers abuse cooldown!
    d4 = await limiter.check_user_limit(101, rpm=2, violation_threshold=2, cooldown_seconds=60)
    assert not d4.allowed and d4.in_cooldown and d4.retry_after_seconds > 0

    # Subsequent request while in cooldown stays blocked.
    d5 = await limiter.check_user_limit(101, rpm=2, violation_threshold=2, cooldown_seconds=60)
    assert not d5.allowed and d5.in_cooldown


async def test_global_rate_limit_and_concurrency_slot():
    limiter = _fresh_limiter()
    assert await limiter.check_global_limit(rpm=2)
    assert await limiter.check_global_limit(rpm=2)
    assert not await limiter.check_global_limit(rpm=2)

    async with limiter.concurrency_slot(max_concurrent=1):
        with pytest.raises(ConcurrencyLimitError):
            async with limiter.concurrency_slot(max_concurrent=1):
                pass


async def test_router_enforces_provider_daily_quota_and_falls_back(db):
    p1 = await make_provider(db, "PrimaryProvider")
    p2 = await make_provider(db, "BackupProvider")
    m2 = await make_model(db, p2, "backup-model")
    m1 = await make_model(db, p1, "primary-model", default=True, fallback=m2)

    # Set provider 1 daily quota to 1 and record 1 existing request today.
    db.add(SystemSetting(setting_key=f"provider_daily_limit_{p1.id}", setting_value=1))
    db.add(
        UsageLog(
            provider_id=p1.id,
            model_id=m1.id,
            request_type=RequestType.CHAT,
            status=RequestStatus.SUCCESS,
        )
    )
    await db.flush()

    adapter = FakeAdapter(
        {"primary-model": [ok("Should not be called")], "backup-model": [ok("From backup")]}
    )
    router = AIRouter(db, registry=FakeRegistry(adapter), retry_delay=0, rate_limiter=_fresh_limiter())

    res = await router.generate_text(
        [ChatMessage(role=MessageRole.USER, content="Hello")], request_type=RequestType.CHAT
    )
    assert res.text == "From backup"
    assert res.model.id == m2.id
    assert res.used_fallback is True
    assert adapter.called_models == ["backup-model"]


async def test_router_respects_global_rpm_from_system_settings(db):
    p = await make_provider(db)
    await make_model(db, p, "flash", default=True)
    db.add(SystemSetting(setting_key="global_rpm", setting_value=1))
    await db.flush()

    limiter = _fresh_limiter()
    adapter = FakeAdapter({"flash": [ok("First"), ok("Second")]})
    router = AIRouter(db, registry=FakeRegistry(adapter), retry_delay=0, rate_limiter=limiter)

    res = await router.generate_text(
        [ChatMessage(role=MessageRole.USER, content="1")], request_type=RequestType.CHAT
    )
    assert res.text == "First"

    with pytest.raises(AIUnavailableError) as exc:
        await router.generate_text(
            [ChatMessage(role=MessageRole.USER, content="2")], request_type=RequestType.CHAT
        )
    assert exc.value.reason == "global_rate_limited"


async def test_bot_rate_limit_middleware_blocks_flood_in_user_language(db, session_factory):
    db.add(SystemSetting(setting_key="user_rpm", setting_value=1))
    await db.commit()

    local_router = Router(name="phase9_test")

    @local_router.message(Command("ping"))
    async def _ping(message: Message) -> None:
        await message.answer("pong")

    dp = Dispatcher(storage=MemoryStorage())
    dp.update.outer_middleware(DatabaseSessionMiddleware())
    dp.update.outer_middleware(UserMiddleware())
    dp.update.outer_middleware(RateLimitMiddleware())
    dp.include_router(local_router)

    rec = RecordingSession()
    bot = create_bot(BOT_TOKEN, session=rec)
    limiter = _fresh_limiter()
    user_tg = tg_user(7901, language_code="km")

    await dp.feed_update(
        bot, message_update("/ping", user_tg), session_factory=session_factory, rate_limiter=limiter
    )
    assert rec.of_type(SendMessage)[0].text == "pong"

    rec.clear()
    await dp.feed_update(
        bot, message_update("/ping", user_tg), session_factory=session_factory, rate_limiter=limiter
    )
    assert rec.of_type(SendMessage)[0].text == t("km", "rate_limit.exceeded")


async def test_system_logs_rbac_secret_redaction_and_usage_logs_api(db):
    app = create_app()

    async def _override_db():
        yield db

    app.dependency_overrides[get_db] = _override_db
    transport = httpx.ASGITransport(app=app)

    sup = AdminUser(
        name="Sup",
        email="sup_logs@example.com",
        password_hash=hash_password("SuperSecurePass123!"),
        role=AdminRole.SUPPORT,
        status=AdminStatus.ACTIVE,
    )
    adm = AdminUser(
        name="Adm",
        email="adm_logs@example.com",
        password_hash=hash_password("SuperSecurePass123!"),
        role=AdminRole.ADMIN,
        status=AdminStatus.ACTIVE,
    )
    db.add_all([sup, adm])
    await db.flush()

    # Log a message containing a secret-looking key -> ring buffer must redact it.
    leaked = "sk-verysecretkey1234567890abcd"
    logging.getLogger("test.phase9").warning("Attempting call with %s", leaked)

    async with httpx.AsyncClient(transport=transport, base_url="http://test") as client:
        sup_tok = (
            await client.post(
                "/api/auth/login", json={"email": "sup_logs@example.com", "password": "SuperSecurePass123!"}
            )
        ).json()["access_token"]
        adm_tok = (
            await client.post(
                "/api/auth/login", json={"email": "adm_logs@example.com", "password": "SuperSecurePass123!"}
            )
        ).json()["access_token"]

        # Support cannot view system logs.
        assert (
            await client.get("/api/admin/system-logs", headers={"Authorization": f"Bearer {sup_tok}"})
        ).status_code == 403

        # Admin can view system logs, and secrets are redacted.
        logs_resp = await client.get(
            "/api/admin/system-logs?level=WARNING&limit=50",
            headers={"Authorization": f"Bearer {adm_tok}"},
        )
        assert logs_resp.status_code == 200
        assert leaked not in logs_resp.text
        assert any("[REDACTED]" in entry["message"] for entry in logs_resp.json())

        # Usage logs endpoint works with filters.
        usage_resp = await client.get(
            "/api/admin/usage-logs?page=1&page_size=10",
            headers={"Authorization": f"Bearer {sup_tok}"},
        )
        assert usage_resp.status_code == 200
        assert "items" in usage_resp.json()

    app.dependency_overrides.clear()
