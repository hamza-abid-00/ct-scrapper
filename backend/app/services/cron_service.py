"""Cron schedule CRUD and next-run computation."""

from datetime import datetime, timezone

from croniter import croniter
from sqlalchemy import select
from sqlalchemy.ext.asyncio import AsyncSession

from app.models import CronSchedule
from app.schemas.cron import CronScheduleCreate, CronScheduleUpdate


def compute_next_run(cron_expression: str, base: datetime | None = None) -> datetime:
    base = base or datetime.now(timezone.utc)
    return croniter(cron_expression, base).get_next(datetime)


async def list_schedules(db: AsyncSession) -> list[CronSchedule]:
    stmt = select(CronSchedule).order_by(CronSchedule.is_active.desc(), CronSchedule.name.asc())
    return list((await db.execute(stmt)).scalars().all())


async def get_schedule(db: AsyncSession, schedule_id: int) -> CronSchedule | None:
    return await db.get(CronSchedule, schedule_id)


async def create_schedule(db: AsyncSession, payload: CronScheduleCreate) -> CronSchedule:
    obj = CronSchedule(**payload.model_dump())
    obj.next_run_at = compute_next_run(obj.cron_expression)
    db.add(obj)
    await db.flush()
    return obj


async def update_schedule(
    db: AsyncSession, schedule_id: int, payload: CronScheduleUpdate
) -> CronSchedule | None:
    obj = await db.get(CronSchedule, schedule_id)
    if obj is None:
        return None
    data = payload.model_dump(exclude_unset=True)
    for key, value in data.items():
        setattr(obj, key, value)
    if obj.cron_expression and (obj.is_active is None or obj.is_active):
        obj.next_run_at = compute_next_run(obj.cron_expression)
    await db.flush()
    return obj


async def toggle_schedule(db: AsyncSession, schedule_id: int) -> CronSchedule | None:
    obj = await db.get(CronSchedule, schedule_id)
    if obj is None:
        return None
    obj.is_active = not obj.is_active
    if obj.is_active:
        obj.next_run_at = compute_next_run(obj.cron_expression)
    await db.flush()
    return obj


async def delete_schedule(db: AsyncSession, schedule_id: int) -> bool:
    obj = await db.get(CronSchedule, schedule_id)
    if obj is None:
        return False
    await db.delete(obj)
    return True
