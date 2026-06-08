# GCP Deployment Guide

Production deployment instructions for the Canadian Tire Scraper on Google
Cloud Platform, as outlined in §11.3 of the Development Document.

---

## 0. Prerequisites

- A GCP project with billing enabled.
- `gcloud` CLI installed and authenticated: `gcloud init`.
- Docker installed locally (for building / pushing images).
- A registered domain name (optional, for custom HTTPS).

```bash
export PROJECT_ID=ct-scraper-prod
export REGION=northamerica-northeast1   # Montreal — closest to Canadian Tire
gcloud config set project $PROJECT_ID
gcloud config set run/region $REGION
```

Enable the APIs used:

```bash
gcloud services enable \
    run.googleapis.com \
    sqladmin.googleapis.com \
    redis.googleapis.com \
    secretmanager.googleapis.com \
    artifactregistry.googleapis.com \
    cloudbuild.googleapis.com \
    cloudscheduler.googleapis.com
```

---

## 1. Cloud SQL (PostgreSQL)

```bash
gcloud sql instances create ct-pg \
    --database-version=POSTGRES_15 \
    --cpu=2 --memory=8GB \
    --region=$REGION \
    --storage-size=100 \
    --storage-type=SSD \
    --backup-start-time=03:00

gcloud sql users create ctscraper \
    --instance=ct-pg --password='use-secret-manager-here'

gcloud sql databases create ctscraper --instance=ct-pg
```

After the instance is up, connect once via the Cloud SQL Proxy or the web SQL
console and run `backend/scripts/setup-extensions.sql`:

```sql
CREATE EXTENSION IF NOT EXISTS pg_trgm;
CREATE EXTENSION IF NOT EXISTS "uuid-ossp";
CREATE EXTENSION IF NOT EXISTS btree_gin;
```

The application's Alembic migrations run on container startup, so the schema
will be created the first time the API container boots.

---

## 2. Memorystore (Redis)

```bash
gcloud redis instances create ct-redis \
    --size=1 --region=$REGION --tier=BASIC --redis-version=redis_7_0
```

Note the instance's private IP — pass it to the workers via `REDIS_URL`.

---

## 3. Secret Manager

Store every credential, never bake them into images:

```bash
echo -n "REAL_DB_PASSWORD" | gcloud secrets create db-password --data-file=-
echo -n "$(openssl rand -hex 32)" | gcloud secrets create api-key --data-file=-
echo -n "SENDGRID_API_KEY"  | gcloud secrets create sendgrid-key --data-file=-
```

Grant each Cloud Run service account `roles/secretmanager.secretAccessor` for
exactly the secrets it needs (principle of least privilege).

---

## 4. Artifact Registry & Image Build

```bash
gcloud artifacts repositories create ct-images \
    --repository-format=docker --location=$REGION

gcloud auth configure-docker $REGION-docker.pkg.dev

# Backend (api / worker / scheduler share the same image)
docker build -t $REGION-docker.pkg.dev/$PROJECT_ID/ct-images/backend:latest backend/
docker push      $REGION-docker.pkg.dev/$PROJECT_ID/ct-images/backend:latest

# Frontend
docker build -t $REGION-docker.pkg.dev/$PROJECT_ID/ct-images/frontend:latest frontend/
docker push      $REGION-docker.pkg.dev/$PROJECT_ID/ct-images/frontend:latest
```

---

## 5. Cloud Run services

### 5a. API

```bash
gcloud run deploy ct-api \
    --image=$REGION-docker.pkg.dev/$PROJECT_ID/ct-images/backend:latest \
    --add-cloudsql-instances=$PROJECT_ID:$REGION:ct-pg \
    --set-env-vars=APP_ENV=production \
    --set-secrets=API_KEY=api-key:latest,POSTGRES_PASSWORD=db-password:latest \
    --command=sh \
    --args='-c,alembic upgrade head && uvicorn app.main:app --host 0.0.0.0 --port 8000' \
    --port=8000 \
    --cpu=2 --memory=4Gi \
    --min-instances=0 --max-instances=4 \
    --allow-unauthenticated
```

### 5b. Worker

```bash
gcloud run deploy ct-worker \
    --image=$REGION-docker.pkg.dev/$PROJECT_ID/ct-images/backend:latest \
    --add-cloudsql-instances=$PROJECT_ID:$REGION:ct-pg \
    --set-secrets=API_KEY=api-key:latest,POSTGRES_PASSWORD=db-password:latest \
    --command=celery \
    --args='-A,app.celery_app.celery_app,worker,--loglevel=info,--concurrency=2' \
    --no-cpu-throttling \
    --min-instances=1 --max-instances=4
```

### 5c. Scheduler (Celery Beat)

A single always-on instance:

```bash
gcloud run deploy ct-scheduler \
    --image=$REGION-docker.pkg.dev/$PROJECT_ID/ct-images/backend:latest \
    --add-cloudsql-instances=$PROJECT_ID:$REGION:ct-pg \
    --set-secrets=API_KEY=api-key:latest,POSTGRES_PASSWORD=db-password:latest \
    --command=celery \
    --args='-A,app.celery_app.celery_app,beat,--loglevel=info' \
    --no-cpu-throttling \
    --min-instances=1 --max-instances=1
```

### 5d. Frontend

Either:

**Option A — Cloud Run + nginx (matches `frontend/Dockerfile`)**

```bash
gcloud run deploy ct-frontend \
    --image=$REGION-docker.pkg.dev/$PROJECT_ID/ct-images/frontend:latest \
    --port=80 --allow-unauthenticated
```

**Option B — Cloud Storage + CDN (cheaper, recommended by spec)**

```bash
# Build the SPA locally with the production API URL
cd frontend
VITE_API_URL=https://api.example.com npm run build
gcloud storage cp -r dist/* gs://ct-frontend-bucket/
gcloud storage objects update gs://ct-frontend-bucket/** \
    --add-acl-grant=entity=AllUsers,role=READER
```

Then attach Cloud CDN + an HTTPS load balancer in front of the bucket.

---

## 6. SMTP (SendGrid)

The application ships with three email providers — `console` / `smtp` /
`sendgrid`. For production set:

```
EMAIL_PROVIDER=sendgrid
SMTP_PASSWORD=<sendgrid-api-key>  # the app reuses this field as the API key
EMAIL_FROM=alerts@your-domain.ca
EMAIL_FROM_NAME=Canadian Tire Price Alerts
```

---

## 7. Domain + TLS

Use Cloud Run Domain Mappings to attach `api.your-domain.ca` and
`app.your-domain.ca` to the API and frontend services. Cloud Run provisions
managed TLS certificates automatically.

---

## 8. Monitoring & Alerting

- Cloud Logging captures every `structlog` JSON event automatically.
- Create an uptime check against `/health`.
- Set log-based alerts for `scrape_failed`, `alert_email_failed`, and
  `schedule_check_failed` events.
- Connect Cloud Trace if you want per-request flamegraphs (FastAPI works out of
  the box with OpenTelemetry).

---

## 9. CI/CD

Place the build commands from §4 inside a Cloud Build trigger that fires on
pushes to `main`:

```yaml
# cloudbuild.yaml (sketch)
steps:
  - name: gcr.io/cloud-builders/docker
    args: ['build', '-t', '$_REGION-docker.pkg.dev/$PROJECT_ID/ct-images/backend:$SHORT_SHA', 'backend/']
  - name: gcr.io/cloud-builders/docker
    args: ['push', '$_REGION-docker.pkg.dev/$PROJECT_ID/ct-images/backend:$SHORT_SHA']
  - name: gcr.io/google.com/cloudsdktool/cloud-sdk
    entrypoint: gcloud
    args:
      - run
      - deploy
      - ct-api
      - --image=$_REGION-docker.pkg.dev/$PROJECT_ID/ct-images/backend:$SHORT_SHA
      - --region=$_REGION
```

---

## 10. Cost expectations

See Development Document §12. Typical monthly bill for moderate usage:

| Service | Tier | Cost / mo |
|---|---|---|
| Cloud SQL (db-custom-2-8192, 100 GB SSD) | non-HA | $50 – $80 |
| Cloud Run (api + worker, autoscale 0–4) | 2 vCPU / 4 GB | $30 – $60 |
| Cloud Run (scheduler always-on) | 0.5 vCPU / 512 MB | $5 – $10 |
| Memorystore Redis (1 GB Basic) | — | $30 – $35 |
| Cloud Storage + CDN | ~5 GB + moderate traffic | $2 – $5 |
| Artifact Registry | — | $1 – $3 |
| Logging + Monitoring (default tier) | — | $0 – $10 |
| Egress | standard | $5 – $15 |
| **GCP total** | | **$123 – $219** |
| SendGrid Essentials (≤ 50K mails/mo) | — | $0 – $20 |
| Proxy service (optional, if Akamai tightens) | — | $0 – $50 |

The TLS-impersonation trick we use (`curl_cffi`) currently makes proxies
optional. Keep that line item in mind in case Canadian Tire rotates their
fingerprint list.
