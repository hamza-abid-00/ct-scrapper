"""Quick smoke test for the new multi-store phase-2 walk.

Walks 1 category, 2 pages, across 2 stores. Counts product yields vs price
updates so you can eyeball that phase 2 is actually emitting per-store
prices. Does NOT write to the DB — uses the generator directly.
"""

from __future__ import annotations

import asyncio


async def main() -> None:
    from app.scraper.canadian_tire import scrape_canadian_tire
    from app.scraper.models import ScrapedProduct, ScrapedStorePriceUpdate

    errors: list[str] = []
    products = 0
    price_updates = 0
    seen_stores: set[str] = set()

    async for stores, event in scrape_canadian_tire(
        max_stores=2,
        max_pages_per_category=2,
        category_codes=["DC0000607"],  # Pet Care
        errors=errors,
    ):
        if isinstance(event, ScrapedProduct):
            products += 1
            if event.prices:
                seen_stores.add(event.prices[0].store_number)
        elif isinstance(event, ScrapedStorePriceUpdate):
            price_updates += 1
            seen_stores.add(event.price.store_number)

    print(f"products yielded  : {products}")
    print(f"price updates     : {price_updates}")
    print(f"distinct stores   : {sorted(seen_stores)}")
    print(f"fetch errors      : {len(errors)}")
    for e in errors[:5]:
        print(f"  - {e}")


if __name__ == "__main__":
    asyncio.run(main())
