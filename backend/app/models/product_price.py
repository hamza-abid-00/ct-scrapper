"""Per-store pricing for each product (junction table)."""

from __future__ import annotations

from datetime import datetime
from decimal import Decimal
from typing import TYPE_CHECKING

from sqlalchemy import Boolean, DateTime, ForeignKey, Index, Numeric, UniqueConstraint
from sqlalchemy.orm import Mapped, mapped_column, relationship

from app.db.base import Base, TimestampMixin

if TYPE_CHECKING:
    from app.models.product import Product
    from app.models.store import Store


class ProductPrice(Base, TimestampMixin):
    __tablename__ = "product_prices"

    id: Mapped[int] = mapped_column(primary_key=True, autoincrement=True)
    product_id: Mapped[int] = mapped_column(ForeignKey("products.id", ondelete="CASCADE"), nullable=False)
    store_id: Mapped[int] = mapped_column(ForeignKey("stores.id", ondelete="CASCADE"), nullable=False)
    price: Mapped[Decimal] = mapped_column(Numeric(10, 2), nullable=False)
    regular_price: Mapped[Decimal | None] = mapped_column(Numeric(10, 2), nullable=True)
    on_sale: Mapped[bool] = mapped_column(Boolean, nullable=False, default=False, server_default="false")
    in_stock: Mapped[bool] = mapped_column(Boolean, nullable=False, default=True, server_default="true")
    last_scraped_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True), nullable=True)

    product: Mapped[Product] = relationship("Product", back_populates="prices")
    store: Mapped[Store] = relationship("Store", back_populates="prices")

    __table_args__ = (
        UniqueConstraint("product_id", "store_id", name="uq_product_prices_product_store"),
        Index("idx_pp_price", "price"),
        Index("idx_pp_product", "product_id"),
        Index("idx_pp_store", "store_id"),
    )
