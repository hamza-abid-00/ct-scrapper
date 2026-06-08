"""Saved filter CRUD service."""

from sqlalchemy import select, update
from sqlalchemy.ext.asyncio import AsyncSession

from app.models import SavedFilter
from app.schemas.filter import SavedFilterCreate, SavedFilterUpdate


async def list_filters(db: AsyncSession) -> list[SavedFilter]:
    stmt = select(SavedFilter).order_by(SavedFilter.is_default.desc(), SavedFilter.name.asc())
    return list((await db.execute(stmt)).scalars().all())


async def get_default_filter(db: AsyncSession) -> SavedFilter | None:
    stmt = select(SavedFilter).where(SavedFilter.is_default.is_(True)).limit(1)
    return (await db.execute(stmt)).scalar_one_or_none()


async def create_filter(db: AsyncSession, payload: SavedFilterCreate) -> SavedFilter:
    obj = SavedFilter(**payload.model_dump())
    db.add(obj)
    if obj.is_default:
        await _clear_other_defaults(db, exclude_id=None)
    await db.flush()
    return obj


async def update_filter(
    db: AsyncSession, filter_id: int, payload: SavedFilterUpdate
) -> SavedFilter | None:
    obj = await db.get(SavedFilter, filter_id)
    if obj is None:
        return None
    data = payload.model_dump(exclude_unset=True)
    for key, value in data.items():
        setattr(obj, key, value)
    if obj.is_default:
        await _clear_other_defaults(db, exclude_id=obj.id)
    await db.flush()
    return obj


async def delete_filter(db: AsyncSession, filter_id: int) -> bool:
    obj = await db.get(SavedFilter, filter_id)
    if obj is None:
        return False
    await db.delete(obj)
    return True


async def set_default_filter(db: AsyncSession, filter_id: int) -> SavedFilter | None:
    obj = await db.get(SavedFilter, filter_id)
    if obj is None:
        return None
    await _clear_other_defaults(db, exclude_id=filter_id)
    obj.is_default = True
    await db.flush()
    return obj


async def _clear_other_defaults(db: AsyncSession, exclude_id: int | None) -> None:
    stmt = update(SavedFilter).values(is_default=False)
    if exclude_id is not None:
        stmt = stmt.where(SavedFilter.id != exclude_id)
    await db.execute(stmt)
