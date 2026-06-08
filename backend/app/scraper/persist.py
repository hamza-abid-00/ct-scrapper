"""Database persistence helpers for the scraper pipeline."""

from __future__ import annotations

from datetime import datetime, timezone

from sqlalchemy import select
from sqlalchemy.dialects.postgresql import insert as pg_insert
from sqlalchemy.ext.asyncio import AsyncSession

from app.models import Product, ProductPrice, Store
from app.scraper.models import ScrapedPrice, ScrapedProduct, ScrapedStore


async def upsert_stores(db: AsyncSession, stores: list[ScrapedStore]) -> dict[str, int]:
    """Upsert stores. Returns a ``{store_number: store_id}`` map."""

    if not stores:
        return {}

    rows = [
        {
            "store_number": s.store_number,
            "name": s.name,
            "city": s.city,
            "province": s.province,
            "address": s.address,
            "postal_code": s.postal_code,
            "latitude": s.latitude,
            "longitude": s.longitude,
        }
        for s in stores
        if s.store_number
    ]
    if not rows:
        return {}

    stmt = pg_insert(Store).values(rows)
    stmt = stmt.on_conflict_do_update(
        index_elements=[Store.store_number],
        set_={
            "name": stmt.excluded.name,
            "city": stmt.excluded.city,
            "province": stmt.excluded.province,
            "address": stmt.excluded.address,
            "postal_code": stmt.excluded.postal_code,
            "latitude": stmt.excluded.latitude,
            "longitude": stmt.excluded.longitude,
        },
    )
    await db.execute(stmt)
    await db.flush()

    result = await db.execute(
        select(Store.id, Store.store_number).where(
            Store.store_number.in_([s.store_number for s in stores])
        )
    )
    return {row.store_number: row.id for row in result}


async def upsert_product(db: AsyncSession, product: ScrapedProduct) -> int:
    """Upsert a single product by SKU. Returns the product id.

    ``product_type`` and the ASIN columns are NOT overwritten on conflict —
    the ASINs are populated manually by humans, and ``product_type`` shifts
    naturally as the scraper re-runs anyway via the explicit set below.
    """

    payload = {
        "sku": product.sku,
        "name": product.name,
        "category": product.category,
        "brand": product.brand,
        "description": product.description,
        "image_url": product.image_url,
        "product_url": product.product_url,
        "product_type": product.product_type,
    }
    stmt = pg_insert(Product).values(payload)
    stmt = stmt.on_conflict_do_update(
        index_elements=[Product.sku],
        set_={
            "name": stmt.excluded.name,
            "category": stmt.excluded.category,
            "brand": stmt.excluded.brand,
            "description": stmt.excluded.description,
            "image_url": stmt.excluded.image_url,
            "product_url": stmt.excluded.product_url,
            "product_type": stmt.excluded.product_type,
        },
    ).returning(Product.id)
    result = await db.execute(stmt)
    return result.scalar_one()


async def upsert_prices(
    db: AsyncSession,
    product_id: int,
    prices: list[ScrapedPrice],
    store_map: dict[str, int],
) -> int:
    """Bulk upsert per-store prices for a product. Returns rows touched."""

    if not prices:
        return 0

    rows = []
    now = datetime.now(timezone.utc)
    for p in prices:
        sid = store_map.get(p.store_number)
        if sid is None:
            continue
        rows.append(
            {
                "product_id": product_id,
                "store_id": sid,
                "price": p.price,
                "regular_price": p.regular_price,
                "on_sale": p.on_sale,
                "in_stock": p.in_stock,
                "last_scraped_at": now,
            }
        )

    if not rows:
        return 0

    stmt = pg_insert(ProductPrice).values(rows)
    stmt = stmt.on_conflict_do_update(
        index_elements=[ProductPrice.product_id, ProductPrice.store_id],
        set_={
            "price": stmt.excluded.price,
            "regular_price": stmt.excluded.regular_price,
            "on_sale": stmt.excluded.on_sale,
            "in_stock": stmt.excluded.in_stock,
            "last_scraped_at": stmt.excluded.last_scraped_at,
        },
    )
    await db.execute(stmt)
    return len(rows)


async def upsert_single_price(
    db: AsyncSession,
    product_id: int,
    store_id: int,
    price: ScrapedPrice,
) -> None:
    """Phase-2 fast path: upsert one ``product_prices`` row.

    Used during the per-store harvest where we already know both
    ``product_id`` (from a sku → id cache) and ``store_id`` (from the
    ``store_map`` returned by :func:`upsert_stores`).
    """

    stmt = pg_insert(ProductPrice).values(
        product_id=product_id,
        store_id=store_id,
        price=price.price,
        regular_price=price.regular_price,
        on_sale=price.on_sale,
        in_stock=price.in_stock,
        last_scraped_at=datetime.now(timezone.utc),
    )
    stmt = stmt.on_conflict_do_update(
        index_elements=[ProductPrice.product_id, ProductPrice.store_id],
        set_={
            "price": stmt.excluded.price,
            "regular_price": stmt.excluded.regular_price,
            "on_sale": stmt.excluded.on_sale,
            "in_stock": stmt.excluded.in_stock,
            "last_scraped_at": stmt.excluded.last_scraped_at,
        },
    )
    await db.execute(stmt)


async def load_sku_id_map(db: AsyncSession, skus: list[str]) -> dict[str, int]:
    """Look up product IDs for the given SKUs (used to seed the phase-2 cache)."""

    if not skus:
        return {}
    result = await db.execute(
        select(Product.sku, Product.id).where(Product.sku.in_(skus))
    )
    return {row.sku: row.id for row in result}
