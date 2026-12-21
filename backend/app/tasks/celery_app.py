"""Celery application for background jobs (announcements, document processing, cleanup).

Worker:  celery -A app.tasks.celery_app worker --loglevel=info --pool=solo   (Windows)
         celery -A app.tasks.celery_app worker --loglevel=info               (Linux/Docker)
"""

from celery import Celery

from app.core.config import get_settings

settings = get_settings()

celery_app = Celery("telegram_ai", broker=settings.broker_url, backend=settings.result_backend)
celery_app.conf.update(
    task_serializer="json",
    accept_content=["json"],
    result_serializer="json",
    timezone="UTC",
    enable_utc=True,
    task_acks_late=True,
    worker_prefetch_multiplier=1,
    task_time_limit=600,
    task_soft_time_limit=540,
    result_expires=3600,
    beat_schedule={
        "cleanup-temp-uploads-hourly": {
            "task": "app.tasks.maintenance.cleanup_temp_uploads",
            "schedule": 3600.0,
        },
        "check-providers-health-every-30m": {
            "task": "app.tasks.maintenance.check_providers_health",
            "schedule": 1800.0,
        },
    },
)
celery_app.autodiscover_tasks(["app.tasks"])
