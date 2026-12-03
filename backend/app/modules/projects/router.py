"""Projects CRUD, duplication, AI analysis trigger, and status tracking."""

from __future__ import annotations

import asyncio
import uuid
from datetime import datetime, timezone
from typing import Any, Literal

from fastapi import APIRouter, BackgroundTasks, Depends, HTTPException, Query, status
from pydantic import BaseModel, Field
from sqlalchemy import desc, func, select
from sqlalchemy.ext.asyncio import AsyncSession

from app.core.config import get_settings
from app.core.dependencies import CurrentUser, get_current_user, record_audit, require_workspace_member
from app.core.security import sign_media_token, validate_external_url
from app.database.connection import get_db
from app.models.editing import Clip, ProcessingJob
from app.models.projects import MediaAsset, Project, SourceReference
from app.services.pipeline_service import run_project_analysis_pipeline
from app.services.storage_provider import get_storage_provider

router = APIRouter(prefix="/projects", tags=["Projects"])


class ProjectCreateRequest(BaseModel):
    workspace_id: uuid.UUID
    title: str = Field(min_length=1, max_length=200)
    source: Literal["upload", "url", "sample"]
    source_url: str | None = None
    thumbnail_url: str = ""
    duration: float = 0.0
    size_bytes: int = 0
    status: Literal["draft", "analyzing", "ready"] = "draft"
    preferences: dict[str, Any] = Field(default_factory=dict)


class ProjectUpdateRequest(BaseModel):
    title: str | None = Field(default=None, min_length=1, max_length=200)
    thumbnail_url: str | None = None
    duration: float | None = Field(default=None, ge=0.0)
    status: Literal["draft", "analyzing", "ready", "failed"] | None = None
    preferences: dict[str, Any] | None = None


class AnalyzeRequest(BaseModel):
    ollama_model: str | None = None
    ollama_url: str | None = None
    whisper_model: str | None = None
    whisper_language: str | None = None


def _media_stream_url(media_id: uuid.UUID | None) -> str | None:
    if not media_id:
        return None
    sig = sign_media_token(str(media_id), "media_stream", expires_seconds=7200)
    return f"/api/v1/media/{media_id}/stream?sig={sig}"


def _serialize_project(
    proj: Project,
    asset: MediaAsset | None = None,
    latest_job: ProcessingJob | None = None,
    clip_count: int = 0,
) -> dict[str, Any]:
    return {
        "id": str(proj.id),
        "workspace_id": str(proj.workspace_id),
        "creatorId": str(proj.workspace_id),
        "title": proj.title,
        "source": proj.source,
        "sourceUrl": proj.source_url,
        "mediaId": str(asset.id) if asset else None,
        "mediaStreamUrl": _media_stream_url(asset.id) if asset else ("/media/sample.mp4" if proj.source == "sample" else None),
        "thumbnail": proj.thumbnail_url or ("/media/hero.webp" if proj.source == "sample" else ""),
        "duration": proj.duration,
        "size": proj.size_bytes,
        "status": proj.status,
        "errorMessage": proj.error_message,
        "createdAt": proj.created_at.isoformat(),
        "analysisStartedAt": int(proj.analysis_started_at.timestamp() * 1000) if proj.analysis_started_at else None,
        "preferences": proj.preferences,
        "clipCount": clip_count,
        "latestJob": {
            "id": str(latest_job.id),
            "status": latest_job.status,
            "stage": latest_job.stage,
            "progress": latest_job.progress,
            "error_message": latest_job.error_message,
        }
        if latest_job
        else None,
    }


@router.get("")
async def list_projects(
    workspace_id: uuid.UUID | None = None,
    q: str = "",
    status_filter: str = Query(default="all", alias="status"),
    sort: Literal["new", "old", "title"] = "new",
    limit: int = Query(default=50, ge=1, le=200),
    offset: int = Query(default=0, ge=0),
    user: CurrentUser = Depends(get_current_user),
    db: AsyncSession = Depends(get_db),
):
    from app.models.users import Profile, WorkspaceMember

    if workspace_id is None:
        prof = await db.get(Profile, user.id)
        if prof and prof.active_workspace_id:
            workspace_id = prof.active_workspace_id
        else:
            ws_id = (
                await db.execute(select(WorkspaceMember.workspace_id).where(WorkspaceMember.user_id == user.id).limit(1))
            ).scalar_one_or_none()
            workspace_id = ws_id

    if workspace_id is None:
        return {"projects": [], "total": 0}

    await require_workspace_member(db, workspace_id, user.id)

    stmt = select(Project).where(Project.workspace_id == workspace_id)
    if q.strip():
        stmt = stmt.where(Project.title.ilike(f"%{q.strip()}%"))
    if status_filter != "all":
        stmt = stmt.where(Project.status == status_filter)

    if sort == "title":
        stmt = stmt.order_by(Project.title.asc())
    elif sort == "old":
        stmt = stmt.order_by(Project.created_at.asc())
    else:
        stmt = stmt.order_by(desc(Project.created_at))

    total = (await db.execute(select(func.count()).select_from(stmt.subquery()))).scalar_one()
    projects = (await db.execute(stmt.offset(offset).limit(limit))).scalars().all()

    proj_ids = [p.id for p in projects]
    assets_map: dict[uuid.UUID, MediaAsset] = {}
    clip_counts: dict[uuid.UUID, int] = {}
    if proj_ids:
        assets = (await db.execute(select(MediaAsset).where(MediaAsset.project_id.in_(proj_ids)))).scalars().all()
        for a in assets:
            assets_map.setdefault(a.project_id, a)
        cc_rows = (
            await db.execute(select(Clip.project_id, func.count(Clip.id)).where(Clip.project_id.in_(proj_ids)).group_by(Clip.project_id))
        ).all()
        clip_counts = {pid: cnt for pid, cnt in cc_rows}

    return {
        "projects": [_serialize_project(p, assets_map.get(p.id), None, clip_counts.get(p.id, 0)) for p in projects],
        "total": total,
    }


@router.post("", status_code=status.HTTP_201_CREATED)
async def create_project(
    body: ProjectCreateRequest,
    user: CurrentUser = Depends(get_current_user),
    db: AsyncSession = Depends(get_db),
):
    await require_workspace_member(db, body.workspace_id, user.id, ("owner", "admin", "editor"))

    safe_url: str | None = None
    if body.source == "url":
        if not body.source_url:
            raise HTTPException(status_code=status.HTTP_400_BAD_REQUEST, detail="source_url is required for URL projects.")
        try:
            safe_url = validate_external_url(body.source_url, resolve_dns=False)
        except ValueError as exc:
            raise HTTPException(status_code=status.HTTP_400_BAD_REQUEST, detail=str(exc)) from exc

    thumb = body.thumbnail_url
    duration = body.duration
    if body.source == "sample":
        thumb = thumb or "/media/hero.webp"
        duration = duration or 48.0

    proj = Project(
        workspace_id=body.workspace_id,
        created_by=user.id,
        title=body.title.strip(),
        source=body.source,
        source_url=safe_url,
        thumbnail_url=thumb,
        duration=duration,
        size_bytes=body.size_bytes,
        status=body.status,
        analysis_started_at=datetime.now(timezone.utc) if body.status == "analyzing" else None,
        preferences=body.preferences,
    )
    db.add(proj)
    await db.flush()

    if body.source == "url" and safe_url:
        from app.modules.imports.router import inspect_source_url

        meta = await inspect_source_url(safe_url)
        db.add(
            SourceReference(
                project_id=proj.id,
                workspace_id=proj.workspace_id,
                url=safe_url,
                platform=meta["platform"],
                external_id=meta.get("external_id"),
                title=meta.get("title") or proj.title,
                author_name=meta.get("author_name"),
                thumbnail_url=meta.get("thumbnail_url"),
                is_direct_media=meta["is_direct_media"],
                is_accessible=meta["is_accessible"],
                access_status=meta["access_status"],
                access_note=meta["access_note"],
                metadata_json=meta,
            )
        )
        if meta.get("thumbnail_url") and not proj.thumbnail_url:
            proj.thumbnail_url = str(meta["thumbnail_url"])

    await record_audit(db, "project.create", "project", str(proj.id), user_id=user.id, workspace_id=proj.workspace_id)
    await db.commit()
    return _serialize_project(proj)


@router.get("/{project_id}")
async def get_project(
    project_id: uuid.UUID,
    user: CurrentUser = Depends(get_current_user),
    db: AsyncSession = Depends(get_db),
):
    proj = await db.get(Project, project_id)
    if proj is None:
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail="Project not found.")
    await require_workspace_member(db, proj.workspace_id, user.id)

    asset = (await db.execute(select(MediaAsset).where(MediaAsset.project_id == proj.id).limit(1))).scalar_one_or_none()
    latest_job = (
        await db.execute(
            select(ProcessingJob)
            .where(ProcessingJob.project_id == proj.id)
            .order_by(desc(ProcessingJob.created_at))
            .limit(1)
        )
    ).scalar_one_or_none()
    clip_count = (await db.execute(select(func.count(Clip.id)).where(Clip.project_id == proj.id))).scalar_one()
    return _serialize_project(proj, asset, latest_job, clip_count)


@router.patch("/{project_id}")
async def update_project(
    project_id: uuid.UUID,
    body: ProjectUpdateRequest,
    user: CurrentUser = Depends(get_current_user),
    db: AsyncSession = Depends(get_db),
):
    proj = await db.get(Project, project_id)
    if proj is None:
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail="Project not found.")
    await require_workspace_member(db, proj.workspace_id, user.id, ("owner", "admin", "editor"))

    if body.title is not None:
        proj.title = body.title.strip()
    if body.thumbnail_url is not None:
        proj.thumbnail_url = body.thumbnail_url
    if body.duration is not None:
        proj.duration = body.duration
    if body.status is not None:
        proj.status = body.status
    if body.preferences is not None:
        proj.preferences = body.preferences

    await db.commit()
    asset = (await db.execute(select(MediaAsset).where(MediaAsset.project_id == proj.id).limit(1))).scalar_one_or_none()
    return _serialize_project(proj, asset)


@router.post("/{project_id}/duplicate", status_code=status.HTTP_201_CREATED)
async def duplicate_project(
    project_id: uuid.UUID,
    user: CurrentUser = Depends(get_current_user),
    db: AsyncSession = Depends(get_db),
):
    proj = await db.get(Project, project_id)
    if proj is None:
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail="Project not found.")
    await require_workspace_member(db, proj.workspace_id, user.id, ("owner", "admin", "editor"))

    copy = Project(
        workspace_id=proj.workspace_id,
        created_by=user.id,
        title=f"{proj.title} (Copy)"[:200],
        source=proj.source,
        source_url=proj.source_url,
        thumbnail_url=proj.thumbnail_url,
        duration=proj.duration,
        size_bytes=proj.size_bytes,
        status=proj.status if proj.status != "analyzing" else "draft",
        preferences=dict(proj.preferences or {}),
    )
    db.add(copy)
    await db.flush()

    clips = (await db.execute(select(Clip).where(Clip.project_id == proj.id))).scalars().all()
    for c in clips:
        db.add(
            Clip(
                project_id=copy.id,
                workspace_id=copy.workspace_id,
                created_by=user.id,
                title=c.title,
                hook=c.hook,
                category=c.category,
                transcript=c.transcript,
                start_time=c.start_time,
                end_time=c.end_time,
                score=c.score,
                thumbnail_url=c.thumbnail_url,
            )
        )

    await db.commit()
    return _serialize_project(copy, clip_count=len(clips))


@router.delete("/{project_id}")
async def delete_project(
    project_id: uuid.UUID,
    user: CurrentUser = Depends(get_current_user),
    db: AsyncSession = Depends(get_db),
):
    proj = await db.get(Project, project_id)
    if proj is None:
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail="Project not found.")
    await require_workspace_member(db, proj.workspace_id, user.id, ("owner", "admin", "editor"))

    assets = (await db.execute(select(MediaAsset).where(MediaAsset.project_id == proj.id))).scalars().all()
    storage = get_storage_provider()
    for a in assets:
        if a.storage_key:
            storage.delete(a.storage_key)
        if a.thumbnail_key:
            storage.delete(a.thumbnail_key)

    await record_audit(db, "project.delete", "project", str(proj.id), user_id=user.id, workspace_id=proj.workspace_id)
    await db.delete(proj)
    await db.commit()
    return {"deleted": True}


@router.post("/{project_id}/analyze")
async def analyze_project(
    project_id: uuid.UUID,
    background_tasks: BackgroundTasks,
    body: AnalyzeRequest | None = None,
    user: CurrentUser = Depends(get_current_user),
    db: AsyncSession = Depends(get_db),
):
    proj = await db.get(Project, project_id)
    if proj is None:
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail="Project not found.")
    await require_workspace_member(db, proj.workspace_id, user.id, ("owner", "admin", "editor"))

    proj.status = "analyzing"
    proj.error_message = None
    proj.analysis_started_at = datetime.now(timezone.utc)

    job = ProcessingJob(
        workspace_id=proj.workspace_id,
        project_id=proj.id,
        user_id=user.id,
        job_type="project_analysis",
        status="queued",
        stage="Queued",
        progress=0,
    )
    db.add(job)
    await db.commit()

    req = body or AnalyzeRequest()
    settings = get_settings()
    if settings.CELERY_ALWAYS_EAGER or settings.APP_ENV == "test":
        background_tasks.add_task(
            run_project_analysis_pipeline,
            proj.id,
            job.id,
            user.id,
            req.ollama_model,
            req.ollama_url,
            req.whisper_model,
            req.whisper_language,
        )
    else:
        from app.workers.tasks import analyze_project_task

        try:
            analyze_project_task.delay(
                str(proj.id),
                str(job.id),
                str(user.id),
                req.ollama_model,
                req.ollama_url,
                req.whisper_model,
                req.whisper_language,
            )
        except Exception:
            background_tasks.add_task(
                run_project_analysis_pipeline,
                proj.id,
                job.id,
                user.id,
                req.ollama_model,
                req.ollama_url,
                req.whisper_model,
                req.whisper_language,
            )

    return {
        "project_id": str(proj.id),
        "job_id": str(job.id),
        "status": "queued",
    }


@router.get("/{project_id}/status")
async def get_project_status(
    project_id: uuid.UUID,
    user: CurrentUser = Depends(get_current_user),
    db: AsyncSession = Depends(get_db),
):
    proj = await db.get(Project, project_id)
    if proj is None:
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail="Project not found.")
    await require_workspace_member(db, proj.workspace_id, user.id)

    latest_job = (
        await db.execute(
            select(ProcessingJob)
            .where(ProcessingJob.project_id == proj.id)
            .order_by(desc(ProcessingJob.created_at))
            .limit(1)
        )
    ).scalar_one_or_none()

    return {
        "project_id": str(proj.id),
        "project_status": proj.status,
        "error_message": proj.error_message,
        "job": {
            "id": str(latest_job.id),
            "status": latest_job.status,
            "stage": latest_job.stage,
            "progress": latest_job.progress,
            "error_message": latest_job.error_message,
            "result": latest_job.result_json,
        }
        if latest_job
        else None,
    }
