# Canadian Tire Product Scraper & Price Monitoring System

A full-stack platform for scraping product data from **canadiantire.ca** across
all Canadian Tire store locations, consolidating per-store pricing in
PostgreSQL, and notifying users by email when a tracked product hits a target
price.

---

## Highlights

- **FastAPI** REST API (async, OpenAPI docs at `/docs`)
- **PostgreSQL 15** with normalised schema (`products`, `stores`,
  `product_prices`, alerts, cron, saved filters, hidden SKUs)
- **Celery + Redis** worker plus a lightweight **DB-polling beat task**
  that checks `cron_schedules` every minute and dispatches due scrapes
  (changes to schedules via the API are picked up live, no restart required)
- **Live scraper** that hits canadiantire.ca's real XHR endpoints behind their
  Azure API Management gateway. The Akamai Bot Manager is bypassed by
  impersonating Chrome's TLS / HTTP-2 fingerprint via `curl_cffi`, so we get
  HTTP 200 responses without proxies or a headless browser.
- **Price alert engine** with cooldown logic and Jinja-templated emails
  (SMTP / SendGrid / console)
- **React 18 + TypeScript + Ant Design** SPA covering all required UX:
  product table with per-store dropdowns, ASIN inline edit, save & default
  filter presets, bulk hide, hidden SKUs management, cron CRUD,
  alert configuration & notification history.

---

## Repository layout

```
.
├── backend/                FastAPI + Celery + scraper
│   ├── app/
│   │   ├── api/            REST routes
│   │   ├── alerts/         price-alert engine + email
│   │   ├── celery_app.py   Celery + DB-driven beat scheduler
│   │   ├── core/           config, logging, security
│   │   ├── db/             session & declarative base
│   │   ├── models/         SQLAlchemy ORM models
│   │   ├── schemas/        Pydantic schemas
│   │   ├── scraper/        Canadian Tire scraper
│   │   ├── services/       business logic
│   │   ├── tasks/          Celery tasks
│   │   └── main.py
│   ├── alembic/            migrations
│   ├── scripts/init-db.sql Postgres extensions
│   ├── Dockerfile
│   └── requirements.txt
├── frontend/               React + Vite + Ant Design
│   ├── src/
│   │   ├── api/            axios client + typed endpoints
│   │   ├── components/     filters bar, store prices panel
│   │   ├── pages/          Products, Hidden SKUs, Cron, Runs, Alerts
│   │   └── App.tsx
│   ├── Dockerfile
│   └── nginx.conf
├── docker-compose.yml
├── .env.example
└── Makefile
```

---

## Getting started

### 1. Configure environment

```bash
cp .env.example .env
# Edit .env to set strong secrets, SMTP credentials, etc.
```

The default values are dev-friendly and run against the bundled Docker
Postgres / Redis instances.

### 2. Start the stack

```bash
docker compose up -d --build
```

This will boot:

| Service     | URL / Port              | Purpose                              |
| ----------- | ----------------------- | ------------------------------------ |
| `db`        | `localhost:5432`        | Postgres 15                          |
| `redis`     | `localhost:6379`        | Celery broker / result backend       |
| `api`       | http://localhost:8000   | FastAPI app (Swagger at `/docs`)     |
| `worker`    | —                       | Celery worker (scraping tasks)       |
| `scheduler` | —                       | Celery Beat with DB scheduler        |
| `frontend`  | http://localhost:3000   | React UI (nginx static)              |

Alembic migrations run automatically on API startup. To re-run manually:

```bash
make migrate
```

### 3. Trigger your first scrape

From the UI: open http://localhost:3000 → **Products** → "Trigger scrape now".

From the CLI:

```bash
curl -X POST http://localhost:8000/api/scraper/run \
  -H "X-API-Key: dev-api-key-change-me" -H "Content-Type: application/json" -d '{}'
```

The job is queued via Celery; watch it complete on the **Scrape Runs** page.

> ℹ️  Canadian Tire's internal product APIs are not publicly contracted and
> may rate-limit or change. The scraper falls back to a synthetic per-store
> price generator so the rest of the system (alerts, UI, reports) can be
> exercised end-to-end during development. To switch to fully live data,
> point `SCRAPER_BASE_URL` at a working endpoint and supply a proxy in
> `SCRAPER_PROXY_URL` if needed.

---

## Key features at a glance

### Product browsing

- Paginated table, one row per unique SKU
- Expand a row to see per-store prices, regular price, on-sale flag and
  last-scraped time
- Fuzzy search (trigram GIN index) over name + SKU
- Filters: category, brand, exclude-brands, price range, store(s),
  on-sale, ASIN status
- **Saved filter presets** (mark one as default, applied automatically)

### Screening workflow

- Inline-edit the **ASIN** field directly in the table (PATCH per cell)
- "Hide" any SKU permanently (single or bulk)
- Dedicated **Hidden SKUs** page to restore items

### Scheduling

- Visual cron builder (presets + raw expression)
- Pause / resume / delete schedules without restarting the scheduler
- Manual "Trigger now" button on Products & Scrape Runs pages
- Overlapping-run protection: new triggers return 409 while a job is active

### Price alerts

- Per product: email + `min_price` / `max_price` range
- Cooldown (`ALERT_COOLDOWN_HOURS`, default 24h) prevents duplicate emails
  for the same product-store-price combination
- Hidden SKUs are skipped automatically
- Notification history drawer for each alert

### Operational

- API key auth (`X-API-Key` header) for all `/api/*` endpoints
- Structured logs via `structlog`
- Graceful fallbacks in scraper + alert engine (a failure in one
  product does not abort the whole run; the job is marked `partial`)

---

## API endpoints (selected)

| Method | Endpoint                              | Description                              |
| ------ | ------------------------------------- | ---------------------------------------- |
| GET    | `/api/products`                       | Paginated, filtered listing              |
| GET    | `/api/products/{id}`                  | Detail with all store prices             |
| PATCH  | `/api/products/{id}/asin`             | Update ASIN                              |
| POST   | `/api/products/{id}/hide` / `unhide`  | Hide / restore                           |
| POST   | `/api/products/bulk-hide`             | Bulk hide                                |
| GET    | `/api/products/hidden`                | Hidden products list                     |
| GET    | `/api/stores`                         | All stores                               |
| GET    | `/api/stores/{id}/products`           | Products at one store                    |
| CRUD   | `/api/filters[...]`                   | Saved filter presets                     |
| POST   | `/api/scraper/run`                    | Trigger a scrape                         |
| GET    | `/api/scraper/jobs`                   | Job history                              |
| CRUD   | `/api/cron[...]`                      | Schedules (with `/toggle`)               |
| CRUD   | `/api/alerts[...]`                    | Price alerts                             |
| GET    | `/api/alerts/{id}/logs`               | Notification history                     |

Full OpenAPI spec: http://localhost:8000/docs.

---

## Local development (without Docker)

```bash
# Backend
cd backend
python -m venv .venv && source .venv/bin/activate   # or .venv\Scripts\activate on Windows
pip install -r requirements.txt
export DATABASE_URL=postgresql+asyncpg://...        # point at your local PG
alembic upgrade head
uvicorn app.main:app --reload

# Celery worker (in another shell)
celery -A app.celery_app.celery_app worker --loglevel=info

# Celery beat (third shell)
celery -A app.celery_app.celery_app beat --loglevel=info --scheduler app.celery_app.DatabaseScheduler

# Frontend
cd frontend
npm install
npm run dev   # http://localhost:5173
```

---

## Production / GCP deployment

The compose stack maps 1:1 onto GCP services:

| Container   | GCP equivalent                       |
| ----------- | ------------------------------------ |
| `api`       | Cloud Run service                    |
| `worker`    | Cloud Run job (or GKE Deployment)    |
| `scheduler` | Cloud Run always-on minimal instance |
| `db`        | Cloud SQL for PostgreSQL             |
| `redis`     | Memorystore for Redis                |
| `frontend`  | Cloud Storage + Cloud CDN            |

Secrets (`DATABASE_URL`, `API_KEY`, `SMTP_PASSWORD`, etc.) go into
**Secret Manager** and are mounted as env vars at deploy time.

See the development document for the full GCP cost breakdown.

---

## License

Internal / proprietary — see project owner.
