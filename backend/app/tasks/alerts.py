"""Celery tasks for alert evaluation / re-sends."""

from __future__ import annotations

import asyncio

from app.celery_app import celery_app
from app.core.logging import get_logger
from app.db.session import AsyncSessionLocal

log = get_logger(__name__)


def _current_loop() -> asyncio.AbstractEventLoop:
    try:
        return asyncio.get_event_loop()
    except RuntimeError:
        loop = asyncio.new_event_loop()
        asyncio.set_event_loop(loop)
        return loop


@celery_app.task(name="app.tasks.alerts.evaluate_alerts")
def evaluate_alerts() -> int:
    """Re-run the alert engine independently of a scrape (manual trigger)."""

    from app.alerts.engine import evaluate_alerts_for_job

    async def _run() -> int:
        async with AsyncSessionLocal() as db:
            return await evaluate_alerts_for_job(db)

    return _current_loop().run_until_complete(_run())
