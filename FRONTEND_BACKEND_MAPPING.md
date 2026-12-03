# Spliceform Studio — Frontend Audit & Backend Mapping

This document maps every page, component, store action, and mock/local-only behavior discovered in the existing Next.js frontend (`spliceform/src/`) to its corresponding FastAPI backend endpoints and database entities.

## 1. Complete Frontend Audit Summary (Existing State)

| Area | Current Implementation | Mock / Local-Only Behavior Found |
| :--- | :--- | :--- |
| **State & Persistence** | `src/stores/studio.ts` (`useStudio`) | Persists `projects`, `clips`, `creators`, `activeCreatorId`, `exportQueue`, `posts` in browser `localStorage` (`spliceform-studio-v1`), seeded from `src/data/studio.ts`. |
| **Media Files** | `src/services/media.ts`, `src/hooks/use-media-url.ts` | Uploaded videos stored in browser `IndexedDB` (`spliceform-media`); played via `URL.createObjectURL()`. Direct URLs checked via regex. |
| **Preferences** | `src/features/settings/preferences.ts` | Persists profile name/email, theme, motion, speech model, and AI provider config in `localStorage` (`spliceform-preferences`). API key kept in volatile React state only. |
| **Import** | `src/features/projects/import.tsx` | Reads duration/thumbnail in `<video>` + `<canvas>`, saves blob to IndexedDB, sets `status: "analyzing"` with `analysisStartedAt`. |
| **Analysis & Clip Discovery** | `src/features/projects/analysis.tsx` | Fake `setInterval` over `6.2s` advancing 7 static stages, static 57-bar `waveform`, and generating 3 hardcoded `examples` clips (`95, 91, 87` scores) at fixed fractions (`0.08–0.34`, `0.37–0.67`, `0.70–0.97`). |
| **Clip Library** | `src/features/projects/clips.tsx` | Filters/sorts Zustand clips, edits `title`/`start`/`end`, toggles `selected` and `exportQueue` locally. |
| **Editor** | `src/features/editor/*` | CSS-simulated preview (`aspect`, `crop`, `positionX/Y`, `safeZone`, `volume`, `muted`, `captionStyle`), `OfflineAudioContext` waveform (<=12MB/<=90s only), saves `EditorSettings` to Zustand. No versioning, no real smart-crop tracking, no real export. |
| **Export Queue** | `src/components/studio/shell.tsx` | Downloads a static JSON file `spliceform-edit-plan.json` instead of rendering real MP4/WebM video. |
| **Live Studio** | `src/features/live/index.tsx`, `demo.ts` | Loops `/media/sample.mp4`, reveals hardcoded `transcript` & `moments` by elapsed timer, displays static 64-bar `waveform`, creates fake clips in `live-demo-${creatorId}`. |
| **Publishing** | `src/features/publishing/*` | Platform cards hardcoded `"Not connected"`. Calendar & Post CRUD operate solely on `useStudio.posts`. |
| **Analytics** | `src/features/analytics/index.tsx`, `activity-data.ts` | `ActivityChart` renders hardcoded arrays (`7 days`, `30 days`, `90 days`). AI usage hardcoded `0 requests`. Counts read from Zustand. |
| **Storage** | `src/features/storage/index.tsx` | Sums `project.size` from Zustand and queries `navigator.storage.estimate()`. |
| **Creators / Workspaces** | `src/features/creators/index.tsx` | Manages creator profiles in `localStorage`. No multi-user workspace membership or roles. |
| **Authentication** | None | No login, registration, JWT session, or user isolation. |

---

## 2. Exact Component-to-Endpoint Mapping

### A. Global Shell & Auth
| Frontend Component / File | User Action / Lifecycle | Backend Endpoint(s) | Notes |
| :--- | :--- | :--- | :--- |
| `src/components/studio/shell.tsx` (`StudioShell`) | Initial hydration / session check | `GET /api/v1/auth/me` | Validates session; loads user profile & active workspace. |
| `StudioShell` -> Workspaces Dialog | Switch active workspace | `GET /api/v1/workspaces`, `PATCH /api/v1/users/me/preferences` | Persists active workspace across devices. |
| `StudioShell` -> Notifications Dialog | Open notifications / mark read | `GET /api/v1/notifications`, `POST /api/v1/notifications/read` | Real-time updates pushed over `/api/v1/ws`. |
| `StudioShell` -> Export Queue Dialog | View queued exports / trigger render / download MP4 | `GET /api/v1/exports`, `POST /api/v1/exports`, `GET /api/v1/exports/{id}/download` | Replaces `spliceform-edit-plan.json` with real FFmpeg export jobs + progress + downloadable MP4 (with JSON plan retained as secondary option). |
| `src/components/studio/panels.tsx` (`SearchPanel`) | `Ctrl+K` global search | `GET /api/v1/projects`, `GET /api/v1/clips` | Searches persisted projects and clips. |
| Auth Page / Dialog (`src/features/auth/*`) | Sign up, login, logout, reset password, verify email | `POST /api/v1/auth/register`, `POST /api/v1/auth/login`, `POST /api/v1/auth/logout`, `POST /api/v1/auth/forgot-password`, `POST /api/v1/auth/reset-password` | Uses Supabase Auth in Mode A; local JWT auth in Mode B. |

### B. Dashboard & Projects
| Frontend Component / File | User Action / Lifecycle | Backend Endpoint(s) | Notes |
| :--- | :--- | :--- | :--- |
| `src/features/projects/library.tsx` (`Dashboard`) | Load overview metrics, storage bar, recent projects & clips, activity | `GET /api/v1/workspaces/{wid}/projects`, `GET /api/v1/clips`, `GET /api/v1/analytics/overview`, `GET /api/v1/storage/summary` | Populates real project statuses, storage usage, and publishing status. |
| `src/features/projects/library.tsx` (`Projects`) | List, search, filter, sort projects | `GET /api/v1/workspaces/{wid}/projects?q=&status=&sort=` | Supports pagination and filtering. |
| `src/features/projects/import.tsx` (`ImportWorkspace`) | Upload video file (MP4/MOV/MKV/WEBM) | `POST /api/v1/projects`, `POST /api/v1/media/upload` (or signed URL + `POST /api/v1/media/{id}/complete`) | Server runs FFprobe for duration/resolution/FPS/audio and generates thumbnail. |
| `ImportWorkspace` | Import YouTube/Twitch/Kick or direct video URL | `POST /api/v1/imports/validate`, `POST /api/v1/projects` | Validates URL (SSRF-safe), extracts authorized metadata, stores `source_references`. |
| `ImportWorkspace` | Use sample footage | `POST /api/v1/projects` (`source: "sample"`) | Creates a real DB project pointing to server sample asset `/media/sample.mp4`. |
| `src/features/projects/analysis.tsx` (`Analysis`) | Start AI analysis / stream progress / view transcript & clips | `POST /api/v1/projects/{id}/analyze`, `GET /api/v1/projects/{id}/status`, `GET /api/v1/transcription/{project_id}`, `WS /api/v1/ws` | Replaces 6.2s fake timer with real Faster-Whisper + PySceneDetect + Ollama pipeline. |

### C. Clip Discovery & Library
| Frontend Component / File | User Action / Lifecycle | Backend Endpoint(s) | Notes |
| :--- | :--- | :--- | :--- |
| `src/features/projects/clips.tsx` (`Clips`) | Load clips, filter by project/category/selected/queued | `GET /api/v1/clips?project_id=&category=&selected=&queued=` | Loads AI-discovered `clips` and `clip_candidates`. |
| `Clips` -> Select toggle (`+` / check) | Select/deselect clip | `PATCH /api/v1/clips/{id}` | Persists `selected` flag. |
| `Clips` -> `EditDetails` modal | Edit clip title, start, end | `PATCH /api/v1/clips/{id}` | Validates timestamps against media duration. |
| `Clips` -> Remove clip modal | Delete clip | `DELETE /api/v1/clips/{id}` | Removes clip and associated edit versions. |
| `Clips` -> Toggle Export Queue | Queue clip for render / start export | `POST /api/v1/exports` / `DELETE /api/v1/exports/{id}` | Creates export job or queues clip. |
| `Clips` -> `ClipPreview` modal | Stream source media + real transcript | `GET /api/v1/media/{media_id}/stream` | HTTP Range streaming with auth token/signed URL. |

### D. Integrated Video Editor, Captions & Smart Reframing
| Frontend Component / File | User Action / Lifecycle | Backend Endpoint(s) | Notes |
| :--- | :--- | :--- | :--- |
| `src/features/editor/index.tsx` (`Editor` / `Workspace`) | Load clip, media stream, saved edit version & captions | `GET /api/v1/clips/{id}`, `GET /api/v1/editor/{clip_id}`, `GET /api/v1/captions/{clip_id}`, `GET /api/v1/media/{media_id}/stream` | Restores latest `edit_versions` and `caption_segments` on refresh/device switch. |
| `Workspace` -> Save edits (`Ctrl+S` / button) | Persist trim, frame, crop, captions, audio settings | `PUT /api/v1/editor/{clip_id}`, `PUT /api/v1/captions/{clip_id}` | Creates/updates versioned `edit_versions` and `caption_segments`. |
| `Workspace` -> Version History / Duplicate / Restore | View or restore prior edit versions | `GET /api/v1/editor/{clip_id}/versions`, `POST /api/v1/editor/{clip_id}/versions/{vid}/restore`, `POST /api/v1/editor/{clip_id}/duplicate` | Full edit version history. |
| `Workspace` -> Queue Export / Render Video | Launch FFmpeg render job | `POST /api/v1/exports` | Renders trimmed, reframed, captioned, volume-adjusted MP4 via Celery/FFmpeg. |
| `src/features/editor/inspector.tsx` (`Inspector`) | Choose `smart` crop mode | `POST /api/v1/reframing/{clip_id}/analyze`, `GET /api/v1/reframing/{clip_id}` | Runs OpenCV subject/face tracking to compute real crop keyframes used by FFmpeg. |
| `Inspector` -> Captions tab | Edit caption text, style, export SRT/VTT | `PUT /api/v1/captions/{clip_id}`, `GET /api/v1/captions/{clip_id}/export?format=srt|vtt` | Persists segment & style settings; exports SRT/VTT. |
| `src/features/editor/timeline.tsx` (`Timeline`) | Audio waveform peaks | `GET /api/v1/media/{media_id}/waveform` | Server-extracted waveform peaks so large videos also show accurate waveforms. |

### E. Live Clipping Studio
| Frontend Component / File | User Action / Lifecycle | Backend Endpoint(s) | Notes |
| :--- | :--- | :--- | :--- |
| `src/features/live/index.tsx` (`Live`) | Start/stop live session with stream URL or authorized feed | `POST /api/v1/live/sessions`, `POST /api/v1/live/sessions/{id}/stop`, `GET /api/v1/live/sessions/{id}` | Validates stream URL, checks authorized accessibility, manages rolling FFmpeg buffer & live Faster-Whisper transcript over `WS /api/v1/ws`. |
| `Live` -> Capture recent moment / moment button | Save rolling buffer slice as a real clip | `POST /api/v1/live/sessions/{id}/capture` | Extracts buffer segment via FFmpeg into a persistent clip & project. |
| `Live` -> Stream settings dialog | Update buffer window (30/45/60s) & transcript toggle | `PATCH /api/v1/live/sessions/{id}` | Updates live worker configuration. |

### F. Publishing & Social Integrations
| Frontend Component / File | User Action / Lifecycle | Backend Endpoint(s) | Notes |
| :--- | :--- | :--- | :--- |
| `src/features/publishing/index.tsx` (`Publishing`) | Load connected social accounts & posts | `GET /api/v1/integrations/accounts`, `GET /api/v1/publishing/posts` | Shows real connection status (connected/disconnected/credentials-unavailable). |
| `Publishing` -> Connect/Disconnect platform | OAuth initiation & disconnect | `POST /api/v1/integrations/{platform}/connect`, `GET /api/v1/integrations/{platform}/callback`, `DELETE /api/v1/integrations/{platform}` | Official OAuth2 flows for YouTube, Instagram, TikTok. |
| `src/features/publishing/post-form.tsx` (`PostForm`) | Schedule, edit, delete, or publish post | `POST /api/v1/publishing/posts`, `PATCH /api/v1/publishing/posts/{id}`, `DELETE /api/v1/publishing/posts/{id}`, `POST /api/v1/publishing/posts/{id}/publish` | Persists `scheduled_posts` and records `publishing_history`. |

### G. Creators/Workspaces, Analytics, Storage, Settings
| Frontend Component / File | User Action / Lifecycle | Backend Endpoint(s) | Notes |
| :--- | :--- | :--- | :--- |
| `src/features/creators/index.tsx` (`Creators`) | List, create, update, switch, delete workspaces + members | `GET /api/v1/workspaces`, `POST /api/v1/workspaces`, `PATCH /api/v1/workspaces/{id}`, `DELETE /api/v1/workspaces/{id}`, `POST /api/v1/workspaces/{id}/members`, `DELETE /api/v1/workspaces/{id}/members/{uid}` | Maps creator workspaces to `workspaces` + `workspace_members` with Owner/Admin/Editor/Viewer roles. |
| `src/features/analytics/index.tsx` (`Analytics`) | Load real activity series & pipeline metrics | `GET /api/v1/analytics/overview?range=7d|30d|90d&workspace_id=` | Replaces `activity-data.ts` hardcoded series with real PostgreSQL aggregations. |
| `src/features/storage/index.tsx` (`Storage`) | Load real storage quota, media breakdown, delete project/media | `GET /api/v1/storage/summary`, `DELETE /api/v1/projects/{id}`, `POST /api/v1/storage/cleanup` | Calculates real server + Supabase storage usage and deletes media files cleanly. |
| `src/features/settings/index.tsx` (`Settings`) | Account profile, preferences, AI provider (Ollama), speech model, account deletion | `PATCH /api/v1/users/me`, `PUT /api/v1/users/me/preferences`, `DELETE /api/v1/users/me`, `GET /api/v1/ai/providers`, `POST /api/v1/ai/providers/test`, `PUT /api/v1/ai/settings` | Tests real Ollama connectivity (`/api/tags`), lists installed local models, persists user preferences. |
