"""Scraper trigger and history endpoints."""

from datetime import datetime, timezone
from math import ceil
from typing import Annotated

from fastapi import APIRouter, Depends, HTTPException, Query
from sqlalchemy import func, select
from sqlalchemy.ext.asyncio import AsyncSession

from app.api.deps import get_db, require_api_key
from app.core.rate_limit import scrape_trigger_rate_limit
from app.models import ScrapeJob
from app.models.scrape_job import ScrapeJobStatus, ScrapeJobTrigger
from app.schemas.common import PaginatedResponse
from app.schemas.scrape_job import (
    ScrapeJobRead,
    ScrapeJobTriggerRequest,
    ScrapeJobTriggerResponse,
)

router = APIRouter(prefix="/scraper", tags=["scraper"], dependencies=[Depends(require_api_key)])


@router.post(
    "/run",
    response_model=ScrapeJobTriggerResponse,
    status_code=202,
    dependencies=[Depends(scrape_trigger_rate_limit)],
)
async def trigger_scrape(
    payload: ScrapeJobTriggerRequest,
    db: Annotated[AsyncSession, Depends(get_db)],
):
    """Trigger an on-demand scrape. Refuses if another job is already running."""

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
        trigger=ScrapeJobTrigger.MANUAL,
        triggered_by=payload.triggered_by or "api",
        notes=payload.notes,
    )
    db.add(job)
    await db.flush()
    await db.commit()
    await db.refresh(job)

    # Dispatch async via Celery
    from app.celery_app import celery_app

    task = celery_app.send_task("app.tasks.scraping.run_scrape_job", kwargs={"job_id": job.id})
    return ScrapeJobTriggerResponse(job_id=job.id, task_id=task.id, status=job.status)


@router.get("/jobs", response_model=PaginatedResponse[ScrapeJobRead])
async def list_jobs(
    db: Annotated[AsyncSession, Depends(get_db)],
    page: int = Query(1, ge=1),
    page_size: int = Query(20, ge=1, le=200),
    status: ScrapeJobStatus | None = Query(None),
):
    stmt = select(ScrapeJob).order_by(ScrapeJob.created_at.desc())
    if status is not None:
        stmt = stmt.where(ScrapeJob.status == status)

    count_stmt = select(func.count()).select_from(stmt.subquery())
    total = (await db.execute(count_stmt)).scalar_one()

    stmt = stmt.offset((page - 1) * page_size).limit(page_size)
    items = list((await db.execute(stmt)).scalars().all())
    total_pages = ceil(total / page_size) if page_size else 1
    return PaginatedResponse[ScrapeJobRead](
        items=[ScrapeJobRead.model_validate(i) for i in items],
        total=total,
        page=page,
        page_size=page_size,
        total_pages=total_pages,
    )


@router.get("/jobs/{job_id}", response_model=ScrapeJobRead)
async def get_job(job_id: int, db: Annotated[AsyncSession, Depends(get_db)]):
    job = await db.get(ScrapeJob, job_id)
    if job is None:
        raise HTTPException(status_code=404, detail="Job not found.")
    return ScrapeJobRead.model_validate(job)


@router.post("/jobs/{job_id}/cancel", response_model=ScrapeJobRead)
async def cancel_job(job_id: int, db: Annotated[AsyncSession, Depends(get_db)]):
    job = await db.get(ScrapeJob, job_id)
    if job is None:
        raise HTTPException(status_code=404, detail="Job not found.")
    if job.status not in (ScrapeJobStatus.PENDING, ScrapeJobStatus.RUNNING):
        raise HTTPException(status_code=400, detail="Job is not cancellable.")
    job.status = ScrapeJobStatus.CANCELLED
    job.completed_at = datetime.now(timezone.utc)
    await db.commit()
    await db.refresh(job)
    return ScrapeJobRead.model_validate(job)
