# Spliceform Studio — Implementation Roadmap

| Phase | Scope | Key Deliverables |
| :--- | :--- | :--- |
| **Phase 1** | **Audit & Architecture** | Full frontend audit; `BACKEND_ARCHITECTURE.md`, `FRONTEND_BACKEND_MAPPING.md`, `DATABASE_SCHEMA.md`, `API_DOCUMENTATION.md`, `IMPLEMENTATION_ROADMAP.md`, `FREE_SERVICES_AND_LIMITATIONS.md`. |
| **Phase 2** | **Supabase & Database Migrations** | SQL migrations (`001_initial_schema.sql`, `002_rls_policies.sql`, `003_local_auth.sql`), RLS helper functions & policies, migration runner script, local PostgreSQL + Redis `docker-compose.yml`, `.env.example`. |
| **Phase 3** | **FastAPI Foundation** | `backend/app/main.py`, Pydantic config, security (Supabase + local JWT verification, SSRF guard, signed URLs), SQLAlchemy async DB connection, error handling, `/api/v1` router, `/ws` manager. |
| **Phase 4** | **Auth, Users, Workspaces & Projects** | `/auth`, `/users`, `/workspaces`, `/projects` endpoints, RBAC enforcement, project duplication & deletion. |
| **Phase 5** | **Media Uploads & Storage** | Storage abstraction (`LocalStorageProvider`, `SupabaseStorageProvider`), chunked/multipart upload, FFprobe metadata inspection, FFmpeg thumbnail & waveform extraction, `/storage` endpoints & quota tracking. |
| **Phase 6** | **AI Transcription** | Faster-Whisper integration (CPU `int8` default, auto-download tiny/base/small models), audio extraction via FFmpeg, word/segment persistence, SRT/VTT export. |
| **Phase 7** | **AI Clip Discovery** | PySceneDetect + OpenCV audio/motion scoring + Ollama LLM prompt ranking (`llama3.2`/`qwen2.5` etc.), explicit error on missing Ollama, AI provider/usage endpoints. |
| **Phase 8** | **Captions & Smart Reframing** | Editable `caption_tracks`/`caption_segments`, SRT/VTT generator, OpenCV face/subject detection + smoothed crop trajectory for `9:16`, `1:1`, `16:9`, `4:5`. |
| **Phase 9** | **Editor Persistence** | Versioned `edit_versions` API, restore/duplicate endpoints, full sync with existing editor UI. |
| **Phase 10** | **Video Rendering Engine** | Celery + Redis (with local thread/async fallback) FFmpeg rendering pipeline: trim, crop/smart-reframe/blur-backdrop, burned-in styled captions (ASS/subtitles), audio volume/mute, MP4 download & progress via WS. |
| **Phase 11** | **Live Clipping Studio** | Dedicated live worker sessions, authorized stream ingestion/rolling buffer via FFmpeg, live Faster-Whisper chunks, real-time WS events, buffer clip capture. |
| **Phase 12** | **Social Media Publishing** | Official OAuth2 flows & encrypted token storage for YouTube, Instagram, TikTok; scheduled post worker; publishing history; clear `"Credentials/Connection Required"` states when OAuth app keys aren't set. |
| **Phase 13** | **Analytics & Notifications** | Real SQL time-series aggregations (`7d`, `30d`, `90d`), persistent notifications + WS broadcast. |
| **Phase 14** | **Frontend Integration, Testing & Deployment** | Typed Next.js API/WS/Supabase client, connect all 13 studio pages & shell without redesigning UI, comprehensive Pytest + HTTPX suite, Playwright verification, Vercel config & setup docs. |
