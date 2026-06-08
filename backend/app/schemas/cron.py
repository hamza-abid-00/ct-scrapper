"""Cron schedule schemas."""

from datetime import datetime

from croniter import croniter
from pydantic import BaseModel, ConfigDict, Field, field_validator


class CronScheduleBase(BaseModel):
    name: str = Field(min_length=1, max_length=255)
    cron_expression: str = Field(min_length=1, max_length=128)
    is_active: bool = True
    description: str | None = Field(default=None, max_length=512)
    created_by: str | None = Field(default=None, max_length=128)

    @field_validator("cron_expression")
    @classmethod
    def validate_cron(cls, v: str) -> str:
        if not croniter.is_valid(v):
            raise ValueError(f"Invalid cron expression: {v}")
        return v


class CronScheduleCreate(CronScheduleBase):
    pass


class CronScheduleUpdate(BaseModel):
    name: str | None = Field(default=None, min_length=1, max_length=255)
    cron_expression: str | None = Field(default=None, min_length=1, max_length=128)
    is_active: bool | None = None
    description: str | None = Field(default=None, max_length=512)

    @field_validator("cron_expression")
    @classmethod
    def validate_cron(cls, v: str | None) -> str | None:
        if v is not None and not croniter.is_valid(v):
            raise ValueError(f"Invalid cron expression: {v}")
        return v


class CronScheduleRead(CronScheduleBase):
    model_config = ConfigDict(from_attributes=True)

    id: int
    last_run_at: datetime | None = None
    next_run_at: datetime | None = None
    created_at: datetime
    updated_at: datetime
