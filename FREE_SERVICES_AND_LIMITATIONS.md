# Spliceform Studio — Free Services, Quotas & Technical Limitations

This document records every external service, local open-source tool, free-tier limit, and genuine platform limitation under the **absolute zero-budget constraint**.

## 1. Zero-Budget Stack Summary

| Capability | Chosen Free / Open-Source Technology | Cost | Limits / Notes |
| :--- | :--- | :--- | :--- |
| **Frontend Hosting** | Vercel Hobby Plan | $0 | 100 GB bandwidth/mo, serverless functions NOT used for video/AI. |
| **Database & Auth** | Supabase Free Tier (Mode A) or Local PostgreSQL 16 (Mode B) | $0 | Supabase Free: 500 MB DB, 50k MAU, pauses after 7 days of inactivity. Local PG: unlimited. |
| **File Storage** | Local Filesystem (default for raw video/renders) + Supabase Storage Free Tier (optional for thumbnails/small exports) | $0 | Supabase Storage Free: 1 GB storage, 2 GB cached egress/mo. Large raw videos should stay on local storage to prevent quota exhaustion. |
| **Task Queue & Pub/Sub** | Redis (local Docker / local service) + Celery | $0 | In-process fallback executor provided when Redis is unavailable in dev. |
| **Video Processing** | FFmpeg, FFprobe, OpenCV | $0 | Local CPU/GPU execution; requires `ffmpeg` & `ffprobe` binaries installed on host/Docker. |
| **Speech Transcription** | Faster-Whisper (`tiny`, `base`, `small` on CPU `int8`) | $0 | Runs locally without OpenAI API keys. CPU `base`/`tiny` works without NVIDIA GPU. |
| **Scene & Subject Detection** | PySceneDetect + OpenCV Haar/DNN detectors | $0 | Runs locally on CPU; zero external API cost. |
| **AI Clip Ranking** | Ollama (local LLM, e.g., `llama3.2:3b`, `qwen2.5:3b`) | $0 | Runs locally. Requires Ollama running on host (`http://localhost:11434`). If unavailable, backend returns an explicit configuration error rather than fake scores. |
| **Social Publishing** | Official OAuth 2.0 APIs (YouTube Data API v3, Instagram Graph API, TikTok Content Posting API) | $0 | Developer API registration is free, but **production publishing requires user-provided OAuth app credentials and platform review** (especially TikTok & Instagram Business/Creator accounts). |

## 2. Hosting & Deployment Reality Check

- **Vercel cannot run FFmpeg, Faster-Whisper, PySceneDetect, or Ollama** due to serverless function bundle size (250 MB) and execution timeouts (10–60s).
- Therefore, **FastAPI and Celery processing workers run as a separate backend service**:
  - In **local development / self-hosted mode**, FastAPI + workers + Ollama run on the user's machine (Windows / WSL2 / Docker).
  - For a **publicly deployed Vercel frontend** to reach a backend, FastAPI must be deployed to a machine/VPS or free tunnel (e.g., Cloudflare Tunnel to user's workstation, or a container host with sufficient RAM/CPU). Free PaaS tiers (like Render free 512 MB RAM) cannot comfortably run Faster-Whisper + FFmpeg + Ollama simultaneously, so local/self-hosted Docker worker execution is the recommended zero-budget production processing topology.

## 3. Platform Import & Live Stream Limitations

- **YouTube, Twitch, Kick URLs**: Providing a public watch URL does **not** automatically grant download rights or bypass DRM/authentication/platform ToS.
  - Spliceform validates the URL (with SSRF protection), identifies the platform, retrieves authorized public metadata (e.g., oEmbed title/thumbnail/author), and records a `source_reference`.
  - If direct media playback/extraction is not legally or technically accessible (e.g., non-direct HTML watch pages or DRM streams), the UI clearly instructs the user to upload the original video file or provide a direct authorized media stream URL (`.mp4`, `.webm`, HLS `.m3u8` they own/authorize).
- **Live Clipping Studio**:
  - Real live clipping requires an accessible, authorized stream endpoint (e.g., RTMP/HLS/HTTP stream URL or local ingest source) reachable by the FFmpeg live worker.
  - Platform watch URLs that do not expose a direct authorized stream enter a `connection_required` / `unsupported_source` state rather than masquerading sample footage as a live broadcast.

## 4. Social Publishing Limitations

- **YouTube Shorts**: Requires free Google Cloud Console project + YouTube Data API v3 OAuth client ID/secret; unverified apps upload videos as `private` until Google verification.
- **Instagram Reels**: Requires a Meta Developer App, Instagram Professional (Creator/Business) account linked to a Facebook Page, and `instagram_content_publish` permission.
- **TikTok**: Requires a TikTok for Developers app with Content Posting API approval; unapproved sandbox apps are restricted to private/draft uploads for registered test users.
- When platform OAuth credentials (`YOUTUBE_CLIENT_ID`, `INSTAGRAM_CLIENT_ID`, `TIKTOK_CLIENT_KEY`, etc.) are not configured in `.env`, the integration endpoints cleanly report `credentials_missing` and the UI remains honest (`Connection required` / `Not configured`).

## 5. Local Machine Environment Findings (Observed During Audit)

- **Node.js**: `v26.13.1` and `npm 11.20.0` are installed.
- **Python**: `Python 3.13.14` is installed at `C:\Users\rishx\AppData\Local\Python\bin\python.exe`.
- **WSL2**: `archlinux` distribution is present (`Stopped`).
- **Missing on Host PATH currently**: `ffmpeg`, `ffprobe`, `docker`, `ollama` were not found on the Windows host PATH during initial audit. We will handle graceful checks/clear setup scripts and instructions in `README.md` / setup docs, and keep Python tests runnable without requiring paid services or GPU.
