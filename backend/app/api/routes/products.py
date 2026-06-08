"""Product endpoints."""

from decimal import Decimal
from typing import Annotated

from fastapi import APIRouter, Depends, HTTPException, Query, status
from sqlalchemy.ext.asyncio import AsyncSession

from app.api.deps import get_db, require_api_key
from app.schemas.common import MessageResponse, PaginatedResponse
from app.schemas.product import (
    AsinUpdate,
    BulkHideRequest,
    HideRequest,
    ProductDetail,
    ProductListFilters,
    ProductPriceRead,
    ProductRead,
    ProductType,
    StoreSummary,
)
from app.services import product_service

router = APIRouter(prefix="/products", tags=["products"], dependencies=[Depends(require_api_key)])


@router.get("", response_model=PaginatedResponse[ProductRead])
async def list_products(
    db: Annotated[AsyncSession, Depends(get_db)],
    page: int = Query(1, ge=1),
    page_size: int = Query(50, ge=1, le=500),
    search: str | None = Query(None),
    category: str | None = Query(None),
    brand: str | None = Query(None),
    exclude_brands: list[str] | None = Query(None),
    min_price: Decimal | None = Query(None),
    max_price: Decimal | None = Query(None),
    store_ids: list[int] | None = Query(None),
    on_sale: bool | None = Query(None),
    product_type: ProductType | None = Query(None),
    has_asin_com: bool | None = Query(None),
    has_asin_ca: bool | None = Query(None),
    include_hidden: bool = Query(False),
    hidden_only: bool = Query(False),
    sort_by: str = Query("name"),
    sort_dir: str = Query("asc"),
):
    filters = ProductListFilters(
        search=search,
        category=category,
        brand=brand,
        exclude_brands=exclude_brands or [],
        min_price=min_price,
        max_price=max_price,
        store_ids=store_ids or [],
        on_sale=on_sale,
        product_type=product_type,
        has_asin_com=has_asin_com,
        has_asin_ca=has_asin_ca,
        include_hidden=include_hidden,
        hidden_only=hidden_only,
    )
    items, total, total_pages = await product_service.list_products(
        db, filters, page=page, page_size=page_size, sort_by=sort_by, sort_dir=sort_dir
    )
    return PaginatedResponse[ProductRead](
        items=items, total=total, page=page, page_size=page_size, total_pages=total_pages
    )


@router.get("/categories", response_model=list[str])
async def list_categories(db: Annotated[AsyncSession, Depends(get_db)]):
    return await product_service.list_categories(db)


@router.get("/brands", response_model=list[str])
async def list_brands(db: Annotated[AsyncSession, Depends(get_db)]):
    return await product_service.list_brands(db)


@router.get("/hidden", response_model=PaginatedResponse[ProductRead])
async def list_hidden_products(
    db: Annotated[AsyncSession, Depends(get_db)],
    page: int = Query(1, ge=1),
    page_size: int = Query(50, ge=1, le=500),
):
    items, total, total_pages = await product_service.list_hidden_products(
        db, page=page, page_size=page_size
    )
    payload = [
        {
            "id": p.id,
            "sku": p.sku,
            "name": p.name,
            "category": p.category,
            "brand": p.brand,
            "description": p.description,
            "image_url": p.image_url,
            "product_url": p.product_url,
            "asin_com": p.asin_com,
            "asin_ca": p.asin_ca,
            "product_type": p.product_type,
            "is_hidden": p.is_hidden,
            "created_at": p.created_at,
            "updated_at": p.updated_at,
            "min_price": None,
            "max_price": None,
            "store_count": 0,
        }
        for p in items
    ]
    return PaginatedResponse[ProductRead](
        items=payload, total=total, page=page, page_size=page_size, total_pages=total_pages
    )


@router.get("/{product_id}", response_model=ProductDetail)
async def get_product(product_id: int, db: Annotated[AsyncSession, Depends(get_db)]):
    product = await product_service.get_product_detail(db, product_id)
    if product is None:
        raise HTTPException(status_code=404, detail="Product not found.")

    prices = [
        ProductPriceRead(
            id=p.id,
            store=StoreSummary.model_validate(p.store),
            price=p.price,
            regular_price=p.regular_price,
            on_sale=p.on_sale,
            in_stock=p.in_stock,
            last_scraped_at=p.last_scraped_at,
        )
        for p in product.prices
    ]
    min_price = min((p.price for p in product.prices), default=None)
    max_price = max((p.price for p in product.prices), default=None)
    return ProductDetail(
        id=product.id,
        sku=product.sku,
        name=product.name,
        category=product.category,
        brand=product.brand,
        description=product.description,
        image_url=product.image_url,
        product_url=product.product_url,
        asin_com=product.asin_com,
        asin_ca=product.asin_ca,
        product_type=product.product_type,
        is_hidden=product.is_hidden,
        created_at=product.created_at,
        updated_at=product.updated_at,
        min_price=min_price,
        max_price=max_price,
        store_count=len({p.store_id for p in product.prices}),
        prices=prices,
    )


@router.patch("/{product_id}/asin", response_model=MessageResponse)
async def update_product_asin(
    product_id: int,
    payload: AsinUpdate,
    db: Annotated[AsyncSession, Depends(get_db)],
):
    product = await product_service.update_asin(
        db, product_id, payload.marketplace, payload.asin
    )
    if product is None:
        raise HTTPException(status_code=404, detail="Product not found.")
    await db.commit()
    return MessageResponse(message=f"ASIN ({payload.marketplace}) updated.")


@router.post("/{product_id}/hide", response_model=MessageResponse)
async def hide_product(
    product_id: int,
    payload: HideRequest,
    db: Annotated[AsyncSession, Depends(get_db)],
):
    product = await product_service.hide_product(
        db, product_id, payload.reason, payload.hidden_by
    )
    if product is None:
        raise HTTPException(status_code=404, detail="Product not found.")
    await db.commit()
    return MessageResponse(message="Product hidden.")


@router.post("/{product_id}/unhide", response_model=MessageResponse)
async def unhide_product(product_id: int, db: Annotated[AsyncSession, Depends(get_db)]):
    product = await product_service.unhide_product(db, product_id)
    if product is None:
        raise HTTPException(status_code=404, detail="Product not found.")
    await db.commit()
    return MessageResponse(message="Product restored.")


@router.post("/bulk-hide", response_model=MessageResponse, status_code=status.HTTP_200_OK)
async def bulk_hide_products(
    payload: BulkHideRequest,
    db: Annotated[AsyncSession, Depends(get_db)],
):
    count = await product_service.bulk_hide(
        db, payload.product_ids, payload.reason, payload.hidden_by
    )
    await db.commit()
    return MessageResponse(message=f"Hid {count} product(s).")
