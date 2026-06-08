"""Orchestrates a full scrape run and updates the ``scrape_jobs`` row."""

from __future__ import annotations

import traceback
from datetime import datetime, timezone

from app.core.logging import get_logger
from app.db.session import AsyncSessionLocal
from app.models import ScrapeJob
from app.models.scrape_job import ScrapeJobStatus
from app.scraper.canadian_tire import scrape_canadian_tire
from app.scraper.models import ScrapedProduct, ScrapedStorePriceUpdate
from app.scraper.persist import (
    upsert_prices,
    upsert_product,
    upsert_single_price,
    upsert_stores,
)

log = get_logger(__name__)


async def run_scrape(job_id: int) -> dict[str, int]:
    """Execute a scrape for the given job id and return summary stats."""

    summary = {"products": 0, "stores": 0, "prices": 0, "errors": 0}
    error_messages: list[str] = []
    # The scraper appends category / request-level failures here so we can
    # surface them on the job row instead of silently marking the run a
    # success when, say, DNS dies mid-walk.
    fetch_errors: list[str] = []

    async with AsyncSessionLocal() as db:
        job = await db.get(ScrapeJob, job_id)
        if job is None:
            log.error("scrape_job_missing", job_id=job_id)
            return summary

        job.status = ScrapeJobStatus.RUNNING
        job.started_at = datetime.now(timezone.utc)
        await db.commit()

    # Phase-2 needs to translate SKUs and store_numbers into IDs without going
    # back to the DB on every yield. Both maps fill incrementally as phase 1
    # persists rows.
    store_map: dict[str, int] = {}
    sku_to_id: dict[str, int] = {}

    try:
        seen_stores = False

        async for stores, event in scrape_canadian_tire(errors=fetch_errors):
            if not seen_stores:
                async with AsyncSessionLocal() as db:
                    store_map = await upsert_stores(db, stores)
                    await db.commit()
                summary["stores"] = len(store_map)
                seen_stores = True

            if isinstance(event, ScrapedProduct):
                try:
                    async with AsyncSessionLocal() as db:
                        pid = await upsert_product(db, event)
                        n = await upsert_prices(db, pid, event.prices, store_map)
                        await db.commit()
                    sku_to_id[event.sku] = pid
                    summary["products"] += 1
                    summary["prices"] += n
                except Exception as exc:
                    summary["errors"] += 1
                    error_messages.append(f"{event.sku}: {exc}")
                    log.warning("product_persist_failed", sku=event.sku, error=str(exc))

            elif isinstance(event, ScrapedStorePriceUpdate):
                store_id = store_map.get(event.price.store_number)
                product_id = sku_to_id.get(event.sku)
                if store_id is None or product_id is None:
                    # Either store wasn't persisted (shouldn't happen — phase
                    # 2 only walks stores that were in the locator) or the SKU
                    # never made it to phase 1's seen_skus. Either way, skip.
                    continue
                try:
                    async with AsyncSessionLocal() as db:
                        await upsert_single_price(db, product_id, store_id, event.price)
                        await db.commit()
                    summary["prices"] += 1
                except Exception as exc:
                    summary["errors"] += 1
                    error_messages.append(
                        f"price_update {event.sku}@{event.price.store_number}: {exc}"
                    )
                    log.warning(
                        "price_update_failed",
                        sku=event.sku,
                        store=event.price.store_number,
                        error=str(exc),
                    )

        # Fold scraper-side failures (DNS, blocked categories, etc.) into the
        # summary so the job row reflects reality instead of just product-persist
        # exceptions.
        if fetch_errors:
            summary["errors"] += len(fetch_errors)
            error_messages.extend(fetch_errors)
            log.warning("scraper_fetch_errors", count=len(fetch_errors))

        # Run alert evaluation now that fresh prices are persisted.
        try:
            from app.alerts.engine import evaluate_alerts_for_job

            async with AsyncSessionLocal() as db:
                triggered = await evaluate_alerts_for_job(db)
            log.info("alerts_evaluated", triggered=triggered)
        except Exception as exc:
            log.error("alerts_evaluation_failed", error=str(exc), tb=traceback.format_exc())
            error_messages.append(f"alerts_eval: {exc}")
            summary["errors"] += 1

        final_status = _decide_status(summary)
        await _finalise_job(job_id, final_status, summary, error_messages)
        return summary

    except Exception as exc:
        tb = traceback.format_exc()
        log.error("scrape_failed", error=str(exc), tb=tb)
        error_messages.append(str(exc))
        summary["errors"] += 1
        if fetch_errors:
            summary["errors"] += len(fetch_errors)
            error_messages.extend(fetch_errors)
        await _finalise_job(job_id, ScrapeJobStatus.FAILED, summary, error_messages)
        return summary


def _decide_status(summary: dict[str, int]) -> ScrapeJobStatus:
    """Map a run's counters to its final status.

    - ``FAILED``  — nothing got persisted; the run is useless.
    - ``PARTIAL`` — some products persisted but at least one error occurred.
    - ``SUCCESS`` — every page fetched and every product persisted cleanly.
    """

    if summary.get("products", 0) == 0:
        return ScrapeJobStatus.FAILED
    if summary.get("errors", 0) > 0:
        return ScrapeJobStatus.PARTIAL
    return ScrapeJobStatus.SUCCESS


async def _finalise_job(
    job_id: int,
    status: ScrapeJobStatus,
    summary: dict[str, int],
    error_messages: list[str],
) -> None:
    async with AsyncSessionLocal() as db:
        job = await db.get(ScrapeJob, job_id)
        if job is None:
            return
        job.status = status
        job.completed_at = datetime.now(timezone.utc)
        job.total_products = summary.get("products", 0)
        job.total_stores = summary.get("stores", 0)
        job.total_prices = summary.get("prices", 0)
        job.error_count = summary.get("errors", 0)
        if error_messages:
            job.error_log = "\n".join(error_messages[:200])
        await db.commit()
