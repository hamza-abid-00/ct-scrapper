"""Dataclasses produced by the scraper before persistence."""

from __future__ import annotations

from dataclasses import dataclass, field
from decimal import Decimal
from typing import Literal

ProductType = Literal["clearance", "sale", "regular"]


@dataclass
class ScrapedStore:
    store_number: str
    name: str
    city: str | None = None
    province: str | None = None
    address: str | None = None
    postal_code: str | None = None
    latitude: float | None = None
    longitude: float | None = None


@dataclass
class ScrapedPrice:
    store_number: str
    price: Decimal
    regular_price: Decimal | None = None
    on_sale: bool = False
    in_stock: bool = True


@dataclass
class ScrapedProduct:
    sku: str
    name: str
    category: str | None = None
    brand: str | None = None
    description: str | None = None
    image_url: str | None = None
    product_url: str | None = None
    product_type: ProductType = "regular"
    prices: list[ScrapedPrice] = field(default_factory=list)


@dataclass
class ScrapedStorePriceUpdate:
    """Emitted during phase 2 (per-store price harvesting).

    The runner uses this to upsert a single ``product_prices`` row for an
    already-persisted SKU without re-touching the product metadata.
    """

    sku: str
    price: ScrapedPrice
