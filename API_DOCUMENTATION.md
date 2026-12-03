# Spliceform Studio — API Documentation (`/api/v1`)

All endpoints return JSON (`application/json`) unless streaming media or downloading files. Protected routes require `Authorization: Bearer <jwt>` (or `token` query param for WebSocket/HTML5 media streaming where headers are restricted, or signed HMAC media URLs).

Interactive OpenAPI/Swagger docs are served at `/docs` and `/redoc` in development.

## Standard Error Format
```json
{
  "error": {
    "code": "validation_error",
    "message": "Human-readable explanation",
    "details": {}
  }
}
```

## Module Endpoints

### 1. Auth (`/api/v1/auth`)
- `POST /auth/register` — Register user (Mode B local PG or proxies Supabase signUp).
- `POST /auth/login` — Authenticate with email + password, returns access/refresh tokens + user.
- `POST /auth/refresh` — Refresh access token.
- `POST /auth/logout` — Revoke/end session.
- `POST /auth/forgot-password` — Initiate password recovery email/token.
- `POST /auth/reset-password` — Complete password reset.
- `POST /auth/verify-email` — Verify email token (Mode B / callback sync).
- `GET /auth/me` — Return authenticated user profile & workspace summary; auto-provisions default workspace on first login.

### 2. Users (`/api/v1/users`)
- `GET /users/me` — Get current user profile & preferences.
- `PATCH /users/me` — Update display name, avatar, email metadata.
- `PUT /users/me/preferences` — Update theme, reducedMotion, language, ratio, speech settings, notification toggles.
- `DELETE /users/me` — Delete user account and owned data.

### 3. Workspaces (`/api/v1/workspaces`)
- `GET /workspaces` — List workspaces user belongs to.
- `POST /workspaces` — Create workspace (creator studio with creative defaults).
- `GET /workspaces/{workspace_id}` — Get workspace details + members.
- `PATCH /workspaces/{workspace_id}` — Update workspace name, avatar, color, defaults (`owner`/`admin`).
- `DELETE /workspaces/{workspace_id}` — Delete workspace (`owner` only).
- `POST /workspaces/{workspace_id}/members` — Invite/add member by email + role (`owner`/`admin`).
- `PATCH /workspaces/{workspace_id}/members/{user_id}` — Update member role (`owner`/`admin`).
- `DELETE /workspaces/{workspace_id}/members/{user_id}` — Remove member (`owner`/`admin`).

### 4. Projects (`/api/v1/projects`)
- `GET /projects?workspace_id=&q=&status=&sort=&limit=&offset=` — Paginated/filtered project list.
- `POST /projects` — Create project (`upload`, `url`, or `sample`).
- `GET /projects/{project_id}` — Project details, media metadata, latest processing job, clip count.
- `PATCH /projects/{project_id}` — Rename, update status, thumbnail, preferences.
- `POST /projects/{project_id}/duplicate` — Duplicate project & clips.
- `DELETE /projects/{project_id}` — Delete project, media files, and clips.
- `POST /projects/{project_id}/analyze` — Trigger full AI analysis pipeline (audio -> Faster-Whisper -> PySceneDetect -> Ollama -> clip candidates).
- `GET /projects/{project_id}/status` — Poll current analysis stage & progress.

### 5. Media (`/api/v1/media`)
- `POST /media/upload-init` — Validate file size/type/quota and return upload target (local endpoint or Supabase signed upload URL).
- `POST /media/upload` — Multipart / streaming upload to storage + FFprobe inspection + thumbnail generation.
- `POST /media/{media_id}/complete` — Finalize signed upload, run FFprobe inspection & thumbnail extraction.
- `GET /media/{media_id}` — Media asset metadata (duration, width, height, fps, codec, has_audio, size_bytes).
- `GET /media/{media_id}/stream` — Byte-range (`206 Partial Content`) video streaming (supports signed HMAC token).
- `GET /media/{media_id}/thumbnail` — Serve project/clip thumbnail image.
- `GET /media/{media_id}/waveform` — Extract/return normalized amplitude array for timeline UI.
- `DELETE /media/{media_id}` — Delete media file and update storage usage.

### 6. Imports (`/api/v1/imports`)
- `POST /imports/validate` — Validate YouTube/Twitch/Kick/direct URL (SSRF-safe) and retrieve authorized public metadata (oEmbed/direct FFprobe headers) without circumventing DRM.
- `GET /imports/{project_id}` — Retrieve `source_references` and acquisition guidance.

### 7. Transcription (`/api/v1/transcription`)
- `POST /transcription/{project_id}` — Run Faster-Whisper transcription on project media.
- `GET /transcription/{project_id}` — Get transcript metadata & timestamped segments/words.
- `GET /transcription/{project_id}/export?format=srt|vtt|txt` — Export full transcript.

### 8. AI Discovery & Provider Settings (`/api/v1/ai`)
- `GET /ai/providers` — List supported providers (Ollama primary local + optional compatible endpoints) & live Ollama availability.
- `GET /ai/ollama/models` — List models pulled in local Ollama instance (`/api/tags`).
- `POST /ai/providers/test` — Test connection to configured Ollama/provider URL.
- `PUT /ai/settings` — Save active AI provider/model settings for user/workspace.
- `GET /ai/usage` — Usage logs & latency/error stats.

### 9. Clips (`/api/v1/clips`)
- `GET /clips?workspace_id=&project_id=&category=&selected=&q=&sort=` — List clips.
- `POST /clips` — Create manual clip from a project range.
- `GET /clips/{clip_id}` — Get clip details, current edit version, captions.
- `PATCH /clips/{clip_id}` — Update title, hook, category, start, end, selected.
- `DELETE /clips/{clip_id}` — Delete clip.
- `GET /clips/candidates?project_id=` — List AI-generated `clip_candidates` with selection reasons.
- `POST /clips/candidates/{candidate_id}/promote` — Promote candidate to editable clip.

### 10. Captions (`/api/v1/captions`)
- `GET /captions/{clip_id}` — Get caption track, style settings, and segments.
- `PUT /captions/{clip_id}` — Save caption style & edited segments/text.
- `POST /captions/{clip_id}/generate` — Auto-populate clip captions from project transcript segments.
- `DELETE /captions/{clip_id}/segments/{segment_id}` — Remove a caption segment.
- `GET /captions/{clip_id}/export?format=srt|vtt` — Download SRT or WebVTT file.

### 11. Reframing (`/api/v1/reframing`)
- `POST /reframing/{clip_id}/analyze` — Run OpenCV face/subject tracking for target aspect ratio (`9:16`, `1:1`, `16:9`, `4:5`) and produce smoothed crop keyframes.
- `GET /reframing/{clip_id}` — Retrieve computed crop trajectory & manual overrides.
- `PUT /reframing/{clip_id}` — Save manual crop position/mode overrides.

### 12. Editor (`/api/v1/editor`)
- `GET /editor/{clip_id}` — Load active editing state (latest `edit_version` + clip + captions + reframing).
- `PUT /editor/{clip_id}` — Save a new `edit_version` (trim, aspect, crop, positionX/Y, safeZone, volume, muted, text overlays, export quality).
- `GET /editor/{clip_id}/versions` — List edit version history.
- `POST /editor/{clip_id}/versions/{version_id}/restore` — Restore an earlier edit version.
- `POST /editor/{clip_id}/duplicate` — Duplicate clip with its current edit configuration.

### 13. Live Studio (`/api/v1/live`)
- `GET /live/sessions?workspace_id=` — List live sessions.
- `POST /live/sessions` — Create & start live session (URL validation, authorized source check, rolling buffer window).
- `GET /live/sessions/{session_id}` — Get live session status, buffer metrics, transcript, detected moments.
- `PATCH /live/sessions/{session_id}` — Update buffer window (`30`/`45`/`60`s) or transcript toggle.
- `POST /live/sessions/{session_id}/stop` — Stop live worker session.
- `POST /live/sessions/{session_id}/capture` — Cut `[now - duration, now]` from rolling buffer via FFmpeg into a persisted project clip.

### 14. Exports & Rendering (`/api/v1/exports`)
- `GET /exports?workspace_id=&status=` — List export queue & history.
- `POST /exports` — Create and enqueue FFmpeg render job for a clip (using latest saved edit version + captions + reframing).
- `GET /exports/{export_id}` — Get export job status, progress %, error reason, output file info.
- `POST /exports/{export_id}/cancel` — Cancel pending/running export job.
- `POST /exports/{export_id}/retry` — Retry failed export job.
- `GET /exports/{export_id}/download` — Authorized download of rendered MP4 file.
- `DELETE /exports/{export_id}` — Remove queued/completed export record and file.

### 15. Publishing & Integrations (`/api/v1/publishing`, `/api/v1/integrations`)
- `GET /integrations/accounts?workspace_id=` — Connection status for YouTube, Instagram, TikTok + whether server OAuth credentials are configured.
- `POST /integrations/{platform}/connect` — Start OAuth2 flow (returns authorization URL with secure state).
- `GET /integrations/{platform}/callback` — Handle OAuth callback, exchange code, store encrypted tokens.
- `DELETE /integrations/{platform}?workspace_id=` — Disconnect social account.
- `GET /publishing/posts?workspace_id=` — List scheduled posts and publishing history.
- `POST /publishing/posts` — Schedule or immediately trigger a post.
- `PATCH /publishing/posts/{post_id}` — Edit scheduled post.
- `DELETE /publishing/posts/{post_id}` — Delete scheduled post.
- `POST /publishing/posts/{post_id}/publish` — Trigger publishing worker immediately.

### 16. Analytics, Storage & Notifications
- `GET /analytics/overview?workspace_id=&range=7d|30d|90d` — Real DB metrics, daily/weekly/monthly time series, pipeline counts, AI usage, storage summary.
- `GET /storage/summary?workspace_id=` — Byte usage by category (source, exports, thumbnails), workspace quota, project list.
- `POST /storage/cleanup?workspace_id=` — Purge expired temp files & orphaned render artifacts.
- `GET /notifications` — List user notifications.
- `POST /notifications/read` — Mark notification(s) as read.
- `WS /api/v1/ws?token=<jwt>&workspace_id=<uuid>` — Authenticated real-time channel for uploads, analysis stages, live studio transcripts/moments, export progress, publishing updates, and notifications.
