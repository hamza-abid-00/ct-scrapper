"""Canadian Tire scraper — real API integration.

Uses canadiantire.ca's public XHR endpoints behind their Azure API Management
gateway (which their own SPA also hits). The Akamai bot-manager is bypassed
by impersonating Chrome's TLS fingerprint via ``curl_cffi`` (see
``http_client.py``).

Endpoints used:
- Stores list:   /api/v1/store/v2/stores?maxCount=N&language=en_CA&banner=CTR
- Categories:    /api/v1/category/api/v1/categories?lang=en_CA&level=2
- Product search /api/v1/search/v2/search?store={storeNumber}&categoryCode=...

The same `search` endpoint returns store-specific prices when called with
``store=<storeNumber>``. The scrape walks every top-level category, then every
subcategory, paginating until the API returns no more results — this yields
the full catalog (millions of SKUs across all departments).
"""

from __future__ import annotations

import re
from collections.abc import AsyncIterator
from decimal import Decimal
from typing import Any

from app.core.config import settings
from app.core.logging import get_logger
from app.scraper.http_client import ScraperHttpClient
from app.scraper.models import (
    ProductType,
    ScrapedPrice,
    ScrapedProduct,
    ScrapedStore,
    ScrapedStorePriceUpdate,
)
from app.scraper.sku import normalize_sku

ScrapeEvent = ScrapedProduct | ScrapedStorePriceUpdate

log = get_logger(__name__)

PRICE_RE = re.compile(r"[-+]?\d*\.?\d+")


# ---------------------------------------------------------------------------
# Configuration — tuneable per run. ``None`` means "until the API stops
# returning more". Override via env vars / CLI if you need to throttle.
# ---------------------------------------------------------------------------

# Maximum number of physical stores to fetch from the locator. The scraper
# walks each category once for the primary store (phase 1), then re-walks
# them once per additional store to harvest per-store pricing (phase 2).
# The merged locator (pricing API + store sitemap) surfaces the full national
# network (~780 stores). ``None`` covers them all; override via
# ``SCRAPER_MAX_STORES`` to scope a run.
DEFAULT_MAX_STORES: int | None = settings.scraper_max_stores

# Top-level categories to walk. Empty list means "all that the API returns".
DEFAULT_CATEGORY_CODES: list[str] = []

# Which product types to persist. The business only cares about Clearance and
# Sale SKUs — everything else (``regular`` priced items) is dropped at the
# scraper boundary so we never spend phase-2 budget enriching them either.
DEFAULT_PRODUCT_TYPE_FILTER: frozenset[ProductType] = frozenset({"clearance", "sale"})

# Products per category page.
PAGE_SIZE = 100

# Maximum pages per category. ``None`` = walk until the API returns an empty
# page (i.e. the full catalog). The previous default of 2 only ever yielded
# ~48 products per category which is why the catalog looked tiny.
DEFAULT_MAX_PAGES_PER_CATEGORY: int | None = None

# Absolute hard-stop in case the API loops forever; matches what the CT site
# itself enforces (3000 pages × 100 = 300k products per category, more than
# any real department).
PAGE_CEILING = 3000

# Loop-detection threshold. CT's search endpoint doesn't reliably return a
# ``pagination.totalPages`` and ``len(products) < PAGE_SIZE`` only fires on
# the very last page — after which the API silently keeps recycling the same
# SKUs. If this many consecutive pages all contribute zero new SKUs (phase 1)
# or zero matching SKUs (phase 2), we treat the category as exhausted.
PAGE_DEAD_STREAK_LIMIT = 3

# Phase-2 batch pricing. Instead of re-paginating the whole catalog per store,
# we POST the SKUs discovered in phase 1 to CT's PriceAvailability endpoint —
# the same one the product page uses — which returns per-store price + sale
# flag for a batch of product codes in a single request. The endpoint hard-
# caps the response at 41 products, so we send 40 at a time.
PRICE_AVAILABILITY_PATH = "/api/v1/product/api/v1/product/product/PriceAvailability"
PRICE_BATCH_SIZE = 40


# ---------------------------------------------------------------------------
# Helpers
# ---------------------------------------------------------------------------

def _to_decimal(value: Any) -> Decimal | None:
    if value is None:
        return None
    if isinstance(value, (int, float, Decimal)):
        try:
            return Decimal(str(value))
        except Exception:
            return None
    if isinstance(value, str):
        match = PRICE_RE.search(value.replace(",", ""))
        if match:
            try:
                return Decimal(match.group(0))
            except Exception:
                return None
    return None


def _extract_price(price_obj: Any) -> Decimal | None:
    """Pull a sensible scalar price out of CT's ``{value, minPrice, maxPrice}``."""

    if price_obj is None:
        return None
    if isinstance(price_obj, (int, float, str)):
        return _to_decimal(price_obj)
    if isinstance(price_obj, dict):
        for key in ("value", "minPrice", "maxPrice"):
            v = _to_decimal(price_obj.get(key))
            if v is not None:
                return v
    return None


def _absolute_url(path: str | None) -> str | None:
    if not path:
        return None
    if path.startswith("http"):
        return path
    return f"{settings.scraper_base_url}{path}"


def _classify_product_type(item: dict, on_sale: bool) -> ProductType:
    """Decide if a search-result item is clearance / sale / regular.

    Canadian Tire flags clearance via ``badges`` / ``displayBadges`` /
    ``productStatus`` containing the literal word "clearance". Sale items are
    anything else with ``originalPrice > currentPrice`` (i.e. ``on_sale``).
    """

    def _contains_clearance(value: Any) -> bool:
        if not value:
            return False
        if isinstance(value, str):
            return "clearance" in value.lower()
        if isinstance(value, dict):
            return any(_contains_clearance(v) for v in value.values())
        if isinstance(value, (list, tuple)):
            return any(_contains_clearance(v) for v in value)
        return False

    for key in ("badges", "displayBadges", "productStatus", "badge", "labels"):
        if _contains_clearance(item.get(key)):
            return "clearance"
    # CT also marks clearance via priceMessage containing "Clearance".
    if _contains_clearance(item.get("priceMessage")):
        return "clearance"

    if on_sale:
        return "sale"
    return "regular"


# ---------------------------------------------------------------------------
# Store discovery
# ---------------------------------------------------------------------------

# The pricing API's store directory only surfaces ~48 (mostly flagship)
# CTR stores. The full national network (~780 live stores) is published in
# CT's XML store sitemap, and the same ``search`` endpoint returns per-store
# pricing for every one of them. We merge the two: rich metadata (geo,
# address, postal) from the API where available, full coverage from the
# sitemap everywhere else.
STORE_SITEMAP_PATH = "/sitemap_Store-en_CA-CAD.xml"
_LOC_RE = re.compile(r"<loc>([^<]+)</loc>")
_STORE_URL_RE = re.compile(r"/store-details/([a-z]{2})/(.*?)-(\d{1,4})\.html?", re.IGNORECASE)


def _norm_store_num(raw: Any) -> str:
    """Canonical store number — strip whitespace and leading zeros.

    The pricing API and existing ``stores`` rows use unpadded numbers
    (``11``, ``64``), so we normalise sitemap codes (``0011``) to match and
    avoid duplicate store rows / store_map misses.
    """

    s = str(raw or "").strip()
    return str(int(s)) if s.isdigit() else s


async def fetch_store_locator(
    client: ScraperHttpClient, max_stores: int | None = DEFAULT_MAX_STORES
) -> list[ScrapedStore]:
    """Return the full Canadian Tire store network.

    Merges the pricing API's directory (≈48 stores, rich metadata) with the
    store sitemap (≈780 stores, full coverage). API stores come first so the
    phase-1 "primary store" is a well-stocked flagship. ``max_stores=None``
    returns the entire merged network.
    """

    api_stores = await _fetch_api_stores(client, max_stores=max_stores)
    sitemap_stores = await fetch_store_sitemap(client)

    merged: dict[str, ScrapedStore] = {}
    for s in api_stores:  # richer metadata wins
        merged[s.store_number] = s
    for s in sitemap_stores:
        merged.setdefault(s.store_number, s)

    stores = list(merged.values())
    if not stores:
        log.warning("store_locator_unreachable", reason="empty_response")
        stores = _fallback_stores()

    log.info(
        "store_locator_merged",
        api=len(api_stores),
        sitemap=len(sitemap_stores),
        total=len(stores),
    )
    return stores if max_stores is None else stores[:max_stores]


async def _fetch_api_stores(
    client: ScraperHttpClient, max_stores: int | None = DEFAULT_MAX_STORES
) -> list[ScrapedStore]:
    """The ~48 flagship stores the pricing API exposes, with full metadata."""

    request_count = 2000 if max_stores is None else max(max_stores * 4, 20)
    payload = await client.get_json(
        "/api/v1/store/v2/stores",
        params={"maxCount": request_count, "language": "en_CA", "banner": "CTR"},
    )

    def _name_of(obj: Any) -> str | None:
        if isinstance(obj, dict):
            return obj.get("name") or obj.get("displayName") or None
        if isinstance(obj, str):
            return obj
        return None

    stores: list[ScrapedStore] = []
    if isinstance(payload, dict):
        for item in payload.get("stores") or []:
            store_id = _norm_store_num(item.get("id") or item.get("storeNumber"))
            if not store_id:
                continue
            address = item.get("address") or {}
            town = address.get("town") or address.get("line2")
            city = _name_of(address.get("city")) or town
            province = (
                _name_of(address.get("region"))
                or _name_of(address.get("province"))
                or address.get("regionName")
            )
            geo = item.get("geoPoint") or {}
            store_name = item.get("name") or city or f"Store {store_id}"
            stores.append(
                ScrapedStore(
                    store_number=store_id,
                    name=store_name,
                    city=city,
                    province=province,
                    address=address.get("line1") or address.get("street"),
                    postal_code=address.get("postalCode"),
                    latitude=geo.get("latitude") if isinstance(geo, dict) else None,
                    longitude=geo.get("longitude") if isinstance(geo, dict) else None,
                )
            )
    return stores


async def fetch_store_sitemap(client: ScraperHttpClient) -> list[ScrapedStore]:
    """Parse CT's XML store sitemap into the full live-store network.

    Each ``<loc>`` is a store-details URL of the form
    ``/en/store-details/{prov}/{city-slug}-{prov}-{num}.html``. Test stores
    and malformed (province-less) entries are skipped. City/province are
    derived from the slug; the API merge later enriches the flagship subset.
    """

    xml = await client.get_text(STORE_SITEMAP_PATH)
    if not xml:
        log.warning("store_sitemap_unreachable")
        return []

    stores: list[ScrapedStore] = []
    seen: set[str] = set()
    for url in _LOC_RE.findall(xml):
        m = _STORE_URL_RE.search(url)
        if not m:
            continue
        prov, slug, num = m.group(1).upper(), m.group(2), m.group(3)
        if "test-store" in slug.lower() or "not-a-live-store" in slug.lower():
            continue
        store_number = _norm_store_num(num)
        if not store_number or store_number in seen:
            continue
        seen.add(store_number)
        # Drop a trailing province code from the slug → readable city/name.
        city_slug = re.sub(rf"-{prov}$", "", slug, flags=re.IGNORECASE)
        name = city_slug.replace("-", " ").strip().title() or f"Store {store_number}"
        stores.append(
            ScrapedStore(
                store_number=store_number,
                name=name,
                city=name,
                province=prov,
            )
        )
    return stores


def _fallback_stores() -> list[ScrapedStore]:
    """Hard-coded list of common stores used if the locator API fails."""

    return [
        ScrapedStore(store_number="0064", name="Toronto Yonge", city="Toronto", province="ON"),
        ScrapedStore(store_number="0140", name="Mississauga Hwy 10", city="Mississauga", province="ON"),
        ScrapedStore(store_number="0252", name="Vancouver Grandview", city="Vancouver", province="BC"),
        ScrapedStore(store_number="0322", name="Calgary Deerfoot", city="Calgary", province="AB"),
        ScrapedStore(store_number="0467", name="Montreal Anjou", city="Montreal", province="QC"),
    ]


# ---------------------------------------------------------------------------
# Category discovery
# ---------------------------------------------------------------------------

async def fetch_categories(client: ScraperHttpClient, level: int = 5) -> list[dict]:
    """Walk the category tree and return ``[{code, name, url}, ...]``.

    ``level=5`` retrieves the deepest leaf categories the CT API will expose;
    walking leaves (instead of top-level departments) gives much higher SKU
    coverage because the search endpoint paginates per-leaf.
    """

    payload = await client.get_json(
        "/api/v1/category/api/v1/categories",
        params={"lang": "en_CA", "level": level, "includeRelatedCategories": "false"},
    )

    categories: list[dict] = []

    def _walk(node: Any) -> None:
        if not isinstance(node, dict):
            return
        code = node.get("code") or node.get("id")
        name = node.get("name")
        if code and name:
            categories.append({"code": code, "name": name, "url": node.get("url")})
        for child in node.get("subCategories") or node.get("categories") or []:
            _walk(child)

    if isinstance(payload, dict):
        for cat in payload.get("categories") or []:
            _walk(cat)

    # Deduplicate by code while preserving order.
    seen: set[str] = set()
    deduped: list[dict] = []
    for cat in categories:
        if cat["code"] in seen:
            continue
        seen.add(cat["code"])
        deduped.append(cat)
    return deduped


# ---------------------------------------------------------------------------
# Product search
# ---------------------------------------------------------------------------

async def _search_category_page(
    client: ScraperHttpClient,
    store_number: str,
    category_code: str,
    page: int,
    referer: str | None = None,
) -> dict | None:
    extra_headers: dict[str, str] = {
        "count": str(PAGE_SIZE),
        "pageType": "category",
    }
    if referer:
        extra_headers["Referer"] = referer

    return await client.get_json(
        "/api/v1/search/v2/search",
        params={
            "store": store_number,
            "lang": "en_CA",
            "categoryCode": category_code,
            "page": page,
            "count": PAGE_SIZE,
            "pageType": "category",
        },
        extra_headers=extra_headers,
    )


def _parse_product_from_search(item: dict, category_name: str | None) -> ScrapedProduct | None:
    """Map one CT search result item to a :class:`ScrapedProduct` (no prices).

    Prefers ``skuId`` (already formatted as ``XXX-XXXX-X`` with CT's real
    check digit) over ``code`` (raw catalog code like ``1426604P``).
    """

    raw_sku = (item.get("skuId") or item.get("code") or "").strip()
    sku = normalize_sku(raw_sku)
    if not sku:
        return None

    title = item.get("title") or f"SKU {sku}"
    brand_obj = item.get("brand")
    brand = brand_obj.get("label") if isinstance(brand_obj, dict) else brand_obj

    images = item.get("images") or []
    image_url = None
    if images and isinstance(images, list):
        first = images[0]
        image_url = first.get("url") if isinstance(first, dict) else None

    crumbs = item.get("breadcrumbList") or []
    cat_name = category_name
    if crumbs and isinstance(crumbs, list):
        last_crumb = crumbs[-1]
        if isinstance(last_crumb, dict):
            cat_name = last_crumb.get("name") or cat_name

    feature_bullets = item.get("featureBullets") or []
    description = "\n".join(
        b for b in feature_bullets if isinstance(b, str)
    ) if feature_bullets else None

    return ScrapedProduct(
        sku=sku,
        name=title,
        category=cat_name,
        brand=brand,
        description=description,
        image_url=image_url,
        product_url=_absolute_url(item.get("url")),
        prices=[],
    )


def _to_pcode(raw_code: str | None, sku: str) -> str | None:
    """Derive CT's product code (e.g. ``0376236P``) for PriceAvailability.

    The search result's raw ``code`` is already a product code; otherwise we
    fall back to the formatted SKU (``037-6236-8`` → first 7 digits + ``P``,
    dropping the trailing check digit).
    """

    for src in (raw_code, sku):
        digits = re.sub(r"[^0-9]", "", str(src or ""))
        if len(digits) >= 7:
            return digits[:7] + "P"
    return None


async def fetch_price_availability(
    client: ScraperHttpClient, store_number: str, pcodes: list[str]
) -> dict[str, dict]:
    """Batch per-store price lookup. Returns ``{product_code: price_item}``.

    POSTs up to :data:`PRICE_BATCH_SIZE` product codes to CT's
    PriceAvailability endpoint with ``storeId`` so the returned
    ``currentPrice`` / ``originalPrice`` / ``isOnSale`` reflect that store.
    """

    if not pcodes:
        return {}
    payload = await client.post_json(
        PRICE_AVAILABILITY_PATH,
        json_body={"products": [{"code": c} for c in pcodes]},
        params={"lang": "en_CA", "storeId": store_number},
    )
    out: dict[str, dict] = {}
    if isinstance(payload, dict):
        for item in payload.get("products") or []:
            if isinstance(item, dict) and item.get("code"):
                out[item["code"]] = item
    return out


# ---------------------------------------------------------------------------
# Top-level orchestrator
# ---------------------------------------------------------------------------

async def scrape_canadian_tire(
    max_stores: int | None = DEFAULT_MAX_STORES,
    max_pages_per_category: int | None = DEFAULT_MAX_PAGES_PER_CATEGORY,
    category_codes: list[str] | None = None,
    product_types: frozenset[ProductType] | None = DEFAULT_PRODUCT_TYPE_FILTER,
    errors: list[str] | None = None,
) -> AsyncIterator[tuple[list[ScrapedStore], ScrapeEvent]]:
    """Stream catalog products and per-store prices.

    Phase 1: walk every category once for the *primary* store. Each unique
    SKU is yielded as a :class:`ScrapedProduct` with its primary-store price
    embedded — the runner upserts the product + first price row.

    Phase 2: walk every category once per *additional* store. For each item
    already seen in phase 1, yield a :class:`ScrapedStorePriceUpdate` — the
    runner upserts a single ``product_prices`` row keyed on
    ``(product_id, store_id)``. Items that didn't appear in phase 1 are
    skipped (they'd be products only carried by a regional store; we'd need
    a phase-1 backfill, out of scope for now).

    ``errors``: optional mutable list the caller can pass in to receive
    category- and request-level failures (e.g. DNS resolution failure, blocked
    edges, persistently non-200 responses). The caller decides PARTIAL vs
    SUCCESS based on the count and writes the messages to
    ``scrape_jobs.error_log``.

    Set ``max_pages_per_category`` to a small int (e.g. ``5``) to do a smoke
    test; leave it ``None`` for a real run. Set ``max_stores=1`` to skip
    phase 2 entirely (single-store run).

    ``product_types`` restricts which SKUs are persisted (and therefore which
    SKUs phase 2 will re-price). Defaults to clearance + sale only — pass
    ``None`` to disable the filter and keep regular-priced items too.
    """

    type_filter = product_types if product_types is not None else None

    def _record(msg: str) -> None:
        if errors is not None:
            errors.append(msg)

    async with ScraperHttpClient() as client:
        stores = await fetch_store_locator(client, max_stores=max_stores)
        log.info("scraper_stores_loaded", count=len(stores))
        if not stores:
            log.error("scraper_no_stores")
            _record("store_locator: no stores returned")
            return

        if category_codes:
            categories = [{"code": c, "name": c, "url": None} for c in category_codes]
        else:
            categories = await fetch_categories(client)
            log.info("scraper_categories_loaded", count=len(categories))
            if not categories:
                _record("categories: empty category tree returned")

        primary_store = stores[0]
        seen_skus: set[str] = set()
        # sku -> CT product code, captured in phase 1 so phase 2 can batch-
        # price every discovered SKU via the PriceAvailability endpoint.
        sku_pcodes: dict[str, str] = {}
        total_yielded = 0

        for cat in categories:
            log.info("scraper_category_start", category=cat.get("name"), code=cat.get("code"))
            referer = _absolute_url(cat.get("url")) or settings.scraper_base_url
            cat_label = cat.get("name") or cat.get("code") or "<unknown>"
            cat_products_before = len(seen_skus)
            # Track every raw SKU we've seen from CT for this category so we
            # can detect when pagination starts cycling duplicates. The
            # type-filter (clearance/sale only) means ``seen_skus`` doesn't
            # grow on regular-heavy pages — we use raw_seen instead.
            raw_seen: set[str] = set()
            dead_streak = 0

            page = 1
            page_cap = max_pages_per_category or PAGE_CEILING
            while page <= page_cap:
                payload = await _search_category_page(
                    client, primary_store.store_number, cat["code"], page, referer=referer
                )
                if not isinstance(payload, dict):
                    # `_search_category_page` returns None after exhausting
                    # retries (DNS / non-200 / Akamai block). Page 1 means the
                    # whole category is unreachable; later pages mean a partial
                    # scrape — both are real errors worth surfacing.
                    if page == 1:
                        _record(f"category_fetch_failed: {cat_label} ({cat['code']})")
                    else:
                        _record(
                            f"category_truncated: {cat_label} ({cat['code']}) "
                            f"after page {page - 1}"
                        )
                    break
                products = payload.get("products") or []
                if not products:
                    break

                new_raw_this_page = 0
                for item in products:
                    if not isinstance(item, dict):
                        continue
                    sp = _parse_product_from_search(item, cat.get("name"))
                    if sp is None:
                        continue
                    if sp.sku not in raw_seen:
                        raw_seen.add(sp.sku)
                        new_raw_this_page += 1
                    if sp.sku in seen_skus:
                        continue

                    primary_price = _extract_price(item.get("currentPrice"))
                    primary_regular = _extract_price(item.get("originalPrice"))
                    on_sale = (
                        primary_regular is not None
                        and primary_price is not None
                        and primary_regular > primary_price
                    )

                    sp.product_type = _classify_product_type(item, on_sale)

                    # Business rule: only clearance/sale items are interesting
                    # for the screening workflow. Drop everything else before
                    # touching the DB so phase 2 never wastes requests on them.
                    if type_filter is not None and sp.product_type not in type_filter:
                        continue

                    if primary_price is not None:
                        sp.prices.append(
                            ScrapedPrice(
                                store_number=primary_store.store_number,
                                price=primary_price,
                                regular_price=primary_regular,
                                on_sale=on_sale,
                                in_stock=True,
                            )
                        )

                    if sp.prices:
                        seen_skus.add(sp.sku)
                        pcode = _to_pcode(item.get("code"), sp.sku)
                        if pcode:
                            sku_pcodes[sp.sku] = pcode
                        total_yielded += 1
                        yield stores, sp

                log.debug(
                    "category_page",
                    category=cat.get("name"),
                    page=page,
                    products=len(products),
                    new_raw=new_raw_this_page,
                    unique_total=len(seen_skus),
                )

                # CT keeps cycling the same SKUs after the real last page
                # (their pagination.totalPages is unreliable / absent), so the
                # only sane stop signal is "no new raw SKUs for N pages".
                if new_raw_this_page == 0:
                    dead_streak += 1
                    if dead_streak >= PAGE_DEAD_STREAK_LIMIT:
                        log.info(
                            "category_loop_detected",
                            category=cat_label,
                            stopped_at_page=page,
                        )
                        break
                else:
                    dead_streak = 0

                # The API also signals last page via ``pagination.totalPages``
                # when it's set, or via ``len(products) < PAGE_SIZE``.
                pagination = payload.get("pagination") or {}
                total_pages = pagination.get("totalPages") or pagination.get("pageCount")
                if total_pages and page >= int(total_pages):
                    break
                if len(products) < PAGE_SIZE:
                    break

                page += 1

            # Per-category sanity: if we walked the category but zero new
            # products landed, CT's catalog likely shifted or the category code
            # is dead. Worth surfacing without failing the whole job.
            cat_products_after = len(seen_skus)
            if cat_products_after == cat_products_before:
                _record(f"category_empty: {cat_label} ({cat['code']}) yielded 0 products")

        log.info(
            "scraper_phase1_complete",
            unique_products=len(seen_skus),
            yielded=total_yielded,
        )

        # ------------------------------------------------------------------
        # Phase 2: per-store price harvest for stores[1:] via the batch
        # PriceAvailability endpoint. For every SKU phase 1 discovered we POST
        # its product code (in groups of PRICE_BATCH_SIZE) with the store's
        # ``storeId`` and read back that store's price — ~123 requests/store
        # for a ~5k-SKU catalog, vs the ~900 it took to re-paginate every
        # category. This is what makes full-network (~780 store) coverage
        # feasible.
        # ------------------------------------------------------------------
        priced = [(sku, pc) for sku, pc in sku_pcodes.items() if pc]
        if len(stores) <= 1:
            log.info("scraper_phase2_skipped", reason="single_store_run")
        elif not priced:
            log.info("scraper_phase2_skipped", reason="no_priced_products_from_phase1")
        else:
            pcode_to_sku = {pc: sku for sku, pc in priced}
            batches = [
                priced[i : i + PRICE_BATCH_SIZE]
                for i in range(0, len(priced), PRICE_BATCH_SIZE)
            ]
            phase2_prices = 0
            for store_index, store in enumerate(stores[1:], start=1):
                store_label = store.name or store.store_number
                log.info(
                    "scraper_store_start",
                    store=store_label,
                    store_number=store.store_number,
                    index=store_index,
                    of=len(stores) - 1,
                    batches=len(batches),
                )

                failed_batches = 0
                for batch in batches:
                    codes = [pc for _, pc in batch]
                    results = await fetch_price_availability(
                        client, store.store_number, codes
                    )
                    if not results:
                        failed_batches += 1
                        continue
                    for code, item in results.items():
                        sku = pcode_to_sku.get(code)
                        if not sku:
                            continue
                        price = _extract_price(item.get("currentPrice"))
                        if price is None:
                            continue
                        regular = _extract_price(item.get("originalPrice"))
                        on_sale = bool(item.get("isOnSale")) or (
                            regular is not None and regular > price
                        )
                        yield stores, ScrapedStorePriceUpdate(
                            sku=sku,
                            price=ScrapedPrice(
                                store_number=store.store_number,
                                price=price,
                                regular_price=regular,
                                on_sale=on_sale,
                                in_stock=item.get("sellable", True) is not False,
                            ),
                        )
                        phase2_prices += 1

                if failed_batches:
                    _record(
                        f"phase2_store_partial: {store_label}/{store.store_number} "
                        f"{failed_batches}/{len(batches)} batches failed"
                    )
                log.debug(
                    "phase2_store_done",
                    store=store_label,
                    phase2_prices=phase2_prices,
                    failed_batches=failed_batches,
                )

            log.info("scraper_phase2_complete", price_updates=phase2_prices)

        log.info(
            "scraper_complete",
            unique_products=len(seen_skus),
            yielded=total_yielded,
            stores_walked=len(stores),
            errors=len(errors) if errors is not None else 0,
        )
