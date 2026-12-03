"""Video export queue, FFmpeg render job orchestration, cancellation, retry, and authorized downloads."""

from __future__ import annotations

import uuid
from typing import Any, Literal

from fastapi import APIRouter, BackgroundTasks, Depends, HTTPException, Query, status
from fastapi.responses import FileResponse
from pydantic import BaseModel
from sqlalchemy import desc, select
from sqlalchemy.ext.asyncio import AsyncSession

from app.core.config import get_settings
from app.core.dependencies import CurrentUser, get_current_user, get_optional_user, require_workspace_member
from app.core.security import sign_media_token, verify_media_token
from app.database.connection import get_db
from app.models.editing import Clip, EditVersion, ExportJob
from app.models.users import Profile
from app.services.pipeline_service import run_export_render_pipeline
from app.services.storage_provider import get_storage_provider

router = APIRouter(prefix="/exports", tags=["Exports"])


class ExportCreateRequest(BaseModel):
    clip_id: uuid.UUID
    edit_version_id: uuid.UUID | None = None
    resolution: Literal["720p", "1080p", "4k"] = "1080p"
    quality: Literal["low", "medium", "high"] = "high"
    format: Literal["mp4", "webm"] = "mp4"


def _serialize_export(job: ExportJob, clip_title: str = "") -> dict[str, Any]:
    download_url = None
    if job.status == "completed" and job.output_storage_key:
        sig = sign_media_token(str(job.id), "export_download", expires_seconds=3600)
        download_url = f"/api/v1/exports/{job.id}/download?sig={sig}"
    return {
        "id": str(job.id),
        "clip_id": str(job.clip_id),
        "clip_title": clip_title,
        "workspace_id": str(job.workspace_id),
        "edit_version_id": str(job.edit_version_id) if job.edit_version_id else None,
        "status": job.status,
        "progress": job.progress,
        "resolution": job.resolution,
        "quality": job.quality,
        "format": job.format,
        "output_size_bytes": job.output_size_bytes,
        "output_duration": job.output_duration,
        "error_message": job.error_message,
        "download_url": download_url,
        "created_at": job.created_at.isoformat(),
        "completed_at": job.completed_at.isoformat() if job.completed_at else None,
    }


def _enqueue_export(background_tasks: BackgroundTasks, export_id: uuid.UUID) -> None:
    settings = get_settings()
    if settings.CELERY_ALWAYS_EAGER or settings.APP_ENV == "test":
        background_tasks.add_task(run_export_render_pipeline, export_id)
        return
    from app.workers.tasks import render_export_task

    try:
        render_export_task.delay(str(export_id))
    except Exception:
        background_tasks.add_task(run_export_render_pipeline, export_id)


@router.get("")
async def list_exports(
    workspace_id: uuid.UUID | None = None,
    status_filter: str = Query(default="all", alias="status"),
    user: CurrentUser = Depends(get_current_user),
    db: AsyncSession = Depends(get_db),
):
    if workspace_id is None:
        prof = await db.get(Profile, user.id)
        workspace_id = prof.active_workspace_id if prof else None
    if workspace_id is None:
        return {"exports": []}

    await require_workspace_member(db, workspace_id, user.id)
    stmt = (
        select(ExportJob, Clip.title)
        .join(Clip, Clip.id == ExportJob.clip_id)
        .where(ExportJob.workspace_id == workspace_id)
        .order_by(desc(ExportJob.created_at))
    )
    if status_filter != "all":
        stmt = stmt.where(ExportJob.status == status_filter)
    rows = (await db.execute(stmt.limit(100))).all()
    return {"exports": [_serialize_export(job, title) for job, title in rows]}


@router.post("", status_code=status.HTTP_201_CREATED)
async def create_export(
    body: ExportCreateRequest,
    background_tasks: BackgroundTasks,
    user: CurrentUser = Depends(get_current_user),
    db: AsyncSession = Depends(get_db),
):
    clip = await db.get(Clip, body.clip_id)
    if clip is None:
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail="Clip not found.")
    await require_workspace_member(db, clip.workspace_id, user.id, ("owner", "admin", "editor"))

    edit_ver_id = body.edit_version_id or clip.active_edit_version_id
    if edit_ver_id:
        ev = await db.get(EditVersion, edit_ver_id)
        if ev is None or ev.clip_id != clip.id:
            raise HTTPException(status_code=status.HTTP_400_BAD_REQUEST, detail="Invalid edit version for this clip.")

    job = ExportJob(
        clip_id=clip.id,
        workspace_id=clip.workspace_id,
        edit_version_id=edit_ver_id,
        requested_by=user.id,
        status="queued",
        progress=0,
        resolution=body.resolution,
        quality=body.quality,
        format=body.format,
    )
    db.add(job)
    await db.commit()

    _enqueue_export(background_tasks, job.id)
    return _serialize_export(job, clip.title)


@router.get("/{export_id}")
async def get_export(
    export_id: uuid.UUID,
    user: CurrentUser = Depends(get_current_user),
    db: AsyncSession = Depends(get_db),
):
    job = await db.get(ExportJob, export_id)
    if job is None:
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail="Export job not found.")
    await require_workspace_member(db, job.workspace_id, user.id)
    clip = await db.get(Clip, job.clip_id)
    return _serialize_export(job, clip.title if clip else "")


@router.post("/{export_id}/cancel")
async def cancel_export(
    export_id: uuid.UUID,
    user: CurrentUser = Depends(get_current_user),
    db: AsyncSession = Depends(get_db),
):
    job = await db.get(ExportJob, export_id)
    if job is None:
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail="Export job not found.")
    await require_workspace_member(db, job.workspace_id, user.id, ("owner", "admin", "editor"))
    if job.status in {"completed", "failed", "cancelled"}:
        return {"status": job.status}
    job.status = "cancelled"
    await db.commit()
    return {"status": "cancelled"}


@router.post("/{export_id}/retry")
async def retry_export(
    export_id: uuid.UUID,
    background_tasks: BackgroundTasks,
    user: CurrentUser = Depends(get_current_user),
    db: AsyncSession = Depends(get_db),
):
    job = await db.get(ExportJob, export_id)
    if job is None:
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail="Export job not found.")
    await require_workspace_member(db, job.workspace_id, user.id, ("owner", "admin", "editor"))

    job.status = "queued"
    job.progress = 0
    job.error_message = None
    await db.commit()
    _enqueue_export(background_tasks, job.id)
    clip = await db.get(Clip, job.clip_id)
    return _serialize_export(job, clip.title if clip else "")


@router.get("/{export_id}/download")
async def download_export(
    export_id: uuid.UUID,
    sig: str | None = Query(default=None),
    user: CurrentUser | None = Depends(get_optional_user),
    db: AsyncSession = Depends(get_db),
):
    job = await db.get(ExportJob, export_id)
    if job is None:
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail="Export job not found.")

    if sig and verify_media_token(str(export_id), "export_download", sig):
        pass
    elif user is not None:
        await require_workspace_member(db, job.workspace_id, user.id)
    else:
        raise HTTPException(status_code=status.HTTP_401_UNAUTHORIZED, detail="Authorization required.")

    if job.status != "completed" or not job.output_storage_key:
        raise HTTPException(status_code=status.HTTP_409_CONFLICT, detail="Export file is not ready yet.")

    storage = get_storage_provider()
    file_path = storage.resolve_local_path(job.output_storage_key)
    if not file_path.exists():
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail="Rendered file missing from storage.")

    clip = await db.get(Clip, job.clip_id)
    safe_title = "".join(ch if ch.isalnum() or ch in "-_ " else "_" for ch in (clip.title if clip else "clip")).strip() or "clip"
    return FileResponse(
        file_path,
        media_type=f"video/{job.format}",
        filename=f"{safe_title}.{job.format}",
    )


@router.delete("/{export_id}")
async def delete_export(
    export_id: uuid.UUID,
    user: CurrentUser = Depends(get_current_user),
    db: AsyncSession = Depends(get_db),
):
    job = await db.get(ExportJob, export_id)
    if job is None:
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail="Export job not found.")
    await require_workspace_member(db, job.workspace_id, user.id, ("owner", "admin", "editor"))

    if job.output_storage_key:
        get_storage_provider().delete(job.output_storage_key)
    await db.delete(job)
    await db.commit()
    return {"deleted": True}
