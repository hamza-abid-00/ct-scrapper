# Native Setup (Windows / PowerShell — No Docker)

Yeh guide aap ko Docker ke baghair pure stack ko apni Windows machine par
chalane mein madad karega.

---

## 1. Prerequisites — yeh 4 cheezein install karo

| Software        | Version  | Download                                                          |
| --------------- | -------- | ----------------------------------------------------------------- |
| **Python**      | 3.11+    | https://www.python.org/downloads/windows/                         |
| **Node.js**     | 20 LTS+  | https://nodejs.org/en/download                                    |
| **PostgreSQL**  | 15 or 16 | https://www.postgresql.org/download/windows/                      |
| **Redis**       | 7.x      | https://github.com/redis-windows/redis-windows/releases (or Memurai: https://www.memurai.com/get-memurai) |

> Python installer mein **"Add Python to PATH"** zaroor check karo.
> PostgreSQL installer mein `postgres` user ka password yaad rakhna —
> hum usay neeche use karenge.

Verify installation (PowerShell mein):

```powershell
python --version      # 3.11+ aana chahiye
node --version        # v20+ aana chahiye
psql --version        # 15+ aana chahiye
redis-cli --version   # 7+ aana chahiye
```

Agar `psql` ya `redis-cli` na chale toh PostgreSQL/Redis ki `bin` folder
ko system PATH mein add karo.

---

## 2. PostgreSQL — database aur user banao

PostgreSQL service start ho jana chahiye automatically. Phir PowerShell mein:

```powershell
# postgres superuser se login karo (installer wala password use karo)
psql -U postgres

# Phir psql shell ke andar yeh chalao:
CREATE USER ctscraper WITH PASSWORD 'ctscraper_dev_password';
CREATE DATABASE ctscraper OWNER ctscraper;
\c ctscraper
CREATE EXTENSION IF NOT EXISTS pg_trgm;
CREATE EXTENSION IF NOT EXISTS "uuid-ossp";
GRANT ALL PRIVILEGES ON DATABASE ctscraper TO ctscraper;
\q
```

---

## 3. Redis start karo

**Option A — Redis for Windows binary:**

Download karne ke baad jis folder mein nikla hai, wahaan PowerShell kholo:

```powershell
.\redis-server.exe
```

(Ek terminal mein chhod do — Redis ko chalta hua chahiye.)

**Option B — Memurai (Redis-compatible Windows service):**

Install karne ke baad yeh automatically background service ban jata hai —
kuch karne ki zaroorat nahi.

Test:

```powershell
redis-cli ping
# PONG aana chahiye
```

---

## 4. `.env` file ko native ke liye update karo

`docker-compose` ke host names (`db`, `redis`) ki jagah `localhost` use karo.

`D:\KeepCoders\Canadian Tyre Scrapper\.env` ko khol kar yeh values set karo:

```ini
POSTGRES_HOST=localhost
DATABASE_URL=postgresql+asyncpg://ctscraper:ctscraper_dev_password@localhost:5432/ctscraper
SYNC_DATABASE_URL=postgresql+psycopg2://ctscraper:ctscraper_dev_password@localhost:5432/ctscraper

REDIS_URL=redis://localhost:6379/0
CELERY_BROKER_URL=redis://localhost:6379/0
CELERY_RESULT_BACKEND=redis://localhost:6379/1

VITE_API_BASE_URL=http://localhost:8000
VITE_API_KEY=dev-api-key-change-me
```

(Baki sab values same rakh sakte ho.)

---

## 5. Backend setup (FastAPI + Celery)

```powershell
cd "D:\KeepCoders\Canadian Tyre Scrapper\backend"

python -m venv .venv
.\.venv\Scripts\Activate.ps1

# Agar "scripts disabled" error aaye toh ek dafa run karo:
#   Set-ExecutionPolicy -Scope CurrentUser -ExecutionPolicy RemoteSigned

pip install --upgrade pip
pip install -r requirements.txt

# .env load karne ke liye (PowerShell session ke liye)
$env:PYTHONPATH = "."

# Migrations chalao — yeh tables banayega
alembic upgrade head
```

Agar `alembic upgrade head` mein DB connection error aaye toh check karo:
- PostgreSQL service chal raha hai (`Get-Service postgresql*`)
- `.env` mein password sahi hai
- Port 5432 free hai

---

## 6. 3 terminals chahiye — Backend ke 3 process

### Terminal 1 — API server

```powershell
cd "D:\KeepCoders\Canadian Tyre Scrapper\backend"
.\.venv\Scripts\Activate.ps1
uvicorn app.main:app --host 0.0.0.0 --port 8000 --reload
```

Phir browser mein open karo: http://localhost:8000/docs

### Terminal 2 — Celery worker

```powershell
cd "D:\KeepCoders\Canadian Tyre Scrapper\backend"
.\.venv\Scripts\Activate.ps1

# Windows par Celery ko --pool=solo se chalana zaroori hai
celery -A app.celery_app.celery_app worker --loglevel=info --pool=solo
```

### Terminal 3 — Celery beat (scheduler)

```powershell
cd "D:\KeepCoders\Canadian Tyre Scrapper\backend"
.\.venv\Scripts\Activate.ps1
celery -A app.celery_app.celery_app beat --loglevel=info
```

---

## 7. Frontend setup (React)

### Terminal 4 — React dev server

```powershell
cd "D:\KeepCoders\Canadian Tyre Scrapper\frontend"
npm install
npm run dev
```

Frontend khulega yahan: **http://localhost:5173**

---

## 8. Sab kuch check karo

Browser mein khol kar test karo:

| URL                                       | Kya dikhe ga                       |
| ----------------------------------------- | ---------------------------------- |
| http://localhost:8000/health              | `{"status": "ok", ...}`            |
| http://localhost:8000/docs                | Swagger / OpenAPI UI               |
| http://localhost:5173                     | React app — Products page          |

UI ke top-right corner par **"Trigger scrape now"** dabao — Celery worker
terminal mein logs aane shuru ho jayenge aur thodi der mein products
table mein data dikhna shuru ho jayega.

---

## Common issues

**`psql: command not found`** → PostgreSQL bin folder PATH mein add karo,
e.g. `C:\Program Files\PostgreSQL\16\bin`.

**`pip install` mein `psycopg2-binary` fail ho jaye** → Visual C++ Build Tools
chahiye, ya `pip install psycopg2-binary --only-binary=:all:` try karo.

**`celery worker` Windows par 0 task accept karta hai** → `--pool=solo` flag
zaroor lagao. Production-grade concurrency ke liye `eventlet` install karke
`--pool=eventlet` use kar sakte ho.

**`alembic upgrade head` says "role does not exist"** → Step 2 ke psql
commands dobara chalao.

**Port already in use (5432, 6379, 8000, 5173)** → Service ya process ko
kill karo:
```powershell
Get-Process -Id (Get-NetTCPConnection -LocalPort 8000).OwningProcess
Stop-Process -Id <PID>
```

**`asyncpg` install nahi hota** → Latest Visual Studio Build Tools chahiye,
ya pre-built wheel use karo: `pip install asyncpg --only-binary=:all:`.

---

## Quick start script

Saare commands ek hi script mein. `start_dev.ps1` use kar sakte ho —
yeh script project ke root mein hai aur 3 PowerShell tabs auto-open kar
deti hai. Bas pehli dafa ke setup steps (Section 2, 4, 5) manually karne hain.
