"""Scrape job schemas."""

from datetime import datetime

from pydantic import BaseModel, ConfigDict

from app.models.scrape_job import ScrapeJobStatus, ScrapeJobTrigger


class ScrapeJobRead(BaseModel):
    model_config = ConfigDict(from_attributes=True)

    id: int
    status: ScrapeJobStatus
    trigger: ScrapeJobTrigger
    triggered_by: str | None = None
    started_at: datetime | None = None
    completed_at: datetime | None = None
    total_products: int
    total_stores: int
    total_prices: int
    error_count: int
    error_log: str | None = None
    notes: str | None = None
    created_at: datetime
    updated_at: datetime


class ScrapeJobTriggerRequest(BaseModel):
    notes: str | None = None
    triggered_by: str | None = None


class ScrapeJobTriggerResponse(BaseModel):
    job_id: int
    task_id: str
    status: ScrapeJobStatus
