"""Cron schedule endpoints."""

from datetime import datetime, timezone
from typing import Annotated

from fastapi import APIRouter, Depends, HTTPException
from sqlalchemy import select
from sqlalchemy.ext.asyncio import AsyncSession

from app.api.deps import get_db, require_api_key
from app.models import ScrapeJob
from app.models.scrape_job import ScrapeJobStatus, ScrapeJobTrigger
from app.schemas.common import MessageResponse
from app.schemas.cron import CronScheduleCreate, CronScheduleRead, CronScheduleUpdate
from app.schemas.scrape_job import ScrapeJobTriggerResponse
from app.services import cron_service

router = APIRouter(prefix="/cron", tags=["cron"], dependencies=[Depends(require_api_key)])


@router.get("", response_model=list[CronScheduleRead])
async def list_schedules(db: Annotated[AsyncSession, Depends(get_db)]):
    return await cron_service.list_schedules(db)


@router.post("", response_model=CronScheduleRead, status_code=201)
async def create_schedule(
    payload: CronScheduleCreate, db: Annotated[AsyncSession, Depends(get_db)]
):
    obj = await cron_service.create_schedule(db, payload)
    await db.commit()
    await db.refresh(obj)
    return obj


@router.put("/{schedule_id}", response_model=CronScheduleRead)
async def update_schedule(
    schedule_id: int,
    payload: CronScheduleUpdate,
    db: Annotated[AsyncSession, Depends(get_db)],
):
    obj = await cron_service.update_schedule(db, schedule_id, payload)
    if obj is None:
        raise HTTPException(status_code=404, detail="Schedule not found.")
    await db.commit()
    await db.refresh(obj)
    return obj


@router.delete("/{schedule_id}", response_model=MessageResponse)
async def delete_schedule(schedule_id: int, db: Annotated[AsyncSession, Depends(get_db)]):
    ok = await cron_service.delete_schedule(db, schedule_id)
    if not ok:
        raise HTTPException(status_code=404, detail="Schedule not found.")
    await db.commit()
    return MessageResponse(message="Schedule deleted.")


@router.patch("/{schedule_id}/toggle", response_model=CronScheduleRead)
async def toggle_schedule(schedule_id: int, db: Annotated[AsyncSession, Depends(get_db)]):
    obj = await cron_service.toggle_schedule(db, schedule_id)
    if obj is None:
        raise HTTPException(status_code=404, detail="Schedule not found.")
    await db.commit()
    await db.refresh(obj)
    return obj


@router.post("/{schedule_id}/run", response_model=ScrapeJobTriggerResponse, status_code=202)
async def run_schedule_now(schedule_id: int, db: Annotated[AsyncSession, Depends(get_db)]):
    """Dispatch the schedule's scrape immediately, ignoring its cron timing.

    Refuses if a scrape is already pending/running so overlapping runs cannot
    occur — same guard the beat scheduler uses.
    """

    schedule = await cron_service.get_schedule(db, schedule_id)
    if schedule is None:
        raise HTTPException(status_code=404, detail="Schedule not found.")

    in_progress = (
        await db.execute(
            select(ScrapeJob).where(
                ScrapeJob.status.in_([ScrapeJobStatus.PENDING, ScrapeJobStatus.RUNNING])
            )
        )
    ).scalars().first()
    if in_progress is not None:
        raise HTTPException(
            status_code=409,
            detail=f"Scrape job #{in_progress.id} is already in progress.",
        )

    job = ScrapeJob(
        status=ScrapeJobStatus.PENDING,
        trigger=ScrapeJobTrigger.SCHEDULED,
        triggered_by=schedule.name,
    )
    db.add(job)
    schedule.last_run_at = datetime.now(timezone.utc)
    await db.flush()
    await db.commit()
    await db.refresh(job)

    from app.celery_app import celery_app

    task = celery_app.send_task("app.tasks.scraping.run_scrape_job", kwargs={"job_id": job.id})
    return ScrapeJobTriggerResponse(job_id=job.id, task_id=task.id, status=job.status)
