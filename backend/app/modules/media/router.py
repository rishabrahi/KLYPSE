"""Media upload, FFprobe metadata inspection, thumbnail, waveform, and Range streaming."""

from __future__ import annotations

import asyncio
import mimetypes
import tempfile
import uuid
from pathlib import Path

from fastapi import APIRouter, Depends, File, Form, HTTPException, Query, Request, UploadFile, status
from fastapi.responses import FileResponse, Response, StreamingResponse
from pydantic import BaseModel, Field
from sqlalchemy import func, select
from sqlalchemy.ext.asyncio import AsyncSession

from app.core.config import get_settings
from app.core.dependencies import (
    CurrentUser,
    get_current_user,
    get_optional_user,
    record_audit,
    require_workspace_member,
)
from app.core.security import sign_media_token, verify_media_token
from app.database.connection import get_db
from app.models.projects import MediaAsset, Project
from app.models.system import StorageRecord
from app.models.users import Workspace
from app.services.ffmpeg_service import extract_thumbnail, extract_waveform_peaks, probe_media
from app.services.storage_provider import get_storage_provider

router = APIRouter(prefix="/media", tags=["Media"])

ALLOWED_EXTENSIONS = {".mp4", ".mov", ".mkv", ".webm", ".m4v", ".ogv"}


class UploadInitRequest(BaseModel):
    project_id: uuid.UUID
    filename: str = Field(min_length=1, max_length=255)
    size_bytes: int = Field(gt=0)
    mime_type: str = "video/mp4"


def _validate_upload_meta(filename: str, size_bytes: int, mime_type: str) -> str:
    settings = get_settings()
    ext = Path(filename).suffix.lower()
    if ext not in ALLOWED_EXTENSIONS:
        raise HTTPException(
            status_code=status.HTTP_400_BAD_REQUEST,
            detail=f"Unsupported video format '{ext}'. Supported: MP4, MOV, MKV, WEBM.",
        )
    if mime_type and not (mime_type.startswith("video/") or mime_type == "application/octet-stream"):
        raise HTTPException(status_code=status.HTTP_400_BAD_REQUEST, detail="Uploaded file must be a video.")
    if size_bytes > settings.max_upload_bytes:
        raise HTTPException(
            status_code=status.HTTP_413_REQUEST_ENTITY_TOO_LARGE,
            detail=f"File exceeds maximum allowed size of {settings.MAX_UPLOAD_MB} MB.",
        )
    return ext


async def _check_workspace_quota(db: AsyncSession, workspace_id: uuid.UUID, incoming_bytes: int) -> None:
    ws = await db.get(Workspace, workspace_id)
    if ws is None:
        return
    used = (
        await db.execute(
            select(func.coalesce(func.sum(StorageRecord.size_bytes), 0)).where(
                StorageRecord.workspace_id == workspace_id
            )
        )
    ).scalar_one()
    if int(used) + incoming_bytes > ws.storage_quota_bytes:
        raise HTTPException(
            status_code=status.HTTP_507_INSUFFICIENT_STORAGE,
            detail="Workspace storage quota exceeded. Delete unused media or exports first.",
        )


def _serialize_asset(asset: MediaAsset) -> dict:
    sig = sign_media_token(str(asset.id), "media_stream", expires_seconds=7200)
    thumb_sig = sign_media_token(str(asset.id), "media_thumb", expires_seconds=7200)
    return {
        "id": str(asset.id),
        "project_id": str(asset.project_id),
        "workspace_id": str(asset.workspace_id),
        "filename": asset.filename,
        "mime_type": asset.mime_type,
        "storage_provider": asset.storage_provider,
        "size_bytes": asset.size_bytes,
        "duration": asset.duration,
        "width": asset.width,
        "height": asset.height,
        "fps": asset.fps,
        "codec": asset.codec,
        "has_audio": asset.has_audio,
        "audio_codec": asset.audio_codec,
        "status": asset.status,
        "stream_url": f"/api/v1/media/{asset.id}/stream?sig={sig}",
        "thumbnail_url": f"/api/v1/media/{asset.id}/thumbnail?sig={thumb_sig}" if asset.thumbnail_key else "",
    }


@router.post("/upload-init")
async def init_upload(
    body: UploadInitRequest,
    user: CurrentUser = Depends(get_current_user),
    db: AsyncSession = Depends(get_db),
):
    proj = await db.get(Project, body.project_id)
    if proj is None:
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail="Project not found.")
    await require_workspace_member(db, proj.workspace_id, user.id, ("owner", "admin", "editor"))
    ext = _validate_upload_meta(body.filename, body.size_bytes, body.mime_type)
    await _check_workspace_quota(db, proj.workspace_id, body.size_bytes)

    asset_id = uuid.uuid4()
    storage_key = f"media/{proj.workspace_id}/{proj.id}/{asset_id}{ext}"
    settings = get_settings()

    # For Supabase Storage signed uploads when configured & within Supabase free tier
    signed_upload_url = None
    provider = settings.STORAGE_PROVIDER
    if provider == "supabase" and settings.SUPABASE_URL and settings.SUPABASE_SERVICE_ROLE_KEY:
        try:
            from supabase import create_client

            client = create_client(settings.SUPABASE_URL, settings.SUPABASE_SERVICE_ROLE_KEY)
            res = client.storage.from_(settings.SUPABASE_STORAGE_BUCKET).create_signed_upload_url(storage_key)
            signed_upload_url = res.get("signed_url") or res.get("signedURL")
        except Exception:
            provider = "local"

    asset = MediaAsset(
        id=asset_id,
        project_id=proj.id,
        workspace_id=proj.workspace_id,
        uploaded_by=user.id,
        filename=Path(body.filename).name[:255],
        mime_type=body.mime_type,
        storage_provider=provider,
        storage_key=storage_key,
        size_bytes=body.size_bytes,
        status="pending",
    )
    db.add(asset)
    await db.commit()

    return {
        "media_id": str(asset.id),
        "storage_provider": provider,
        "storage_key": storage_key,
        "signed_upload_url": signed_upload_url,
        "direct_upload_endpoint": f"/api/v1/media/upload",
    }


@router.post("/upload", status_code=status.HTTP_201_CREATED)
async def upload_media(
    project_id: uuid.UUID = Form(...),
    file: UploadFile = File(...),
    user: CurrentUser = Depends(get_current_user),
    db: AsyncSession = Depends(get_db),
):
    proj = await db.get(Project, project_id)
    if proj is None:
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail="Project not found.")
    await require_workspace_member(db, proj.workspace_id, user.id, ("owner", "admin", "editor"))

    filename = Path(file.filename or "video.mp4").name
    mime = file.content_type or mimetypes.guess_type(filename)[0] or "video/mp4"
    ext = _validate_upload_meta(filename, 1, mime)
    settings = get_settings()

    storage = get_storage_provider()
    asset_id = uuid.uuid4()
    storage_key = f"media/{proj.workspace_id}/{proj.id}/{asset_id}{ext}"

    with tempfile.TemporaryDirectory(prefix="sf_upload_") as tmpdir:
        tmp_path = Path(tmpdir) / f"upload{ext}"
        total_bytes = 0
        with tmp_path.open("wb") as out:
            while chunk := await file.read(1024 * 1024):
                total_bytes += len(chunk)
                if total_bytes > settings.max_upload_bytes:
                    raise HTTPException(
                        status_code=status.HTTP_413_REQUEST_ENTITY_TOO_LARGE,
                        detail=f"File exceeds maximum allowed size of {settings.MAX_UPLOAD_MB} MB.",
                    )
                out.write(chunk)

        if total_bytes == 0:
            raise HTTPException(status_code=status.HTTP_400_BAD_REQUEST, detail="Uploaded video file is empty.")

        await _check_workspace_quota(db, proj.workspace_id, total_bytes)

        meta = await asyncio.to_thread(probe_media, tmp_path)
        if meta.width == 0 and meta.duration == 0:
            raise HTTPException(
                status_code=status.HTTP_400_BAD_REQUEST,
                detail="File does not appear to be a valid playable video container.",
            )

        storage.save_file(storage_key, tmp_path, mime)

        thumb_key: str | None = None
        thumb_path = Path(tmpdir) / "thumb.jpg"
        thumb_time = min(max(0.5, meta.duration * 0.15), max(0.5, meta.duration - 0.1)) if meta.duration > 0 else 0.5
        if await asyncio.to_thread(extract_thumbnail, tmp_path, thumb_path, thumb_time):
            thumb_key = f"thumbnails/{proj.workspace_id}/{asset_id}.jpg"
            storage.save_file(thumb_key, thumb_path, "image/jpeg")

        peaks = await asyncio.to_thread(extract_waveform_peaks, tmp_path, 92)

    asset = MediaAsset(
        id=asset_id,
        project_id=proj.id,
        workspace_id=proj.workspace_id,
        uploaded_by=user.id,
        filename=filename[:255],
        mime_type=mime,
        storage_provider=storage.name,
        storage_key=storage_key,
        thumbnail_key=thumb_key,
        size_bytes=total_bytes,
        duration=meta.duration,
        width=meta.width,
        height=meta.height,
        fps=meta.fps,
        codec=meta.codec,
        has_audio=meta.has_audio,
        audio_codec=meta.audio_codec,
        waveform_peaks=peaks,
        status="ready",
    )
    db.add(asset)

    proj.duration = meta.duration or proj.duration
    proj.size_bytes = total_bytes
    if thumb_key:
        thumb_sig = sign_media_token(str(asset_id), "media_thumb", expires_seconds=86400 * 7)
        proj.thumbnail_url = f"/api/v1/media/{asset_id}/thumbnail?sig={thumb_sig}"

    db.add(
        StorageRecord(
            workspace_id=proj.workspace_id,
            user_id=user.id,
            project_id=proj.id,
            media_asset_id=asset.id,
            record_type="source",
            storage_provider=storage.name,
            storage_key=storage_key,
            size_bytes=total_bytes,
        )
    )
    await record_audit(
        db,
        "media.upload",
        "media_asset",
        str(asset.id),
        user_id=user.id,
        workspace_id=proj.workspace_id,
        details={"filename": filename, "size_bytes": total_bytes},
    )
    await db.commit()
    return _serialize_asset(asset)


@router.post("/{media_id}/complete")
async def complete_signed_upload(
    media_id: uuid.UUID,
    user: CurrentUser = Depends(get_current_user),
    db: AsyncSession = Depends(get_db),
):
    asset = await db.get(MediaAsset, media_id)
    if asset is None:
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail="Media asset not found.")
    await require_workspace_member(db, asset.workspace_id, user.id, ("owner", "admin", "editor"))

    storage = get_storage_provider()
    local_path = storage.resolve_local_path(asset.storage_key)
    if not local_path.exists():
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail="Uploaded object not found in storage.")

    meta = await asyncio.to_thread(probe_media, local_path)
    asset.duration = meta.duration
    asset.width = meta.width
    asset.height = meta.height
    asset.fps = meta.fps
    asset.codec = meta.codec
    asset.has_audio = meta.has_audio
    asset.audio_codec = meta.audio_codec
    asset.size_bytes = meta.size_bytes
    asset.status = "ready"

    proj = await db.get(Project, asset.project_id)
    if proj:
        proj.duration = meta.duration
        proj.size_bytes = meta.size_bytes

    await db.commit()
    return _serialize_asset(asset)


@router.get("/{media_id}")
async def get_media_metadata(
    media_id: uuid.UUID,
    user: CurrentUser = Depends(get_current_user),
    db: AsyncSession = Depends(get_db),
):
    asset = await db.get(MediaAsset, media_id)
    if asset is None:
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail="Media asset not found.")
    await require_workspace_member(db, asset.workspace_id, user.id)
    return _serialize_asset(asset)


@router.get("/{media_id}/stream")
async def stream_media(
    media_id: uuid.UUID,
    request: Request,
    sig: str | None = Query(default=None),
    user: CurrentUser | None = Depends(get_optional_user),
    db: AsyncSession = Depends(get_db),
):
    asset = await db.get(MediaAsset, media_id)
    if asset is None:
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail="Media asset not found.")

    if sig and verify_media_token(str(media_id), "media_stream", sig):
        pass
    elif user is not None:
        await require_workspace_member(db, asset.workspace_id, user.id)
    else:
        raise HTTPException(status_code=status.HTTP_401_UNAUTHORIZED, detail="Authorization required.")

    storage = get_storage_provider()
    file_path = storage.resolve_local_path(asset.storage_key)
    if not file_path.exists():
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail="Media file not found.")

    file_size = file_path.stat().st_size
    range_header = request.headers.get("range")
    if not range_header:
        return FileResponse(file_path, media_type=asset.mime_type, filename=asset.filename)

    try:
        unit, ranges = range_header.split("=", 1)
        if unit.strip() != "bytes":
            raise ValueError
        start_s, end_s = ranges.split("-", 1)
        start = int(start_s) if start_s else 0
        end = int(end_s) if end_s else min(start + 2 * 1024 * 1024 - 1, file_size - 1)
        end = min(end, file_size - 1)
        if start > end or start >= file_size:
            return Response(status_code=status.HTTP_416_REQUESTED_RANGE_NOT_SATISFIABLE)
    except ValueError:
        return FileResponse(file_path, media_type=asset.mime_type, filename=asset.filename)

    chunk_len = end - start + 1

    def _iter_file():
        with file_path.open("rb") as f:
            f.seek(start)
            remaining = chunk_len
            while remaining > 0:
                buf = f.read(min(65536, remaining))
                if not buf:
                    break
                remaining -= len(buf)
                yield buf

    headers = {
        "Content-Range": f"bytes {start}-{end}/{file_size}",
        "Accept-Ranges": "bytes",
        "Content-Length": str(chunk_len),
    }
    return StreamingResponse(
        _iter_file(),
        status_code=status.HTTP_206_PARTIAL_CONTENT,
        media_type=asset.mime_type,
        headers=headers,
    )


@router.get("/{media_id}/thumbnail")
async def get_media_thumbnail(
    media_id: uuid.UUID,
    sig: str | None = Query(default=None),
    user: CurrentUser | None = Depends(get_optional_user),
    db: AsyncSession = Depends(get_db),
):
    asset = await db.get(MediaAsset, media_id)
    if asset is None or not asset.thumbnail_key:
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail="Thumbnail not found.")
    if sig and verify_media_token(str(media_id), "media_thumb", sig):
        pass
    elif user is not None:
        await require_workspace_member(db, asset.workspace_id, user.id)
    else:
        raise HTTPException(status_code=status.HTTP_401_UNAUTHORIZED, detail="Authorization required.")

    storage = get_storage_provider()
    thumb_path = storage.resolve_local_path(asset.thumbnail_key)
    if not thumb_path.exists():
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail="Thumbnail file missing.")
    return FileResponse(thumb_path, media_type="image/jpeg")


@router.get("/{media_id}/waveform")
async def get_waveform(
    media_id: uuid.UUID,
    user: CurrentUser = Depends(get_current_user),
    db: AsyncSession = Depends(get_db),
):
    asset = await db.get(MediaAsset, media_id)
    if asset is None:
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail="Media asset not found.")
    await require_workspace_member(db, asset.workspace_id, user.id)
    if asset.waveform_peaks:
        return {"media_id": str(asset.id), "peaks": asset.waveform_peaks}

    storage = get_storage_provider()
    path = storage.resolve_local_path(asset.storage_key)
    if not path.exists():
        return {"media_id": str(asset.id), "peaks": [12] * 92}
    peaks = await asyncio.to_thread(extract_waveform_peaks, path, 92)
    asset.waveform_peaks = peaks
    await db.commit()
    return {"media_id": str(asset.id), "peaks": peaks}


@router.delete("/{media_id}")
async def delete_media(
    media_id: uuid.UUID,
    user: CurrentUser = Depends(get_current_user),
    db: AsyncSession = Depends(get_db),
):
    asset = await db.get(MediaAsset, media_id)
    if asset is None:
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail="Media asset not found.")
    await require_workspace_member(db, asset.workspace_id, user.id, ("owner", "admin", "editor"))

    storage = get_storage_provider()
    if asset.storage_key:
        storage.delete(asset.storage_key)
    if asset.thumbnail_key:
        storage.delete(asset.thumbnail_key)

    await db.delete(asset)
    await db.commit()
    return {"deleted": True}
