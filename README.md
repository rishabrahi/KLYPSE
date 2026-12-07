# KLYPSE (Spliceform Studio)

AI-powered short-form video clipping, captioning, smart reframing, live capture, and publishing platform built on a **zero-budget open-source stack**.

## Architecture

- **Frontend (`klypse/`)**: Next.js 16, React 19, TypeScript, Tailwind CSS (deployable to **Vercel**).
- **Backend (`backend/`)**: Python, FastAPI, Pydantic v2, SQLAlchemy 2.0, WebSockets.
- **Database & Auth**: **Supabase** (PostgreSQL + Auth + RLS) in Mode A, or **Local PostgreSQL + built-in JWT** in Mode B.
- **AI & Media Workers**: **Faster-Whisper** (local speech transcription), **PySceneDetect** + **OpenCV** (scene boundaries & smart subject reframing), **Ollama** (local LLM clip discovery), and **FFmpeg / PyAV** (real video rendering & exports), orchestrated via **Redis + Celery**.

> **Important Deployment Note**: Never run FFmpeg, Faster-Whisper, or Ollama inside Vercel Serverless Functions. Deploy the Next.js frontend to Vercel and point `NEXT_PUBLIC_API_URL` at your running FastAPI + worker host (local workstation via tunnel or self-hosted Docker server).

---

## Documentation

- [Backend Architecture](./BACKEND_ARCHITECTURE.md)
- [Frontend ↔ Backend Mapping](./FRONTEND_BACKEND_MAPPING.md)
- [Database Schema & RLS](./DATABASE_SCHEMA.md)
- [API Documentation (`/api/v1`)](./API_DOCUMENTATION.md)
- [Implementation Roadmap](./IMPLEMENTATION_ROADMAP.md)
- [Free Services & Limitations](./FREE_SERVICES_AND_LIMITATIONS.md)
- [Development Progress](./DEVELOPMENT_PROGRESS.md)

---

## Quickstart (Local Development)

### 1. Start the Backend (`backend/`)
```powershell
cd backend
python -m venv .venv
.\.venv\Scripts\Activate.ps1
pip install -r requirements.txt
copy .env.example .env
uvicorn app.main:app --reload --port 8000
```
*(See [`backend/README.md`](./backend/README.md) for Supabase Mode A, Docker PostgreSQL + Redis Mode B, FFmpeg, and Ollama setup.)*

### 2. Start the Frontend (`spliceform/`)
```powershell
cd klypse
npm install
copy .env.example .env.local
npm run dev
```
Open `http://localhost:3000`. Sign in or create an account via the top-right Sign In icon or **Settings → Account** to sync workspaces, uploads, AI analysis, editor versions, and MP4 exports to the backend.

---

## Vercel Deployment (`klypse/`)

1. Import the `klypse/` directory in Vercel.
2. Configure Environment Variables in Vercel Project Settings (no `localhost` URLs, no `SUPABASE_SERVICE_ROLE_KEY`):
   - `NEXT_PUBLIC_API_URL=https://your-public-fastapi-host.example.com`
   - `NEXT_PUBLIC_SUPABASE_URL=https://YOUR_PROJECT.supabase.co` *(Mode A)*
   - `NEXT_PUBLIC_SUPABASE_ANON_KEY=YOUR_SUPABASE_ANON_KEY` *(Mode A)*
3. Build command: `npm run build`.
