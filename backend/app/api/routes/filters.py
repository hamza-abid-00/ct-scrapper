"""Saved filter endpoints."""

from typing import Annotated

from fastapi import APIRouter, Depends, HTTPException
from sqlalchemy.ext.asyncio import AsyncSession

from app.api.deps import get_db, require_api_key
from app.schemas.common import MessageResponse
from app.schemas.filter import SavedFilterCreate, SavedFilterRead, SavedFilterUpdate
from app.services import filter_service

router = APIRouter(prefix="/filters", tags=["filters"], dependencies=[Depends(require_api_key)])


@router.get("", response_model=list[SavedFilterRead])
async def list_filters(db: Annotated[AsyncSession, Depends(get_db)]):
    return await filter_service.list_filters(db)


@router.post("", response_model=SavedFilterRead, status_code=201)
async def create_filter(
    payload: SavedFilterCreate, db: Annotated[AsyncSession, Depends(get_db)]
):
    obj = await filter_service.create_filter(db, payload)
    await db.commit()
    await db.refresh(obj)
    return obj


@router.put("/{filter_id}", response_model=SavedFilterRead)
async def update_filter(
    filter_id: int,
    payload: SavedFilterUpdate,
    db: Annotated[AsyncSession, Depends(get_db)],
):
    obj = await filter_service.update_filter(db, filter_id, payload)
    if obj is None:
        raise HTTPException(status_code=404, detail="Filter preset not found.")
    await db.commit()
    await db.refresh(obj)
    return obj


@router.delete("/{filter_id}", response_model=MessageResponse)
async def delete_filter(filter_id: int, db: Annotated[AsyncSession, Depends(get_db)]):
    ok = await filter_service.delete_filter(db, filter_id)
    if not ok:
        raise HTTPException(status_code=404, detail="Filter preset not found.")
    await db.commit()
    return MessageResponse(message="Filter deleted.")


@router.patch("/{filter_id}/default", response_model=SavedFilterRead)
async def set_default(filter_id: int, db: Annotated[AsyncSession, Depends(get_db)]):
    obj = await filter_service.set_default_filter(db, filter_id)
    if obj is None:
        raise HTTPException(status_code=404, detail="Filter preset not found.")
    await db.commit()
    await db.refresh(obj)
    return obj
