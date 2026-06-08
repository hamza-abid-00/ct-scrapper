"""Trigger a scrape inline, bypassing Celery.

Used when the Redis/Celery worker isn't running (e.g. during local dev or
demos). Creates a ``ScrapeJob`` row, runs the scrape synchronously inside an
asyncio event loop, and prints the final summary. The job row gets updated
by ``app.scraper.runner.run_scrape`` exactly the way the worker would.
"""

from __future__ import annotations

import asyncio
import sys


async def main() -> int:
    from app.db.session import AsyncSessionLocal
    from app.models import ScrapeJob
    from app.models.scrape_job import ScrapeJobStatus, ScrapeJobTrigger
    from app.scraper.runner import run_scrape

    async with AsyncSessionLocal() as db:
        job = ScrapeJob(
            status=ScrapeJobStatus.PENDING,
            trigger=ScrapeJobTrigger.MANUAL,
            triggered_by="inproc-cli",
            notes="Triggered via scripts/run_scrape_inproc.py",
        )
        db.add(job)
        await db.commit()
        await db.refresh(job)
        job_id = job.id

    print(f"[inproc] Created scrape job #{job_id}", flush=True)
    summary = await run_scrape(job_id)
    print(f"[inproc] Job #{job_id} finished: {summary}", flush=True)
    return 0


if __name__ == "__main__":
    sys.exit(asyncio.run(main()))
