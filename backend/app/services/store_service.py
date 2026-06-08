"""Store-related queries."""

from sqlalchemy import select
from sqlalchemy.ext.asyncio import AsyncSession
from sqlalchemy.orm import selectinload

from app.models import Product, ProductPrice, Store


async def list_stores(db: AsyncSession) -> list[Store]:
    stmt = select(Store).order_by(Store.province, Store.city, Store.name)
    return list((await db.execute(stmt)).scalars().all())


async def list_products_for_store(
    db: AsyncSession, store_id: int, page: int = 1, page_size: int = 50
) -> list[ProductPrice]:
    stmt = (
        select(ProductPrice)
        .options(selectinload(ProductPrice.product), selectinload(ProductPrice.store))
        .where(ProductPrice.store_id == store_id)
        .join(Product, Product.id == ProductPrice.product_id)
        .where(Product.is_hidden.is_(False))
        .order_by(ProductPrice.price.asc())
        .offset((page - 1) * page_size)
        .limit(page_size)
    )
    return list((await db.execute(stmt)).scalars().all())
