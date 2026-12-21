"""Periodic maintenance Celery tasks (temp upload cleanup, provider health checks)."""

from __future__ import annotations

import asyncio
import logging
import time

from app.core.config import get_settings
from app.tasks.celery_app import celery_app

logger = logging.getLogger(__name__)


@celery_app.task(name="app.tasks.maintenance.cleanup_temp_uploads")
def cleanup_temp_uploads(max_age_seconds: int = 3600) -> int:
    """Remove any orphaned temporary upload files older than `max_age_seconds`."""
    uploads_dir = get_settings().storage_dir / "uploads"
    if not uploads_dir.exists():
        return 0
    cutoff = time.time() - max_age_seconds
    removed = 0
    for path in uploads_dir.rglob("*"):
        if path.is_file():
            try:
                if path.stat().st_mtime < cutoff:
                    path.unlink()
                    removed += 1
            except OSError:
                continue
    if removed:
        logger.info("Cleaned up %s stale temporary upload(s)", removed)
    return removed


async def _run_provider_health_checks() -> dict[str, str]:
    from app.database.session import SessionLocal
    from app.models.enums import ProviderStatus
    from app.repositories.ai import AIRepository
    from app.services.ai import management
    from app.services.ai.registry import registry

    results: dict[str, str] = {}
    async with SessionLocal() as db:
        providers = await AIRepository(db).list_providers()
        for provider in providers:
            if provider.status == ProviderStatus.DISABLED:
                continue
            err = await management.test_provider(db, provider, registry)
            results[provider.name] = "ok" if err is None else err
        await db.commit()
    return results


@celery_app.task(name="app.tasks.maintenance.check_providers_health")
def check_providers_health() -> dict[str, str]:
    """Periodically validate active AI provider keys and endpoints."""
    return asyncio.run(_run_provider_health_checks())
