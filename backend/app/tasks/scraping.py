"""Celery tasks for triggering and managing scrape runs."""

from __future__ import annotations

import asyncio
from datetime import datetime, timezone

from croniter import croniter

from app.celery_app import celery_app
from app.core.logging import get_logger
from app.db.session import SyncSessionLocal
from app.models import CronSchedule, ScrapeJob
from app.models.scrape_job import ScrapeJobStatus, ScrapeJobTrigger
from app.scraper.runner import run_scrape

log = get_logger(__name__)


def _current_loop() -> asyncio.AbstractEventLoop:
    try:
        loop = asyncio.get_event_loop()
        if loop.is_closed():
            raise RuntimeError("closed")
        return loop
    except RuntimeError:
        loop = asyncio.new_event_loop()
        asyncio.set_event_loop(loop)
        return loop


@celery_app.task(name="app.tasks.scraping.run_scrape_job", bind=True, max_retries=2)
def run_scrape_job(self, job_id: int) -> dict[str, int]:
    """Execute a previously-created scrape job by id."""

    log.info("scrape_task_start", job_id=job_id, task_id=self.request.id)
    loop = _current_loop()
    try:
        return loop.run_until_complete(run_scrape(job_id))
    except Exception as exc:
        log.error("scrape_task_failed", job_id=job_id, error=str(exc))
        raise self.retry(exc=exc, countdown=30)


@celery_app.task(name="app.tasks.scraping.check_due_schedules")
def check_due_schedules() -> dict[str, int]:
    """Inspect DB cron schedules and enqueue scrapes for any that are due.

    Runs every minute via Celery Beat. Skips dispatch when a scrape is
    already pending/running so overlapping runs cannot occur.
    """

    now = datetime.now(timezone.utc)
    dispatched = 0
    skipped = 0

    with SyncSessionLocal() as session:
        schedules = (
            session.query(CronSchedule)
            .filter(CronSchedule.is_active.is_(True))
            .all()
        )
        for schedule in schedules:
            try:
                if schedule.next_run_at is None:
                    schedule.next_run_at = croniter(schedule.cron_expression, now).get_next(datetime)
                    session.commit()
                    continue

                if schedule.next_run_at > now:
                    continue

                in_progress = (
                    session.query(ScrapeJob)
                    .filter(
                        ScrapeJob.status.in_(
                            [ScrapeJobStatus.PENDING, ScrapeJobStatus.RUNNING]
                        )
                    )
                    .first()
                )
                if in_progress is not None:
                    skipped += 1
                    log.info(
                        "scheduled_scrape_skipped",
                        schedule=schedule.name,
                        reason="job_in_progress",
                        job_id=in_progress.id,
                    )
                    continue

                job = ScrapeJob(
                    status=ScrapeJobStatus.PENDING,
                    trigger=ScrapeJobTrigger.SCHEDULED,
                    triggered_by=schedule.name,
                )
                session.add(job)
                schedule.last_run_at = now
                schedule.next_run_at = croniter(schedule.cron_expression, now).get_next(datetime)
                session.commit()
                session.refresh(job)

                run_scrape_job.delay(job_id=job.id)
                dispatched += 1
            except Exception as exc:
                session.rollback()
                log.error("schedule_check_failed", schedule_id=schedule.id, error=str(exc))

    return {"dispatched": dispatched, "skipped": skipped}


@celery_app.task(name="app.tasks.scraping.run_scheduled_scrape")
def run_scheduled_scrape(cron_schedule_id: int) -> dict[str, int]:
    """Legacy entry-point: create a job from a schedule id and run it inline.

    Kept for backwards compatibility with external callers; the recommended
    path is :func:`check_due_schedules` which the beat scheduler invokes.
    """

    with SyncSessionLocal() as session:
        schedule = session.get(CronSchedule, cron_schedule_id)
        if schedule is None:
            return {"skipped": 1}
        in_progress = (
            session.query(ScrapeJob)
            .filter(ScrapeJob.status.in_([ScrapeJobStatus.PENDING, ScrapeJobStatus.RUNNING]))
            .first()
        )
        if in_progress is not None:
            return {"skipped": 1}

        job = ScrapeJob(
            status=ScrapeJobStatus.PENDING,
            trigger=ScrapeJobTrigger.SCHEDULED,
            triggered_by=schedule.name,
        )
        session.add(job)
        schedule.last_run_at = datetime.now(timezone.utc)
        session.commit()
        session.refresh(job)
        job_id = job.id

    return run_scrape_job.apply(kwargs={"job_id": job_id}).get(disable_sync_subtasks=False)
