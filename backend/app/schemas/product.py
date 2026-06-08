"""Product / pricing schemas."""

from datetime import datetime
from decimal import Decimal
from typing import Literal

from pydantic import BaseModel, ConfigDict, Field, field_validator

ProductType = Literal["regular", "clearance", "sale"]
AsinMarketplace = Literal["com", "ca"]


class StoreSummary(BaseModel):
    model_config = ConfigDict(from_attributes=True)

    id: int
    store_number: str
    name: str
    city: str | None = None
    province: str | None = None


class ProductPriceRead(BaseModel):
    model_config = ConfigDict(from_attributes=True)

    id: int
    store: StoreSummary
    price: Decimal
    regular_price: Decimal | None = None
    on_sale: bool
    in_stock: bool
    last_scraped_at: datetime | None = None


class ProductBase(BaseModel):
    sku: str
    name: str
    category: str | None = None
    brand: str | None = None
    description: str | None = None
    image_url: str | None = None
    product_url: str | None = None
    asin_com: str | None = None
    asin_ca: str | None = None
    product_type: ProductType = "regular"


class ProductRead(ProductBase):
    model_config = ConfigDict(from_attributes=True)

    id: int
    is_hidden: bool
    created_at: datetime
    updated_at: datetime
    min_price: Decimal | None = None
    max_price: Decimal | None = None
    store_count: int = 0


class ProductDetail(ProductRead):
    prices: list[ProductPriceRead] = []


class AsinUpdate(BaseModel):
    """Patch payload for the ASIN editor.

    The frontend sends ``marketplace`` ('com' or 'ca') along with the new
    ASIN. Either field may be ``None`` to clear it.
    """

    marketplace: AsinMarketplace
    asin: str | None = Field(default=None, max_length=32)

    @field_validator("asin")
    @classmethod
    def _strip(cls, v: str | None) -> str | None:
        if v is None:
            return None
        v = v.strip().upper()
        return v or None


class HideRequest(BaseModel):
    reason: str | None = Field(default=None, max_length=512)
    hidden_by: str | None = Field(default=None, max_length=128)


class BulkHideRequest(BaseModel):
    product_ids: list[int] = Field(min_length=1)
    reason: str | None = Field(default=None, max_length=512)
    hidden_by: str | None = Field(default=None, max_length=128)


class ProductListFilters(BaseModel):
    """Query parameters that can be persisted as saved filter presets."""

    search: str | None = None
    category: str | None = None
    brand: str | None = None
    exclude_brands: list[str] = Field(default_factory=list)
    min_price: Decimal | None = None
    max_price: Decimal | None = None
    store_ids: list[int] = Field(default_factory=list)
    on_sale: bool | None = None
    product_type: ProductType | None = None
    has_asin_com: bool | None = None
    has_asin_ca: bool | None = None
    include_hidden: bool = False
    hidden_only: bool = False
