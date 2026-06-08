"""Scraper run history and status tracking."""

from __future__ import annotations

import enum
from datetime import datetime

from sqlalchemy import DateTime, Enum, Integer, String, Text
from sqlalchemy.orm import Mapped, mapped_column

from app.db.base import Base, TimestampMixin


class ScrapeJobStatus(str, enum.Enum):
    PENDING = "pending"
    RUNNING = "running"
    SUCCESS = "success"
    PARTIAL = "partial"
    FAILED = "failed"
    CANCELLED = "cancelled"


class ScrapeJobTrigger(str, enum.Enum):
    MANUAL = "manual"
    SCHEDULED = "scheduled"
    API = "api"


class ScrapeJob(Base, TimestampMixin):
    __tablename__ = "scrape_jobs"

    id: Mapped[int] = mapped_column(primary_key=True, autoincrement=True)
    status: Mapped[ScrapeJobStatus] = mapped_column(
        Enum(
            ScrapeJobStatus,
            name="scrape_job_status",
            values_callable=lambda x: [m.value for m in x],
            create_type=False,
        ),
        nullable=False,
        default=ScrapeJobStatus.PENDING,
        index=True,
    )
    trigger: Mapped[ScrapeJobTrigger] = mapped_column(
        Enum(
            ScrapeJobTrigger,
            name="scrape_job_trigger",
            values_callable=lambda x: [m.value for m in x],
            create_type=False,
        ),
        nullable=False,
        default=ScrapeJobTrigger.MANUAL,
    )
    triggered_by: Mapped[str | None] = mapped_column(String(128), nullable=True)
    started_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True), nullable=True)
    completed_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True), nullable=True)
    total_products: Mapped[int] = mapped_column(Integer, nullable=False, default=0, server_default="0")
    total_stores: Mapped[int] = mapped_column(Integer, nullable=False, default=0, server_default="0")
    total_prices: Mapped[int] = mapped_column(Integer, nullable=False, default=0, server_default="0")
    error_count: Mapped[int] = mapped_column(Integer, nullable=False, default=0, server_default="0")
    error_log: Mapped[str | None] = mapped_column(Text, nullable=True)
    notes: Mapped[str | None] = mapped_column(Text, nullable=True)
