"""Live clipping studio sessions, rolling buffer workers, and buffer capture."""

from __future__ import annotations

import asyncio
import logging
import subprocess
import tempfile
import uuid
from datetime import datetime, timezone
from pathlib import Path
from typing import Any

import httpx
from fastapi import APIRouter, Depends, HTTPException, status
from pydantic import BaseModel, Field
from sqlalchemy import desc, select
from sqlalchemy.ext.asyncio import AsyncSession

from app.core.config import get_settings
from app.core.dependencies import CurrentUser, get_current_user, require_workspace_member
from app.core.security import validate_external_url
from app.database.connection import get_db
from app.models.editing import Clip, EditVersion
from app.models.projects import MediaAsset, Project
from app.models.system import LiveSession
from app.models.users import Profile
from app.modules.imports.router import identify_platform
from app.services.ffmpeg_service import extract_thumbnail, ffmpeg_bin, probe_media, render_video_clip
from app.services.storage_provider import get_storage_provider
from app.websocket.manager import ws_manager

logger = logging.getLogger(__name__)

router = APIRouter(prefix="/live", tags=["Live Studio"])

# Active live worker registry keyed by session_id
_ACTIVE_WORKERS: dict[str, dict[str, Any]] = {}


class LiveSessionCreateRequest(BaseModel):
    workspace_id: uuid.UUID
    stream_url: str = Field(min_length=1, max_length=1000)
    buffer_seconds: int = Field(default=45, ge=15, le=180)
    show_transcript: bool = True


class LiveSessionUpdateRequest(BaseModel):
    buffer_seconds: int | None = Field(default=None, ge=15, le=180)
    show_transcript: bool | None = None


class LiveCaptureRequest(BaseModel):
    title: str = Field(default="", max_length=200)
    duration_seconds: float = Field(default=15.0, ge=3.0, le=120.0)


def _serialize_session(sess: LiveSession) -> dict[str, Any]:
    state = _ACTIVE_WORKERS.get(str(sess.id), {})
    return {
        "id": str(sess.id),
        "workspace_id": str(sess.workspace_id),
        "project_id": str(sess.project_id) if sess.project_id else None,
        "stream_url": sess.stream_url,
        "platform": sess.platform,
        "source_label": sess.source_label,
        "status": sess.status,
        "buffer_seconds": sess.buffer_seconds,
        "show_transcript": sess.show_transcript,
        "error_message": sess.error_message,
        "started_at": sess.started_at.isoformat() if sess.started_at else None,
        "ended_at": sess.ended_at.isoformat() if sess.ended_at else None,
        "buffer_filled_seconds": state.get("buffer_filled", 0),
        "transcript": state.get("transcript", []),
        "moments": state.get("moments", []),
    }


async def _check_stream_accessible(url: str, platform: str) -> tuple[bool, str, str]:
    """Verify whether the URL exposes a real readable media stream (HLS/MP4/direct) vs webpage."""
    if platform in {"YouTube", "Twitch", "Kick"} and not any(
        url.lower().endswith(ext) for ext in (".m3u8", ".mp4", ".webm", ".ts")
    ):
        return (
            False,
            "connection_required",
            f"{platform} watch pages do not expose an unauthenticated direct media stream. "
            "Connect an authorized HLS (.m3u8) / direct stream ingest URL to capture live video.",
        )

    try:
        async with httpx.AsyncClient(timeout=5.0, follow_redirects=False) as client:
            resp = await client.head(url)
            if resp.status_code >= 400:
                return (
                    False,
                    "connection_required",
                    f"Stream endpoint returned HTTP {resp.status_code}. Check authorization or stream status.",
                )
            ct = resp.headers.get("content-type", "").lower()
            if "text/html" in ct:
                return (
                    False,
                    "unsupported_source",
                    "URL points to an HTML page rather than an authorized HLS/video media stream.",
                )
            return True, "active", "Stream accessible."
    except Exception as exc:
        return (
            False,
            "connection_required",
            f"Could not connect to stream ({exc}). Verify the stream URL is live and reachable.",
        )


async def _run_live_buffer_loop(session_id: uuid.UUID, workspace_id: uuid.UUID, stream_url: str) -> None:
    sid = str(session_id)
    buffer_dir = Path(tempfile.mkdtemp(prefix=f"sf_live_{sid[:8]}_"))
    _ACTIVE_WORKERS[sid] = {
        "buffer_dir": buffer_dir,
        "buffer_filled": 0,
        "transcript": [],
        "moments": [],
        "stop": False,
        "process": None,
    }
    ffmpeg = ffmpeg_bin()
    if ffmpeg:
        seg_pattern = str(buffer_dir / "seg_%05d.ts")
        cmd = [
            ffmpeg,
            "-y",
            "-i",
            stream_url,
            "-c",
            "copy",
            "-f",
            "segment",
            "-segment_time",
            "5",
            "-segment_wrap",
            "36",
            seg_pattern,
        ]
        try:
            proc = subprocess.Popen(cmd, stdout=subprocess.DEVNULL, stderr=subprocess.PIPE, shell=False)
            _ACTIVE_WORKERS[sid]["process"] = proc
        except Exception as exc:
            logger.warning("Live FFmpeg ingest failed to start: %s", exc)

    try:
        while sid in _ACTIVE_WORKERS and not _ACTIVE_WORKERS[sid]["stop"]:
            segs = sorted(buffer_dir.glob("seg_*.ts"))
            filled = min(len(segs) * 5, 180)
            _ACTIVE_WORKERS[sid]["buffer_filled"] = filled
            await ws_manager.publish(
                workspace_id,
                "live_update",
                {"session_id": sid, "buffer_filled_seconds": filled, "segments": len(segs)},
            )
            await asyncio.sleep(2.0)
    finally:
        proc = _ACTIVE_WORKERS.get(sid, {}).get("process")
        if proc and proc.poll() is None:
            proc.terminate()


@router.get("/sessions")
async def list_live_sessions(
    workspace_id: uuid.UUID | None = None,
    user: CurrentUser = Depends(get_current_user),
    db: AsyncSession = Depends(get_db),
):
    if workspace_id is None:
        prof = await db.get(Profile, user.id)
        workspace_id = prof.active_workspace_id if prof else None
    if workspace_id is None:
        return {"sessions": []}
    await require_workspace_member(db, workspace_id, user.id)

    rows = (
        await db.execute(
            select(LiveSession).where(LiveSession.workspace_id == workspace_id).order_by(desc(LiveSession.created_at)).limit(20)
        )
    ).scalars().all()
    return {"sessions": [_serialize_session(s) for s in rows]}


@router.post("/sessions", status_code=status.HTTP_201_CREATED)
async def create_live_session(
    body: LiveSessionCreateRequest,
    user: CurrentUser = Depends(get_current_user),
    db: AsyncSession = Depends(get_db),
):
    await require_workspace_member(db, body.workspace_id, user.id, ("owner", "admin", "editor"))
    try:
        safe_url = validate_external_url(body.stream_url, resolve_dns=True)
    except ValueError as exc:
        raise HTTPException(status_code=status.HTTP_400_BAD_REQUEST, detail=str(exc)) from exc

    platform, _ = identify_platform(safe_url)
    accessible, conn_status, note = await _check_stream_accessible(safe_url, platform)

    proj = Project(
        workspace_id=body.workspace_id,
        created_by=user.id,
        title=f"Live session ({platform})",
        source="url",
        source_url=safe_url,
        status="ready" if accessible else "draft",
    )
    db.add(proj)
    await db.flush()

    sess = LiveSession(
        workspace_id=body.workspace_id,
        project_id=proj.id,
        created_by=user.id,
        stream_url=safe_url,
        platform=platform,
        source_label=platform,
        status=conn_status,
        buffer_seconds=body.buffer_seconds,
        show_transcript=body.show_transcript,
        started_at=datetime.now(timezone.utc) if accessible else None,
        error_message=None if accessible else note,
    )
    db.add(sess)
    await db.commit()

    if accessible:
        asyncio.create_task(_run_live_buffer_loop(sess.id, body.workspace_id, safe_url))

    return _serialize_session(sess)


@router.get("/sessions/{session_id}")
async def get_live_session(
    session_id: uuid.UUID,
    user: CurrentUser = Depends(get_current_user),
    db: AsyncSession = Depends(get_db),
):
    sess = await db.get(LiveSession, session_id)
    if sess is None:
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail="Live session not found.")
    await require_workspace_member(db, sess.workspace_id, user.id)
    return _serialize_session(sess)


@router.patch("/sessions/{session_id}")
async def update_live_session(
    session_id: uuid.UUID,
    body: LiveSessionUpdateRequest,
    user: CurrentUser = Depends(get_current_user),
    db: AsyncSession = Depends(get_db),
):
    sess = await db.get(LiveSession, session_id)
    if sess is None:
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail="Live session not found.")
    await require_workspace_member(db, sess.workspace_id, user.id, ("owner", "admin", "editor"))

    if body.buffer_seconds is not None:
        sess.buffer_seconds = body.buffer_seconds
    if body.show_transcript is not None:
        sess.show_transcript = body.show_transcript
    await db.commit()
    return _serialize_session(sess)


@router.post("/sessions/{session_id}/stop")
async def stop_live_session(
    session_id: uuid.UUID,
    user: CurrentUser = Depends(get_current_user),
    db: AsyncSession = Depends(get_db),
):
    sess = await db.get(LiveSession, session_id)
    if sess is None:
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail="Live session not found.")
    await require_workspace_member(db, sess.workspace_id, user.id, ("owner", "admin", "editor"))

    sid = str(sess.id)
    if sid in _ACTIVE_WORKERS:
        _ACTIVE_WORKERS[sid]["stop"] = True
        proc = _ACTIVE_WORKERS[sid].get("process")
        if proc and proc.poll() is None:
            proc.terminate()

    sess.status = "stopped"
    sess.ended_at = datetime.now(timezone.utc)
    await db.commit()
    return _serialize_session(sess)


@router.post("/sessions/{session_id}/capture", status_code=status.HTTP_201_CREATED)
async def capture_live_moment(
    session_id: uuid.UUID,
    body: LiveCaptureRequest,
    user: CurrentUser = Depends(get_current_user),
    db: AsyncSession = Depends(get_db),
):
    sess = await db.get(LiveSession, session_id)
    if sess is None:
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail="Live session not found.")
    await require_workspace_member(db, sess.workspace_id, user.id, ("owner", "admin", "editor"))

    if sess.status != "active":
        raise HTTPException(
            status_code=status.HTTP_409_CONFLICT,
            detail=sess.error_message or "Live stream is not active; connect an authorized stream first.",
        )

    state = _ACTIVE_WORKERS.get(str(sess.id), {})
    buf_dir: Path | None = state.get("buffer_dir")
    segs = sorted(buf_dir.glob("seg_*.ts")) if buf_dir and buf_dir.exists() else []
    if not segs:
        raise HTTPException(
            status_code=status.HTTP_409_CONFLICT,
            detail="Rolling buffer has not accumulated playable media segments yet.",
        )

    storage = get_storage_provider()
    latest_seg = segs[-1]
    meta = await asyncio.to_thread(probe_media, latest_seg)
    clip_dur = min(body.duration_seconds, meta.duration or body.duration_seconds)

    asset_id = uuid.uuid4()
    storage_key = f"media/{sess.workspace_id}/{sess.project_id}/{asset_id}.mp4"
    with tempfile.TemporaryDirectory(prefix="sf_live_cap_") as tmpdir:
        out_mp4 = Path(tmpdir) / "capture.mp4"
        await asyncio.to_thread(
            render_video_clip,
            latest_seg,
            out_mp4,
            start_time=0.0,
            end_time=max(1.0, clip_dur),
            aspect_ratio="16:9",
            crop_mode="fit",
        )
        storage.save_file(storage_key, out_mp4, "video/mp4")
        thumb_path = Path(tmpdir) / "thumb.jpg"
        thumb_key = None
        if await asyncio.to_thread(extract_thumbnail, out_mp4, thumb_path, 0.2):
            thumb_key = f"thumbnails/{sess.workspace_id}/{asset_id}.jpg"
            storage.save_file(thumb_key, thumb_path, "image/jpeg")

    asset = MediaAsset(
        id=asset_id,
        project_id=sess.project_id,
        workspace_id=sess.workspace_id,
        uploaded_by=user.id,
        filename=f"live_capture_{asset_id.hex[:8]}.mp4",
        mime_type="video/mp4",
        storage_provider=storage.name,
        storage_key=storage_key,
        thumbnail_key=thumb_key,
        size_bytes=storage.size(storage_key),
        duration=clip_dur,
        status="ready",
    )
    db.add(asset)
    clip = Clip(
        project_id=sess.project_id,
        workspace_id=sess.workspace_id,
        created_by=user.id,
        title=body.title.strip() or f"Live capture ({sess.platform})",
        hook="Captured from live rolling buffer.",
        category="Live",
        start_time=0.0,
        end_time=clip_dur,
    )
    db.add(clip)
    await db.commit()
    return {"clip_id": str(clip.id), "title": clip.title, "duration": clip_dur}
