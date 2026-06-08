"""Saved filter schemas."""

from datetime import datetime
from typing import Any

from pydantic import BaseModel, ConfigDict, Field


class SavedFilterBase(BaseModel):
    name: str = Field(min_length=1, max_length=255)
    filter_config: dict[str, Any] = Field(default_factory=dict)
    is_default: bool = False
    description: str | None = Field(default=None, max_length=512)


class SavedFilterCreate(SavedFilterBase):
    pass


class SavedFilterUpdate(BaseModel):
    name: str | None = Field(default=None, min_length=1, max_length=255)
    filter_config: dict[str, Any] | None = None
    is_default: bool | None = None
    description: str | None = Field(default=None, max_length=512)


class SavedFilterRead(SavedFilterBase):
    model_config = ConfigDict(from_attributes=True)

    id: int
    created_at: datetime
    updated_at: datetime
