"""Product catalog model (one row per unique SKU)."""

from __future__ import annotations

from typing import TYPE_CHECKING

from sqlalchemy import Boolean, Index, String, Text
from sqlalchemy.orm import Mapped, mapped_column, relationship

from app.db.base import Base, TimestampMixin

if TYPE_CHECKING:
    from app.models.alert import PriceAlert
    from app.models.product_price import ProductPrice


# Allowed values for ``product_type``. Kept as a Python literal (not a PG
# ENUM) so adding new types in future never requires a migration.
PRODUCT_TYPES = ("regular", "clearance", "sale")


class Product(Base, TimestampMixin):
    __tablename__ = "products"

    id: Mapped[int] = mapped_column(primary_key=True, autoincrement=True)
    sku: Mapped[str] = mapped_column(String(64), nullable=False, unique=True, index=True)
    name: Mapped[str] = mapped_column(String(512), nullable=False)
    category: Mapped[str | None] = mapped_column(String(255), nullable=True, index=True)
    brand: Mapped[str | None] = mapped_column(String(255), nullable=True, index=True)
    description: Mapped[str | None] = mapped_column(Text, nullable=True)
    image_url: Mapped[str | None] = mapped_column(Text, nullable=True)
    product_url: Mapped[str | None] = mapped_column(Text, nullable=True)
    asin_com: Mapped[str | None] = mapped_column(String(32), nullable=True, index=True)
    asin_ca: Mapped[str | None] = mapped_column(String(32), nullable=True, index=True)
    product_type: Mapped[str] = mapped_column(
        String(16), nullable=False, default="regular", server_default="regular", index=True
    )
    is_hidden: Mapped[bool] = mapped_column(
        Boolean, nullable=False, default=False, server_default="false", index=True
    )

    prices: Mapped[list[ProductPrice]] = relationship(
        "ProductPrice",
        back_populates="product",
        cascade="all, delete-orphan",
        lazy="selectin",
    )
    alerts: Mapped[list[PriceAlert]] = relationship(
        "PriceAlert",
        back_populates="product",
        cascade="all, delete-orphan",
    )

    __table_args__ = (
        Index(
            "idx_products_name_trgm",
            "name",
            postgresql_using="gin",
            postgresql_ops={"name": "gin_trgm_ops"},
        ),
    )
