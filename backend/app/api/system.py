"""System endpoints: health check used by Docker, Nginx and the admin dashboard."""

from __future__ import annotations

import asyncio
import logging
import time
from typing import Literal

from fastapi import APIRouter, Response, status
from pydantic import BaseModel

from app.core.config import get_settings
from app.database.redis import check_redis
from app.database.session import check_database

logger = logging.getLogger(__name__)
router = APIRouter(prefix="/system", tags=["system"])

ServiceState = Literal["ok", "error"]


class ComponentHealth(BaseModel):
    status: ServiceState
    latency_ms: float | None = None


class HealthResponse(BaseModel):
    status: Literal["ok", "degraded"]
    environment: str
    components: dict[str, ComponentHealth]


async def _probe(name: str, check, timeout: float = 3.0) -> ComponentHealth:
    started = time.perf_counter()
    try:
        await asyncio.wait_for(check(), timeout=timeout)
    except Exception as exc:  # noqa: BLE001 - any failure means "unhealthy"
        # Log the type only: connection errors can include hostnames and credentials.
        logger.warning("Health check for %s failed: %s", name, type(exc).__name__)
        return ComponentHealth(status="error")
    return ComponentHealth(status="ok", latency_ms=round((time.perf_counter() - started) * 1000, 1))


@router.get("/health", response_model=HealthResponse)
async def health(response: Response) -> HealthResponse:
    database, redis = await asyncio.gather(_probe("database", check_database), _probe("redis", check_redis))
    components = {"api": ComponentHealth(status="ok"), "database": database, "redis": redis}
    healthy = all(c.status == "ok" for c in components.values())
    if not healthy:
        response.status_code = status.HTTP_503_SERVICE_UNAVAILABLE
    return HealthResponse(
        status="ok" if healthy else "degraded",
        environment=get_settings().environment.value,
        components=components,
    )
