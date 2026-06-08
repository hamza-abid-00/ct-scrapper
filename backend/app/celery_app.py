"""Celery application and built-in beat schedule.

Rather than maintain a custom Celery Beat backend, we keep beat simple and run
a single periodic task — :func:`app.tasks.scraping.check_due_schedules` — that
inspects the ``cron_schedules`` table on every tick and dispatches scrapes for
any rows whose ``next_run_at`` has fallen due. This keeps the cron CRUD UI
fully dynamic: changes made via the API take effect on the very next minute
without restarting any service.
"""

from __future__ import annotations

from celery import Celery
from celery.schedules import crontab

from app.core.config import settings
from app.core.logging import get_logger

log = get_logger("celery")

celery_app = Celery(
    "ctscraper",
    broker=settings.celery_broker_url,
    backend=settings.celery_result_backend,
    include=["app.tasks.scraping", "app.tasks.alerts"],
)

celery_app.conf.update(
    task_serializer="json",
    result_serializer="json",
    accept_content=["json"],
    timezone="UTC",
    enable_utc=True,
    task_acks_late=True,
    task_reject_on_worker_lost=True,
    worker_prefetch_multiplier=1,
    broker_connection_retry_on_startup=True,
    beat_schedule={
        "check-due-schedules-every-minute": {
            "task": "app.tasks.scraping.check_due_schedules",
            "schedule": crontab(minute="*"),
        },
        "evaluate-alerts-every-30-minutes": {
            "task": "app.tasks.alerts.evaluate_alerts",
            "schedule": crontab(minute="*/30"),
        },
    },
)
