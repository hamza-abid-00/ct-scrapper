"""Price alert evaluation engine.

Runs after each scrape: walks every active alert, evaluates per-store prices
against the alert's min/max range, and sends emails for any matches that have
not already been notified within the configured cooldown window.
"""

from __future__ import annotations

from datetime import datetime, timedelta, timezone

from sqlalchemy import and_, select
from sqlalchemy.ext.asyncio import AsyncSession
from sqlalchemy.orm import selectinload

from app.core.config import settings
from app.core.logging import get_logger
from app.models import PriceAlert, PriceAlertLog, Product, ProductPrice
from app.alerts.email import send_alert_email

log = get_logger(__name__)


async def evaluate_alerts_for_job(db: AsyncSession) -> int:
    """Evaluate all active alerts. Returns the number of emails dispatched."""

    cooldown_cutoff = datetime.now(timezone.utc) - timedelta(hours=settings.alert_cooldown_hours)

    stmt = (
        select(PriceAlert)
        .options(selectinload(PriceAlert.product))
        .where(PriceAlert.is_active.is_(True))
    )
    alerts = list((await db.execute(stmt)).scalars().all())
    dispatched = 0

    for alert in alerts:
        product: Product | None = alert.product
        if product is None or product.is_hidden:
            continue

        price_stmt = (
            select(ProductPrice)
            .options(selectinload(ProductPrice.store))
            .where(
                and_(
                    ProductPrice.product_id == alert.product_id,
                    ProductPrice.price >= alert.min_price,
                    ProductPrice.price <= alert.max_price,
                )
            )
        )
        candidate_prices = list((await db.execute(price_stmt)).scalars().all())

        for price_row in candidate_prices:
            existing = (
                await db.execute(
                    select(PriceAlertLog).where(
                        and_(
                            PriceAlertLog.alert_id == alert.id,
                            PriceAlertLog.store_id == price_row.store_id,
                            PriceAlertLog.triggered_price == price_row.price,
                            PriceAlertLog.created_at >= cooldown_cutoff,
                        )
                    )
                )
            ).scalars().first()
            if existing is not None:
                continue

            log_row = PriceAlertLog(
                alert_id=alert.id,
                store_id=price_row.store_id,
                triggered_price=price_row.price,
            )
            db.add(log_row)
            await db.flush()

            try:
                await send_alert_email(
                    to_email=alert.email,
                    subject=f"Price alert: {product.name} at ${price_row.price}",
                    product_name=product.name,
                    sku=product.sku,
                    store_name=price_row.store.name,
                    store_city=price_row.store.city,
                    price=str(price_row.price),
                    min_price=str(alert.min_price),
                    max_price=str(alert.max_price),
                    product_url=product.product_url,
                )
                log_row.sent_at = datetime.now(timezone.utc)
                log_row.delivery_status = "sent"
                alert.last_triggered_at = log_row.sent_at
                dispatched += 1
            except Exception as exc:
                log_row.delivery_status = "failed"
                log_row.error_message = str(exc)[:1000]
                log.error("alert_email_failed", alert_id=alert.id, error=str(exc))

            await db.flush()

    await db.commit()
    return dispatched
