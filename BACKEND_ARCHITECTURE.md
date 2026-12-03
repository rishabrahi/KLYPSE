# Spliceform Studio — Backend Architecture

## 1. Architectural Overview

Spliceform Studio uses a **decoupled four-tier zero-budget architecture** that separates public web UI delivery from stateful database/auth, REST/WebSocket orchestration, and CPU/GPU-heavy media and AI processing.

```
+-------------------------------------------------------------------+
|  Browser (Next.js 16 / React 19 / TypeScript / Tailwind CSS)      |
|  - Vercel Hosting (Production) / localhost:3000 (Dev)             |
|  - Supabase Auth client (JWT session & refresh)                   |
|  - Typed API Client + WebSocket Client (real-time job progress)   |
+---------------------+-------------------------+-------------------+
                      | HTTPS / WSS (Bearer JWT)| Direct Signed Upload
                      v                         v
+-----------------------------------+   +---------------------------+
|  FastAPI Backend (Python 3.12+)   |   | Storage Abstraction       |
|  - JWT Auth (Supabase / Local)    |   | - Local FS (Dev/Worker)   |
|  - Workspace & RBAC Enforcement   |   | - Supabase Storage (Opt.) |
|  - REST /api/v1/* & /ws/*         |   +-------------+-------------+
|  - FFprobe inspection & validation|                 |
|  - Redis Pub/Sub -> WebSocket     |                 |
+--------+-----------------+--------+                 |
         |                 |                          |
         v                 v                          v
+----------------+  +--------------+   +----------------------------+
| PostgreSQL     |  | Redis        |   | Processing Workers         |
| - Supabase PG  |  | - Task Queue |   | - Celery / Background Pool |
|   (Mode A)     |  | - Pub/Sub    |   | - FFmpeg / FFprobe         |
| - Local PG     |  |   Events     |   | - Faster-Whisper (CPU/GPU) |
|   (Mode B)     |  +------+-------+   | - Ollama (Local LLM)       |
| - RLS Policies |         |           | - PySceneDetect + OpenCV   |
+----------------+         +---------->| - Live Stream Worker       |
                                       | - Scheduled Post Worker    |
                                       +----------------------------+
```

## 2. Deployment & Runtime Modes

Because Vercel Serverless Functions have strict execution time, memory, and binary limits, **no FFmpeg, Faster-Whisper, PySceneDetect, OpenCV, or Ollama workloads ever run inside Vercel**.

### Mode A — Supabase + Local/Self-Hosted Backend (Default Cloud-Hybrid)
- **Frontend**: Deployed on Vercel (or local `next dev`).
- **Database & Auth**: Supabase PostgreSQL + Supabase Auth (JWT RS256/HS256 verification) + Row Level Security (RLS).
- **Storage**: Supabase Storage (free tier: 1 GB) for thumbnails, small avatars, and optional exports, paired with local filesystem storage for large source videos and FFmpeg scratch files (or full local storage to avoid exceeding the 1 GB / 2 GB egress free limits).
- **Backend & Workers**: FastAPI + Redis + Celery/worker processes running locally or on a dedicated Docker host.

### Mode B — Fully Local Development (100% Offline / Zero External Account)
- **Frontend**: `localhost:3000`.
- **Database & Auth**: Local PostgreSQL (via Docker Compose) + built-in HS256 JWT auth endpoints (`/api/v1/auth/*`) compatible with the same user/session contract.
- **Storage**: Local filesystem (`./storage_data`) with signed time-limited HMAC download/upload URLs served by FastAPI.
- **Queue & Pub/Sub**: Local Redis (via Docker Compose) or in-process fallback queue for single-machine development when Redis is absent.

## 3. Backend Directory Structure

```text
backend/
├── app/
│   ├── main.py                      # FastAPI app factory, CORS, lifespan, routers
│   ├── core/
│   │   ├── config.py                # Pydantic BaseSettings (.env loading, modes)
│   │   ├── security.py              # JWT verification (Supabase & local), HMAC signed URLs, SSRF guard
│   │   ├── dependencies.py          # CurrentUser, WorkspaceAccess, DB session, storage DI
│   │   ├── logging.py               # Structured logging
│   │   └── rate_limit.py            # Lightweight sliding-window / Redis rate limiter
│   ├── database/
│   │   ├── connection.py            # Async SQLAlchemy 2.0 engine & sessionmaker
│   │   └── base.py                  # DeclarativeBase + UUID/timestamp mixins
│   ├── models/                      # SQLAlchemy ORM models matching SQL migrations
│   ├── schemas/                     # Pydantic v2 request/response schemas
│   ├── services/
│   │   ├── storage_provider.py      # Abstract StorageProvider + LocalStorage + SupabaseStorage
│   │   ├── ffmpeg_service.py        # Safe subprocess FFmpeg/FFprobe wrapper (no shell=True)
│   │   ├── transcription_service.py # Faster-Whisper runner (CPU int8 / GPU float16)
│   │   ├── scene_service.py         # PySceneDetect + OpenCV audio/motion/face analysis
│   │   ├── llm_service.py           # Replaceable AI provider (Ollama primary, OpenAI-compat optional)
│   │   └── reframing_service.py     # OpenCV Haar/DNN face & subject tracking + crop smoothing
│   ├── modules/
│   │   ├── auth/                    # Login, register, refresh, password reset, profile sync
│   │   ├── users/                   # User profile, preferences, account deletion
│   │   ├── workspaces/              # Workspaces (creators), members, roles, invites
│   │   ├── projects/                # Project CRUD, duplicate, status, analysis trigger
│   │   ├── media/                   # Chunked/direct upload, FFprobe metadata, thumbnails, streaming
│   │   ├── imports/                 # YouTube/Twitch/Kick URL validation & authorized metadata
│   │   ├── transcription/           # Transcript jobs, segments, word timestamps, SRT/VTT
│   │   ├── ai/                      # Provider settings, model checks (Ollama), usage logging
│   │   ├── clip_discovery/          # Multi-signal clip pipeline orchestration & ranking
│   │   ├── captions/                # Caption tracks, segments, style config, SRT/VTT export
│   │   ├── reframing/               # Auto-reframe crop calculation & keyframes
│   │   ├── editing/                 # Versioned edit_versions, restore, duplicate
│   │   ├── live/                    # Live session lifecycle, rolling buffer, live capture
│   │   ├── rendering/               # FFmpeg filtergraph builder for trim/crop/captions/audio
│   │   ├── exports/                 # Export queue, jobs, progress, signed download, history
│   │   ├── publishing/              # Scheduled posts, publishing history, platform status
│   │   ├── integrations/            # YouTube/Instagram/TikTok OAuth2 PKCE/state & token refresh
│   │   ├── analytics/               # Real SQL aggregations (daily/weekly/monthly, workspace)
│   │   ├── storage/                 # Usage calculation, workspace quotas, cleanup
│   │   └── notifications/           # Persistent notifications + read tracking
│   ├── workers/
│   │   ├── celery_app.py            # Celery config (Redis broker/backend) + eager fallback
│   │   └── tasks.py                 # Background tasks: analyze, transcribe, render, publish, live
│   ├── websocket/
│   │   └── manager.py               # Authenticated WS connections + Redis pub/sub bridge
│   └── api/
│       └── v1/
│           └── router.py            # Mounts all module routers under /api/v1
├── migrations/                      # Numbered SQL migrations (shared for Supabase & local PG)
├── tests/                           # Pytest + HTTPX async test suite
├── Dockerfile
├── docker-compose.yml
├── requirements.txt
└── .env.example
```

## 4. Security Architecture

1. **Authentication**: FastAPI verifies Supabase JWTs (via `SUPABASE_JWT_SECRET` or JWKS) in Mode A, or locally issued HS256 JWTs in Mode B. User identity is always extracted from the verified token claims (`sub`), never from request bodies.
2. **Authorization & RLS**:
   - Every workspace-scoped query checks `workspace_members` role (`owner`, `admin`, `editor`, `viewer`) in FastAPI dependencies.
   - PostgreSQL Row Level Security (RLS) policies mirror these checks directly at the database layer using `auth.uid()`.
   - `SUPABASE_SERVICE_ROLE_KEY` is strictly server-side only and never shipped to `NEXT_PUBLIC_*`.
3. **Media & Command Safety**:
   - All `ffmpeg` and `ffprobe` invocations pass explicit argument lists (`subprocess.run([...], shell=False)`), never string-interpolated shell commands.
   - File paths are resolved inside a canonical storage root using UUID keys, preventing path traversal.
   - Upload validation checks MIME type, extension allowlist (`mp4`, `mov`, `mkv`, `webm`, `m4v`, `ogv`), magic bytes via FFprobe, and size quotas.
   - URL imports validate scheme (`http`/`https`), block private/loopback/link-local IP ranges (SSRF protection), and never attempt DRM/auth circumvention.
4. **OAuth & Credentials**:
   - Social OAuth flows generate signed random `state` nonces stored with short TTL.
   - OAuth access/refresh tokens are encrypted at rest using Fernet/AES derived from a server secret before storing in `social_accounts`.
