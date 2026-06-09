# Deploying the backend to Render (Blueprint)

Render can host this whole backend, and unlike Railway it defines **all services
in one file** — [`render.yaml`](./render.yaml). One Blueprint creates:

- **ct-scrapper-web** — FastAPI API (runs `alembic upgrade head` on boot)
- **ct-scrapper-worker** — Celery worker (scrapes + alert evaluation)
- **ct-scrapper-beat** — Celery beat (schedules every minute, alerts every 30 min)
- **ct-scrapper-db** — managed PostgreSQL
- **ct-scrapper-redis** — managed Redis (Key Value) for Celery

> Vercel still hosts the **frontend only**. Render hosts the backend.

---

## Steps

1. **render.com → New → Blueprint** → connect GitHub → pick **`ct-scrapper`**.
   Render reads `render.yaml` and shows the 5 resources it will create.
2. It will prompt for any `sync: false` variables — set **`API_KEY`** to a strong
   value. **Remember it** — it must match Vercel's `VITE_API_KEY`.
3. Click **Apply**. First build takes a few minutes (Docker image + migrations).
4. Open **ct-scrapper-web** → copy its URL, e.g.
   `https://ct-scrapper-web.onrender.com`. Check `/health` and `/docs`.
5. In **Vercel → frontend → Settings → Environment Variables**:
   ```
   VITE_API_BASE_URL = https://ct-scrapper-web.onrender.com   # no trailing slash
   VITE_API_KEY      = <same API_KEY from step 2>
   ```
   Then **Redeploy** the Vercel project.

That's it — the frontend (Vercel) now talks to the backend (Render).

---

## Notes

- **DB URL is automatic.** Render injects a plain `postgresql://` connection
  string; the app rewrites it to the `+asyncpg` (API) and `+psycopg2`
  (Alembic/Celery) drivers itself, so no manual URL editing is needed.
- **Plans/cost.** `worker` and `beat` run 24/7 and **cannot be on Render's free
  tier** — they're set to `starter`. Postgres/Redis are on `free` (fine for
  testing; upgrade for production). A full scrape is long-running and
  memory-heavy — scope it with `SCRAPER_MAX_STORES` while testing.
- **Email.** `EMAIL_PROVIDER=console` just logs alerts. For real email set
  `EMAIL_PROVIDER=smtp` (or `sendgrid`) + SMTP creds on the **ct-scrapper-env**
  env group in the dashboard.
- **Older Render accounts** may use `type: redis` instead of `type: keyvalue` —
  rename in `render.yaml` if the Blueprint validation complains.

See [`RAILWAY_DEPLOY.md`](./RAILWAY_DEPLOY.md) for the Railway alternative.
