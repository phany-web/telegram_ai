"""Rate limiting, concurrency control, abuse cooldown, and provider daily quotas.

All technical cost-protection controls live here (there are no payment or subscription walls).
Limits default to Settings and can be overridden at runtime via the `system_settings` table.
"""

from __future__ import annotations

import asyncio
import logging
import time
import uuid
from collections.abc import AsyncIterator
from contextlib import asynccontextmanager
from dataclasses import dataclass
from datetime import UTC, datetime

from redis.asyncio import Redis
from redis.exceptions import RedisError
from sqlalchemy import func, select
from sqlalchemy.ext.asyncio import AsyncSession

from app.core.config import get_settings
from app.database.redis import get_redis
from app.models import SystemSetting, UsageLog

logger = logging.getLogger(__name__)

_PROCESS_SEMAPHORES: dict[int, asyncio.Semaphore] = {}


@dataclass(slots=True)
class RateLimitDecision:
    allowed: bool
    retry_after_seconds: int = 0
    in_cooldown: bool = False


class ConcurrencyLimitError(RuntimeError):
    """Too many AI requests are currently in flight."""


async def get_int_setting(db: AsyncSession, key: str, default: int) -> int:
    """Read an integer override from `system_settings`, falling back to `default`."""
    row = await db.scalar(select(SystemSetting.setting_value).where(SystemSetting.setting_key == key))
    if row is None:
        return default
    try:
        return int(row)
    except (TypeError, ValueError):
        return default


async def is_provider_within_daily_quota(db: AsyncSession, provider_id: int) -> bool:
    """Return False when a provider has reached its configured daily request threshold."""
    settings = get_settings()
    global_default = await get_int_setting(
        db, "provider_daily_request_limit", settings.provider_daily_request_limit
    )
    limit = await get_int_setting(db, f"provider_daily_limit_{provider_id}", global_default)
    if limit <= 0:
        return True

    day_start = datetime.now(UTC).replace(hour=0, minute=0, second=0, microsecond=0)
    used = (
        await db.scalar(
            select(func.count(UsageLog.id)).where(
                UsageLog.provider_id == provider_id,
                UsageLog.created_at >= day_start,
            )
        )
        or 0
    )
    return used < limit


class RateLimiter:
    """Redis-backed sliding-window rate limiter, abuse cooldown, and concurrency guard."""

    def __init__(self, redis_client: Redis | None = None, *, prefix: str = "rl") -> None:
        self._redis = redis_client
        self.prefix = prefix

    def _client(self) -> Redis:
        return self._redis if self._redis is not None else get_redis()

    async def check_user_limit(
        self,
        user_id: int,
        *,
        rpm: int | None = None,
        violation_threshold: int | None = None,
        cooldown_seconds: int | None = None,
    ) -> RateLimitDecision:
        settings = get_settings()
        limit = rpm if rpm is not None else settings.user_rate_limit_rpm
        threshold = (
            violation_threshold if violation_threshold is not None else settings.abuse_violation_threshold
        )
        cooldown = cooldown_seconds if cooldown_seconds is not None else settings.abuse_cooldown_seconds
        if limit <= 0:
            return RateLimitDecision(allowed=True)

        try:
            r = self._client()
            cd_key = f"{self.prefix}:cooldown:{user_id}"
            cd_ttl = await r.ttl(cd_key)
            if cd_ttl and cd_ttl > 0:
                return RateLimitDecision(allowed=False, retry_after_seconds=int(cd_ttl), in_cooldown=True)

            now = time.time()
            window_start = now - 60.0
            win_key = f"{self.prefix}:user:{user_id}"

            pipe = r.pipeline()
            pipe.zremrangebyscore(win_key, "-inf", window_start)
            pipe.zcard(win_key)
            _, count = await pipe.execute()

            if int(count) >= limit:
                viol_key = f"{self.prefix}:violations:{user_id}"
                violations = await r.incr(viol_key)
                if violations == 1:
                    await r.expire(viol_key, 600)
                if threshold > 0 and int(violations) >= threshold:
                    await r.set(cd_key, "1", ex=cooldown)
                    logger.warning("User id=%s placed in %ss abuse cooldown", user_id, cooldown)
                    return RateLimitDecision(allowed=False, retry_after_seconds=cooldown, in_cooldown=True)
                return RateLimitDecision(allowed=False, retry_after_seconds=60, in_cooldown=False)

            member = f"{now:.6f}:{uuid.uuid4().hex[:8]}"
            pipe = r.pipeline()
            pipe.zadd(win_key, {member: now})
            pipe.expire(win_key, 65)
            await pipe.execute()
            return RateLimitDecision(allowed=True)
        except RedisError:
            # Fail open if Redis is momentarily unavailable so legitimate users aren't locked out.
            logger.warning("Redis unavailable during user rate limit check; failing open")
            return RateLimitDecision(allowed=True)

    async def check_global_limit(self, *, rpm: int | None = None) -> bool:
        settings = get_settings()
        limit = rpm if rpm is not None else settings.global_rate_limit_rpm
        if limit <= 0:
            return True
        try:
            r = self._client()
            now = time.time()
            key = f"{self.prefix}:global"
            pipe = r.pipeline()
            pipe.zremrangebyscore(key, "-inf", now - 60.0)
            pipe.zcard(key)
            _, count = await pipe.execute()
            if int(count) >= limit:
                return False
            member = f"{now:.6f}:{uuid.uuid4().hex[:8]}"
            pipe = r.pipeline()
            pipe.zadd(key, {member: now})
            pipe.expire(key, 65)
            await pipe.execute()
            return True
        except RedisError:
            logger.warning("Redis unavailable during global rate limit check; failing open")
            return True

    @asynccontextmanager
    async def concurrency_slot(self, *, max_concurrent: int | None = None) -> AsyncIterator[None]:
        settings = get_settings()
        limit = max_concurrent if max_concurrent is not None else settings.max_concurrent_ai_requests
        if limit <= 0:
            yield
            return

        sem = _PROCESS_SEMAPHORES.setdefault(limit, asyncio.Semaphore(limit))
        if sem.locked():
            raise ConcurrencyLimitError("Max local concurrent AI calls reached")

        acquired_redis = False
        key = f"{self.prefix}:inflight"
        async with sem:
            try:
                r = self._client()
                current = await r.incr(key)
                await r.expire(key, 120)
                if int(current) > limit:
                    await r.decr(key)
                    raise ConcurrencyLimitError("Max global concurrent AI calls reached")
                acquired_redis = True
            except RedisError:
                logger.warning("Redis unavailable during concurrency check; using local semaphore only")

            try:
                yield
            finally:
                if acquired_redis:
                    try:
                        val = await self._client().decr(key)
                        if int(val) < 0:
                            await self._client().set(key, 0, ex=120)
                    except RedisError:
                        pass
