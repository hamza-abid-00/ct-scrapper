"""Product-related business logic."""

from __future__ import annotations

from math import ceil

from sqlalchemy import and_, func, or_, select
from sqlalchemy.ext.asyncio import AsyncSession
from sqlalchemy.orm import selectinload

from app.models import HiddenSku, Product, ProductPrice
from app.schemas.product import AsinMarketplace, ProductListFilters


async def list_products(
    db: AsyncSession,
    filters: ProductListFilters,
    page: int = 1,
    page_size: int = 50,
    sort_by: str = "name",
    sort_dir: str = "asc",
) -> tuple[list[dict], int, int]:
    """List products with filters, pagination and aggregated pricing.

    Returns ``(items, total, total_pages)``. Items are dicts ready to feed into
    :class:`app.schemas.product.ProductRead`.
    """

    price_alias = ProductPrice

    aggregates = (
        select(
            price_alias.product_id.label("product_id"),
            func.min(price_alias.price).label("min_price"),
            func.max(price_alias.price).label("max_price"),
            func.count(func.distinct(price_alias.store_id)).label("store_count"),
            func.bool_or(price_alias.on_sale).label("any_on_sale"),
        )
        .group_by(price_alias.product_id)
        .subquery()
    )

    stmt = (
        select(
            Product,
            aggregates.c.min_price,
            aggregates.c.max_price,
            aggregates.c.store_count,
            aggregates.c.any_on_sale,
        )
        .join(aggregates, aggregates.c.product_id == Product.id, isouter=True)
    )

    # ----- Filters -----
    conditions = []

    if filters.hidden_only:
        conditions.append(Product.is_hidden.is_(True))
    elif not filters.include_hidden:
        conditions.append(Product.is_hidden.is_(False))

    if filters.search:
        like = f"%{filters.search.lower()}%"
        conditions.append(
            or_(
                func.lower(Product.name).like(like),
                func.lower(Product.sku).like(like),
            )
        )

    if filters.category:
        conditions.append(Product.category == filters.category)

    if filters.brand:
        conditions.append(Product.brand == filters.brand)

    if filters.exclude_brands:
        conditions.append(Product.brand.notin_(filters.exclude_brands))

    if filters.product_type is not None:
        conditions.append(Product.product_type == filters.product_type)

    if filters.has_asin_com is True:
        conditions.append(and_(Product.asin_com.is_not(None), Product.asin_com != ""))
    elif filters.has_asin_com is False:
        conditions.append(or_(Product.asin_com.is_(None), Product.asin_com == ""))

    if filters.has_asin_ca is True:
        conditions.append(and_(Product.asin_ca.is_not(None), Product.asin_ca != ""))
    elif filters.has_asin_ca is False:
        conditions.append(or_(Product.asin_ca.is_(None), Product.asin_ca == ""))

    if filters.min_price is not None:
        conditions.append(aggregates.c.max_price >= filters.min_price)
    if filters.max_price is not None:
        conditions.append(aggregates.c.min_price <= filters.max_price)
    if filters.on_sale is True:
        conditions.append(aggregates.c.any_on_sale.is_(True))

    if filters.store_ids:
        store_filter = (
            select(price_alias.product_id)
            .where(price_alias.store_id.in_(filters.store_ids))
            .distinct()
            .subquery()
        )
        conditions.append(Product.id.in_(select(store_filter.c.product_id)))

    if conditions:
        stmt = stmt.where(and_(*conditions))

    # ----- Sorting -----
    sort_columns = {
        "name": Product.name,
        "sku": Product.sku,
        "brand": Product.brand,
        "category": Product.category,
        "product_type": Product.product_type,
        "min_price": aggregates.c.min_price,
        "max_price": aggregates.c.max_price,
        "store_count": aggregates.c.store_count,
        "created_at": Product.created_at,
    }
    sort_col = sort_columns.get(sort_by, Product.name)
    stmt = stmt.order_by(sort_col.desc() if sort_dir == "desc" else sort_col.asc())

    # ----- Count -----
    count_stmt = select(func.count()).select_from(stmt.subquery())
    total = (await db.execute(count_stmt)).scalar_one()

    # ----- Page slice -----
    stmt = stmt.offset((page - 1) * page_size).limit(page_size)
    rows = (await db.execute(stmt)).all()

    items: list[dict] = [
        _to_payload(row[0], min_price=row[1], max_price=row[2], store_count=row[3] or 0)
        for row in rows
    ]

    total_pages = ceil(total / page_size) if page_size else 1
    return items, total, total_pages


def _to_payload(
    product: Product,
    *,
    min_price=None,
    max_price=None,
    store_count: int = 0,
) -> dict:
    return {
        "id": product.id,
        "sku": product.sku,
        "name": product.name,
        "category": product.category,
        "brand": product.brand,
        "description": product.description,
        "image_url": product.image_url,
        "product_url": product.product_url,
        "asin_com": product.asin_com,
        "asin_ca": product.asin_ca,
        "product_type": product.product_type,
        "is_hidden": product.is_hidden,
        "created_at": product.created_at,
        "updated_at": product.updated_at,
        "min_price": min_price,
        "max_price": max_price,
        "store_count": store_count,
    }


async def get_product_detail(db: AsyncSession, product_id: int) -> Product | None:
    stmt = (
        select(Product)
        .options(selectinload(Product.prices).selectinload(ProductPrice.store))
        .where(Product.id == product_id)
    )
    return (await db.execute(stmt)).scalar_one_or_none()


async def update_asin(
    db: AsyncSession,
    product_id: int,
    marketplace: AsinMarketplace,
    asin: str | None,
) -> Product | None:
    product = await db.get(Product, product_id)
    if product is None:
        return None
    if marketplace == "com":
        product.asin_com = asin
    elif marketplace == "ca":
        product.asin_ca = asin
    await db.flush()
    return product


async def hide_product(
    db: AsyncSession,
    product_id: int,
    reason: str | None = None,
    hidden_by: str | None = None,
) -> Product | None:
    product = await db.get(Product, product_id)
    if product is None:
        return None
    product.is_hidden = True

    existing = (
        await db.execute(select(HiddenSku).where(HiddenSku.product_id == product_id))
    ).scalar_one_or_none()
    if existing is None:
        db.add(HiddenSku(product_id=product_id, reason=reason, hidden_by=hidden_by))
    await db.flush()
    return product


async def unhide_product(db: AsyncSession, product_id: int) -> Product | None:
    product = await db.get(Product, product_id)
    if product is None:
        return None
    product.is_hidden = False

    existing = (
        await db.execute(select(HiddenSku).where(HiddenSku.product_id == product_id))
    ).scalar_one_or_none()
    if existing is not None:
        await db.delete(existing)
    await db.flush()
    return product


async def bulk_hide(
    db: AsyncSession,
    product_ids: list[int],
    reason: str | None = None,
    hidden_by: str | None = None,
) -> int:
    if not product_ids:
        return 0
    updated = 0
    for pid in product_ids:
        result = await hide_product(db, pid, reason=reason, hidden_by=hidden_by)
        if result is not None:
            updated += 1
    return updated


async def list_hidden_products(
    db: AsyncSession, page: int = 1, page_size: int = 50
) -> tuple[list[Product], int, int]:
    stmt = select(Product).where(Product.is_hidden.is_(True)).order_by(Product.updated_at.desc())
    count_stmt = select(func.count()).select_from(stmt.subquery())
    total = (await db.execute(count_stmt)).scalar_one()
    stmt = stmt.offset((page - 1) * page_size).limit(page_size)
    items = list((await db.execute(stmt)).scalars().all())
    total_pages = ceil(total / page_size) if page_size else 1
    return items, total, total_pages


async def list_categories(db: AsyncSession) -> list[str]:
    stmt = (
        select(Product.category)
        .where(Product.category.is_not(None))
        .distinct()
        .order_by(Product.category)
    )
    return [row[0] for row in (await db.execute(stmt)).all() if row[0]]


async def list_brands(db: AsyncSession) -> list[str]:
    stmt = (
        select(Product.brand)
        .where(Product.brand.is_not(None))
        .distinct()
        .order_by(Product.brand)
    )
    return [row[0] for row in (await db.execute(stmt)).all() if row[0]]
