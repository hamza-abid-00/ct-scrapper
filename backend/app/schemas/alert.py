"""Price alert schemas."""

from datetime import datetime
from decimal import Decimal

from pydantic import BaseModel, ConfigDict, EmailStr, Field, model_validator

from app.schemas.product import StoreSummary


class PriceAlertBase(BaseModel):
    product_id: int
    email: EmailStr
    min_price: Decimal = Field(ge=0)
    max_price: Decimal = Field(ge=0)
    is_active: bool = True
    label: str | None = Field(default=None, max_length=255)

    @model_validator(mode="after")
    def _check_range(self) -> "PriceAlertBase":
        if self.min_price > self.max_price:
            raise ValueError("min_price cannot be greater than max_price.")
        return self


class PriceAlertCreate(PriceAlertBase):
    pass


class PriceAlertUpdate(BaseModel):
    email: EmailStr | None = None
    min_price: Decimal | None = Field(default=None, ge=0)
    max_price: Decimal | None = Field(default=None, ge=0)
    is_active: bool | None = None
    label: str | None = Field(default=None, max_length=255)

    @model_validator(mode="after")
    def _check_range(self) -> "PriceAlertUpdate":
        if self.min_price is not None and self.max_price is not None and self.min_price > self.max_price:
            raise ValueError("min_price cannot be greater than max_price.")
        return self


class PriceAlertRead(PriceAlertBase):
    model_config = ConfigDict(from_attributes=True)

    id: int
    last_triggered_at: datetime | None = None
    created_at: datetime
    updated_at: datetime


class PriceAlertLogRead(BaseModel):
    model_config = ConfigDict(from_attributes=True)

    id: int
    alert_id: int
    store: StoreSummary
    triggered_price: Decimal
    sent_at: datetime | None = None
    delivery_status: str
    error_message: str | None = None
    created_at: datetime
