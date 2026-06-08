"""Price alert endpoints."""

from typing import Annotated

from fastapi import APIRouter, Depends, HTTPException
from sqlalchemy.ext.asyncio import AsyncSession

from app.api.deps import get_db, require_api_key
from app.schemas.alert import (
    PriceAlertCreate,
    PriceAlertLogRead,
    PriceAlertRead,
    PriceAlertUpdate,
)
from app.schemas.common import MessageResponse
from app.schemas.product import StoreSummary
from app.services import alert_service

router = APIRouter(prefix="/alerts", tags=["alerts"], dependencies=[Depends(require_api_key)])


@router.get("", response_model=list[PriceAlertRead])
async def list_alerts(db: Annotated[AsyncSession, Depends(get_db)]):
    return await alert_service.list_alerts(db)


@router.post("/evaluate", response_model=MessageResponse)
async def evaluate_alerts_now(db: Annotated[AsyncSession, Depends(get_db)]):
    """Run the alert engine immediately against the latest prices.

    Returns how many notification emails were dispatched. Useful for testing
    alerts without waiting for the next scheduled scrape.
    """

    from app.alerts.engine import evaluate_alerts_for_job

    dispatched = await evaluate_alerts_for_job(db)
    return MessageResponse(message=f"Evaluated alerts — {dispatched} notification(s) sent.")


@router.post("", response_model=PriceAlertRead, status_code=201)
async def create_alert(payload: PriceAlertCreate, db: Annotated[AsyncSession, Depends(get_db)]):
    obj = await alert_service.create_alert(db, payload)
    await db.commit()
    await db.refresh(obj)
    return obj


@router.put("/{alert_id}", response_model=PriceAlertRead)
async def update_alert(
    alert_id: int,
    payload: PriceAlertUpdate,
    db: Annotated[AsyncSession, Depends(get_db)],
):
    obj = await alert_service.update_alert(db, alert_id, payload)
    if obj is None:
        raise HTTPException(status_code=404, detail="Alert not found.")
    await db.commit()
    await db.refresh(obj)
    return obj


@router.delete("/{alert_id}", response_model=MessageResponse)
async def delete_alert(alert_id: int, db: Annotated[AsyncSession, Depends(get_db)]):
    ok = await alert_service.delete_alert(db, alert_id)
    if not ok:
        raise HTTPException(status_code=404, detail="Alert not found.")
    await db.commit()
    return MessageResponse(message="Alert deleted.")


@router.get("/{alert_id}/logs", response_model=list[PriceAlertLogRead])
async def list_alert_logs(alert_id: int, db: Annotated[AsyncSession, Depends(get_db)]):
    logs = await alert_service.list_alert_logs(db, alert_id)
    return [
        PriceAlertLogRead(
            id=log.id,
            alert_id=log.alert_id,
            store=StoreSummary.model_validate(log.store),
            triggered_price=log.triggered_price,
            sent_at=log.sent_at,
            delivery_status=log.delivery_status,
            error_message=log.error_message,
            created_at=log.created_at,
        )
        for log in logs
    ]
