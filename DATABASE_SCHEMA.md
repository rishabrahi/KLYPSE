# Spliceform Studio — PostgreSQL Database Schema

All tables use `UUID` primary keys (`gen_random_uuid()`), UTC `TIMESTAMPTZ` timestamps (`created_at`, `updated_at`), explicit foreign keys with intentional `ON DELETE` rules, performance indexes, and PostgreSQL Row Level Security (RLS).

## 1. Entity Overview

| Table | Purpose | Parent / Ownership |
| :--- | :--- | :--- |
| `profiles` | App user profile, preferences, active workspace, quota | `auth.users(id)` (Mode A) / self-managed (Mode B) |
| `workspaces` | Creator studios / channel workspaces & creative defaults | `owner_id -> profiles(id)` |
| `workspace_members` | Multi-user RBAC (`owner`, `admin`, `editor`, `viewer`) | `workspace_id`, `user_id` |
| `projects` | Video editing projects (upload, url, sample) | `workspace_id`, `created_by -> profiles(id)` |
| `media_assets` | Physical video/audio files, FFprobe metadata, storage path | `project_id`, `workspace_id` |
| `source_references` | Validated external URLs (YouTube, Twitch, Kick, direct) | `project_id` |
| `transcripts` | Speech-to-text job metadata, detected language, model used | `project_id`, `media_asset_id` |
| `transcript_segments` | Timestamped segments & word-level JSONB timestamps | `transcript_id` |
| `clip_candidates` | AI-discovered candidate moments, scores, selection reasons | `project_id` |
| `clips` | Saved/editable short-form clips in library | `project_id`, `workspace_id`, optional `candidate_id` |
| `edit_versions` | Versioned editor state (trim, aspect, crop, smart-crop, audio, overlays) | `clip_id`, `created_by` |
| `caption_tracks` | Active caption configuration & style per clip | `clip_id` |
| `caption_segments` | Editable timestamped caption cues & word timings | `caption_track_id` |
| `processing_jobs` | Unified job tracking for transcription, discovery, reframing | `workspace_id`, `project_id` |
| `export_jobs` | FFmpeg render queue, settings snapshot, progress, output asset | `clip_id`, `workspace_id`, `edit_version_id` |
| `live_sessions` | Live clipping stream sessions, rolling buffer config & status | `workspace_id`, `project_id` |
| `social_accounts` | Connected YouTube/Instagram/TikTok accounts & encrypted tokens | `workspace_id`, `user_id` |
| `scheduled_posts` | Publishing calendar queue entries | `clip_id`, `workspace_id`, `social_account_id` |
| `publishing_history` | Immutable execution attempts & platform post IDs/errors | `scheduled_post_id` |
| `notifications` | User/workspace notifications (job complete, export ready, publish) | `user_id`, `workspace_id` |
| `ai_usage_records` | Logged Ollama/transcription runs, duration, token counts, status | `workspace_id`, `user_id` |
| `storage_records` | Tracked files (source, proxy, export, thumbnail) for quota accounting | `workspace_id`, `user_id` |
| `audit_logs` | Security-relevant events (auth, role changes, deletes, OAuth) | `user_id`, `workspace_id` |

## 2. Key Constraints & Relationships

- **Cascade Deletes**:
  - Deleting a `workspace` cascades to `workspace_members`, `projects`, `clips`, `live_sessions`, `social_accounts`, `scheduled_posts`, `storage_records`.
  - Deleting a `project` cascades to `media_assets`, `source_references`, `transcripts`, `clip_candidates`, `clips`, `processing_jobs`.
  - Deleting a `clip` cascades to `edit_versions`, `caption_tracks` (`caption_segments`), `export_jobs`, `scheduled_posts`.
- **Unique Constraints**:
  - `workspace_members(workspace_id, user_id)` unique.
  - `edit_versions(clip_id, version_number)` unique.
  - `social_accounts(workspace_id, platform, external_account_id)` unique.
- **Indexes**:
  - Foreign keys indexed (`workspace_id`, `project_id`, `clip_id`, `user_id`).
  - Status & timeline indexes: `projects(workspace_id, status, created_at DESC)`, `export_jobs(workspace_id, status, created_at DESC)`, `scheduled_posts(workspace_id, scheduled_at)`, `notifications(user_id, read_at, created_at DESC)`.

## 3. Row Level Security (RLS) Design

Helper SQL functions (`SECURITY DEFINER`) evaluate membership cleanly without recursive policy loops:
- `public.is_workspace_member(ws_id uuid)` — true if `auth.uid()` is in `workspace_members` for `ws_id`.
- `public.has_workspace_role(ws_id uuid, allowed_roles text[])` — true if `auth.uid()` holds one of `allowed_roles`.

Policy matrix:
- `profiles`: user can `SELECT`/`UPDATE` only `id = auth.uid()`.
- `workspaces`: `SELECT` for members; `INSERT` if `owner_id = auth.uid()`; `UPDATE`/`DELETE` for `owner`/`admin` (delete `owner` only).
- `workspace_members`: `SELECT` for members; `INSERT`/`UPDATE`/`DELETE` for `owner`/`admin`.
- `projects`, `media_assets`, `clips`, `edit_versions`, `caption_tracks`, `caption_segments`, `export_jobs`, `scheduled_posts`, `live_sessions`:
  - `SELECT`: any workspace member (`owner`, `admin`, `editor`, `viewer`).
  - `INSERT`/`UPDATE`/`DELETE`: `owner`, `admin`, or `editor`.
- `social_accounts`, `audit_logs`: `SELECT` for `owner`/`admin`; tokens never exposed in client views.
- `notifications`: `SELECT`/`UPDATE` where `user_id = auth.uid()`.

## 4. Migration Strategy

All SQL migrations live in `backend/migrations/` (`001_initial_schema.sql`, `002_rls_policies.sql`, `003_auth_local_support.sql`) and are applied sequentially via a lightweight Python migration runner (`backend/scripts/migrate.py`) or directly in the Supabase SQL Editor. This avoids competing Alembic vs Supabase SQL migration states while keeping both Mode A (Supabase) and Mode B (Local PostgreSQL) 100% consistent.
