# Deploying the backend to Railway

The backend is **not** a single process — it is three long-running services that
share one Docker image (`backend/Dockerfile`) plus two managed datastores:

| Railway service | Role | Start command (from config file) |
|---|---|---|
| **web** | FastAPI API (also runs DB migrations on boot) | `railway.web.json` |
| **worker** | Celery worker — runs scrapes & alert eval | `railway.worker.json` |
| **beat** | Celery beat — fires schedules every minute & alerts every 30 min | `railway.beat.json` |
| **Postgres** | Database (Railway plugin) | — |
| **Redis** | Celery broker / result backend (Railway plugin) | — |

> Vercel hosts the **frontend only**. Railway hosts this backend. The frontend's
> `VITE_API_BASE_URL` must point at the **web** service's public URL.

---

## 1. Create the project + datastores

1. Go to **railway.app → New Project → Deploy from GitHub repo → `ct-scrapper`**.
2. In the project, click **+ New → Database → Add PostgreSQL**.
3. Click **+ New → Database → Add Redis**.

Railway names these plugins **`Postgres`** and **`Redis`** by default. If yours are
named differently, adjust the `${{ ... }}` references below to match.

---

## 2. Create the three app services

You will create **three** services, all from the **same repo**, differing only in
the **Root Directory** + **Config-as-code path**.

For **each** service: open it → **Settings**:
- **Root Directory** → `backend`
- **Config-as-code / Config Path** → the file from the table below
- **Build** → it will use `backend/Dockerfile` automatically.

| Service name | Config Path |
|---|---|
| `web` | `railway.web.json` |
| `worker` | `railway.worker.json` |
| `beat` | `railway.beat.json` |

> The first service is created for you when you deploy the repo — rename it to
> `web` and set its config path. Then **+ New → GitHub Repo → same repo** twice
> more for `worker` and `beat`.

> Don't have config-as-code in your plan? Instead just paste the matching
> **Start Command** (the `startCommand` value inside each JSON file) into each
> service's **Settings → Deploy → Custom Start Command**.

---

## 3. Environment variables (shared across all 3 app services)

The cleanest path: project **Settings → Shared Variables** → add the variables
below, then enable them for `web`, `worker`, and `beat`. (Or paste the same set
into each service's **Variables** tab.)

```bash
# --- App ---
APP_ENV=production
APP_DEBUG=false
APP_SECRET_KEY=<generate-a-long-random-string>
API_KEY=<generate-a-strong-key>          # must equal Vercel VITE_API_KEY

# --- Database (note the +asyncpg / +psycopg2 schemes — required by this app) ---
DATABASE_URL=postgresql+asyncpg://${{Postgres.PGUSER}}:${{Postgres.PGPASSWORD}}@${{Postgres.PGHOST}}:${{Postgres.PGPORT}}/${{Postgres.PGDATABASE}}
SYNC_DATABASE_URL=postgresql+psycopg2://${{Postgres.PGUSER}}:${{Postgres.PGPASSWORD}}@${{Postgres.PGHOST}}:${{Postgres.PGPORT}}/${{Postgres.PGDATABASE}}

# --- Redis / Celery (all three point at the same Redis) ---
REDIS_URL=${{Redis.REDIS_URL}}
CELERY_BROKER_URL=${{Redis.REDIS_URL}}
CELERY_RESULT_BACKEND=${{Redis.REDIS_URL}}

# --- Email (alerts). 'console' just logs — switch to smtp/sendgrid for real mail ---
EMAIL_PROVIDER=console
# EMAIL_PROVIDER=smtp
# SMTP_HOST=smtp.gmail.com
# SMTP_PORT=587
# SMTP_USERNAME=you@example.com
# SMTP_PASSWORD=<app-password>
# EMAIL_FROM=alerts@yourdomain.com

# --- Optional scraper tuning (defaults are fine) ---
# SCRAPER_MAX_STORES=         # blank = full network; set an int to scope a run
# SCRAPER_REQUEST_DELAY=2.0
```

Why two DB URLs: the API/engine uses **asyncpg** (`DATABASE_URL`), while Alembic
migrations and Celery use **psycopg2** (`SYNC_DATABASE_URL`). Both point at the
same database — only the driver scheme differs.

`${{Postgres.PGHOST}}` resolves to Railway's **private** host, so the app talks to
the database over the internal network (no egress cost, no public exposure).

---

## 4. Expose the web service

1. Open the **web** service → **Settings → Networking → Generate Domain**.
2. Copy the URL, e.g. `https://ct-scrapper-web-production.up.railway.app`.
3. Sanity-check it: open `<that-url>/health` → should return `{"status":"ok",...}`
   and `<that-url>/docs` shows the Swagger UI.

`worker` and `beat` need **no** domain — they are background processes.

---

## 5. Connect the Vercel frontend

In **Vercel → your frontend project → Settings → Environment Variables**:

```
VITE_API_BASE_URL = https://ct-scrapper-web-production.up.railway.app   # no trailing slash
VITE_API_KEY      = <the same API_KEY you set on Railway>
```

Then **Redeploy** the Vercel project (env vars are baked in at build time for Vite).

---

## 6. First run / verification

- On first boot the **web** service runs `alembic upgrade head`, which creates the
  Postgres extensions (`pg_trgm`, `uuid-ossp`) and all tables. Watch the **web**
  deploy logs for `Running upgrade ... 0002`.
- Trigger a scrape from the UI (or `POST /api/scraper/run`) and confirm the
  **worker** logs pick up the job, and **beat** logs show `check_due_schedules`
  ticking every minute.

### Common gotchas
- **`asyncpg` connection errors** → double-check `DATABASE_URL` uses
  `postgresql+asyncpg://` (not plain `postgresql://`, which Railway's default
  `DATABASE_URL` gives you).
- **Healthcheck failing on web** → migrations may still be running on a cold DB;
  the healthcheck timeout is set to 120s in `railway.web.json`. If a migration
  errors, the deploy log will show it.
- **Worker/beat crash-looping** → almost always a missing/incorrect
  `CELERY_BROKER_URL`. Verify the Redis reference resolved (check the service's
  Variables tab → the value should expand to a `redis://...` URL).
- **CORS** → the API already sends `Access-Control-Allow-Origin: *`, so the Vercel
  domain can call it out of the box.

### Cost note
`worker` and `beat` run 24/7, and a full scrape is long-running (hours) and
memory-hungry. Keep an eye on Railway usage; scope runs with `SCRAPER_MAX_STORES`
while testing.
