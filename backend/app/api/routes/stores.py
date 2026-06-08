"""Store endpoints."""

from typing import Annotated

from fastapi import APIRouter, Depends, Query
from sqlalchemy.ext.asyncio import AsyncSession

from app.api.deps import get_db, require_api_key
from app.schemas.product import ProductPriceRead, StoreSummary
from app.schemas.store import StoreRead
from app.services import store_service

router = APIRouter(prefix="/stores", tags=["stores"], dependencies=[Depends(require_api_key)])


@router.get("", response_model=list[StoreRead])
async def list_stores(db: Annotated[AsyncSession, Depends(get_db)]):
    return await store_service.list_stores(db)


@router.get("/{store_id}/products", response_model=list[ProductPriceRead])
async def list_store_products(
    store_id: int,
    db: Annotated[AsyncSession, Depends(get_db)],
    page: int = Query(1, ge=1),
    page_size: int = Query(50, ge=1, le=500),
):
    prices = await store_service.list_products_for_store(db, store_id, page=page, page_size=page_size)
    return [
        ProductPriceRead(
            id=p.id,
            store=StoreSummary.model_validate(p.store),
            price=p.price,
            regular_price=p.regular_price,
            on_sale=p.on_sale,
            in_stock=p.in_stock,
            last_scraped_at=p.last_scraped_at,
        )
        for p in prices
    ]
