# KLYPSE Studio — FastAPI Backend & Processing Workers

Zero-budget Python backend for **KLYPSE** (formerly Spliceform Studio) built with **FastAPI**, **SQLAlchemy 2.0**, **Supabase / Local PostgreSQL**, **Redis + Celery**, **Faster-Whisper**, **Ollama**, **PySceneDetect**, **OpenCV**, and **FFmpeg**.

---

## 1. Prerequisites

1. **Python 3.12+** (tested on Python 3.13)
2. **FFmpeg & FFprobe** (required for full filtergraph burning/transcoding; PyAV fallback is included for inspection and basic rendering if `ffmpeg` is not yet on `PATH`)
   - Windows: `winget install Gyan.FFmpeg` (or download static build and add `bin/` to `PATH`)
   - WSL2 / Ubuntu / Arch: `sudo apt install ffmpeg` or `sudo pacman -S ffmpeg`
3. **Ollama** (for local zero-cost AI clip discovery)
   - Install from https://ollama.com
   - Pull a lightweight CPU-friendly model:
     ```bash
     ollama pull llama3.2
     ```
4. **Docker Desktop / Docker Engine** (optional, for Redis + local PostgreSQL in Mode B)

---

## 2. Environment Modes

Copy `.env.example` to `.env`:

```bash
cp .env.example .env
```

### Mode A — Supabase Cloud + Local FastAPI & Workers (Free Tier)
Set in `backend/.env`:
```env
APP_MODE=supabase
SUPABASE_URL=https://YOUR_PROJECT.supabase.co
SUPABASE_ANON_KEY=YOUR_SUPABASE_ANON_KEY
SUPABASE_SERVICE_ROLE_KEY=YOUR_SUPABASE_SERVICE_ROLE_KEY
SUPABASE_JWT_SECRET=YOUR_SUPABASE_JWT_SECRET
DATABASE_URL=postgresql+asyncpg://postgres:PASSWORD@db.YOUR_PROJECT.supabase.co:5432/postgres
STORAGE_PROVIDER=local
```
Apply SQL migrations in `backend/migrations/` (`001_initial_schema.sql`, `002_rls_policies.sql`) via Supabase SQL Editor or:
```bash
python scripts/migrate.py
```

### Mode B — Fully Local Development (Zero External Accounts)
1. Start local PostgreSQL & Redis via Docker Compose:
   ```bash
   docker compose --profile local-db up -d postgres redis
   ```
   *(Or omit PostgreSQL for single-user SQLite dev by leaving `DATABASE_URL` unset or pointing to `sqlite+aiosqlite:///./spliceform_local.db`.)*
2. Set in `backend/.env`:
   ```env
   APP_MODE=local
   DATABASE_URL=postgresql+asyncpg://spliceform:spliceform@localhost:5432/spliceform
   JWT_SECRET=replace-with-a-random-32-char-secret
   REDIS_URL=redis://localhost:6379/0
   ```
3. Run migrations:
   ```bash
   python scripts/migrate.py
   ```

---

## 3. Running Locally

### Windows (PowerShell)
```powershell
cd backend
python -m venv .venv
.\.venv\Scripts\Activate.ps1
pip install -r requirements.txt
uvicorn app.main:app --reload --host 0.0.0.0 --port 8000
```

In a second terminal (when `CELERY_ALWAYS_EAGER=false` and Redis is running):
```powershell
cd backend
.\.venv\Scripts\Activate.ps1
celery -A app.workers.celery_app:celery_app worker --loglevel=info --pool=solo
```

### WSL2 / Linux
```bash
cd backend
python3 -m venv .venv
source .venv/bin/activate
pip install -r requirements.txt
uvicorn app.main:app --reload --host 0.0.0.0 --port 8000
```

In a second terminal:
```bash
celery -A app.workers.celery_app:celery_app worker --loglevel=info --concurrency=2
```

API docs are available in development at:
- Swagger UI: `http://localhost:8000/docs`
- ReDoc: `http://localhost:8000/redoc`
- Healthcheck: `http://localhost:8000/health`

---

## 4. Running Tests

```bash
cd backend
.\.venv\Scripts\python.exe -m pytest -v
```
