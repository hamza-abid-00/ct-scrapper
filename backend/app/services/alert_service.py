"""Price alert CRUD service."""

from sqlalchemy import select
from sqlalchemy.ext.asyncio import AsyncSession
from sqlalchemy.orm import selectinload

from app.models import PriceAlert, PriceAlertLog
from app.schemas.alert import PriceAlertCreate, PriceAlertUpdate


async def list_alerts(db: AsyncSession) -> list[PriceAlert]:
    stmt = select(PriceAlert).order_by(PriceAlert.created_at.desc())
    return list((await db.execute(stmt)).scalars().all())


async def get_alert(db: AsyncSession, alert_id: int) -> PriceAlert | None:
    return await db.get(PriceAlert, alert_id)


async def create_alert(db: AsyncSession, payload: PriceAlertCreate) -> PriceAlert:
    obj = PriceAlert(**payload.model_dump())
    db.add(obj)
    await db.flush()
    return obj


async def update_alert(
    db: AsyncSession, alert_id: int, payload: PriceAlertUpdate
) -> PriceAlert | None:
    obj = await db.get(PriceAlert, alert_id)
    if obj is None:
        return None
    data = payload.model_dump(exclude_unset=True)
    for key, value in data.items():
        setattr(obj, key, value)
    await db.flush()
    return obj


async def delete_alert(db: AsyncSession, alert_id: int) -> bool:
    obj = await db.get(PriceAlert, alert_id)
    if obj is None:
        return False
    await db.delete(obj)
    return True


async def list_alert_logs(db: AsyncSession, alert_id: int) -> list[PriceAlertLog]:
    stmt = (
        select(PriceAlertLog)
        .options(selectinload(PriceAlertLog.store))
        .where(PriceAlertLog.alert_id == alert_id)
        .order_by(PriceAlertLog.created_at.desc())
    )
    return list((await db.execute(stmt)).scalars().all())
