"""Clips and AI clip candidates management endpoints."""

from __future__ import annotations

import uuid
from typing import Any, Literal

from fastapi import APIRouter, Depends, HTTPException, Query, status
from pydantic import BaseModel, Field
from sqlalchemy import desc, select
from sqlalchemy.ext.asyncio import AsyncSession

from app.core.dependencies import CurrentUser, get_current_user, require_workspace_member
from app.database.connection import get_db
from app.models.editing import Clip, ClipCandidate, EditVersion
from app.models.projects import Project
from app.models.users import Profile

router = APIRouter(prefix="/clips", tags=["Clips"])


class ClipCreateRequest(BaseModel):
    project_id: uuid.UUID
    title: str = Field(min_length=1, max_length=200)
    hook: str = ""
    category: str = "Clip"
    transcript: str = ""
    start: float = Field(ge=0.0)
    end: float = Field(gt=0.0)
    score: float = 0.0
    thumbnail_url: str = ""


class ClipUpdateRequest(BaseModel):
    title: str | None = Field(default=None, min_length=1, max_length=200)
    hook: str | None = None
    category: str | None = None
    transcript: str | None = None
    start: float | None = Field(default=None, ge=0.0)
    end: float | None = Field(default=None, gt=0.0)
    selected: bool | None = None


def _serialize_clip(clip: Clip, edit: EditVersion | None = None) -> dict[str, Any]:
    settings = None
    if edit:
        settings = {
            "aspect": edit.aspect_ratio,
            "crop": edit.crop_mode,
            "positionX": edit.position_x,
            "positionY": edit.position_y,
            "safeZone": edit.safe_zone,
            "volume": edit.volume,
            "muted": edit.muted,
            "caption": edit.caption_text,
            "captionStyle": edit.caption_style_json,
        }
    return {
        "id": str(clip.id),
        "projectId": str(clip.project_id),
        "workspace_id": str(clip.workspace_id),
        "title": clip.title,
        "hook": clip.hook,
        "category": clip.category,
        "transcript": clip.transcript,
        "start": clip.start_time,
        "end": clip.end_time,
        "score": clip.score,
        "thumbnail": clip.thumbnail_url,
        "selected": clip.selected,
        "settings": settings,
        "created_at": clip.created_at.isoformat(),
    }


@router.get("")
async def list_clips(
    workspace_id: uuid.UUID | None = None,
    project_id: uuid.UUID | None = None,
    category: str = "all",
    selected: bool | None = None,
    q: str = "",
    sort: Literal["score", "time", "title"] = "score",
    user: CurrentUser = Depends(get_current_user),
    db: AsyncSession = Depends(get_db),
):
    if workspace_id is None:
        if project_id:
            proj = await db.get(Project, project_id)
            workspace_id = proj.workspace_id if proj else None
        else:
            prof = await db.get(Profile, user.id)
            workspace_id = prof.active_workspace_id if prof else None

    if workspace_id is None:
        return {"clips": []}

    await require_workspace_member(db, workspace_id, user.id)
    stmt = select(Clip).where(Clip.workspace_id == workspace_id)
    if project_id:
        stmt = stmt.where(Clip.project_id == project_id)
    if category != "all":
        stmt = stmt.where(Clip.category == category)
    if selected is not None:
        stmt = stmt.where(Clip.selected == selected)
    if q.strip():
        like = f"%{q.strip()}%"
        stmt = stmt.where(Clip.title.ilike(like) | Clip.hook.ilike(like) | Clip.transcript.ilike(like))

    if sort == "time":
        stmt = stmt.order_by(Clip.start_time.asc())
    elif sort == "title":
        stmt = stmt.order_by(Clip.title.asc())
    else:
        stmt = stmt.order_by(desc(Clip.score), Clip.start_time.asc())

    clips = (await db.execute(stmt)).scalars().all()
    edit_ids = [c.active_edit_version_id for c in clips if c.active_edit_version_id]
    edits_map: dict[uuid.UUID, EditVersion] = {}
    if edit_ids:
        edits = (await db.execute(select(EditVersion).where(EditVersion.id.in_(edit_ids)))).scalars().all()
        edits_map = {e.id: e for e in edits}

    return {"clips": [_serialize_clip(c, edits_map.get(c.active_edit_version_id)) for c in clips]}


@router.get("/candidates")
async def list_candidates(
    project_id: uuid.UUID,
    user: CurrentUser = Depends(get_current_user),
    db: AsyncSession = Depends(get_db),
):
    proj = await db.get(Project, project_id)
    if proj is None:
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail="Project not found.")
    await require_workspace_member(db, proj.workspace_id, user.id)

    rows = (
        await db.execute(
            select(ClipCandidate)
            .where(ClipCandidate.project_id == project_id)
            .order_by(desc(ClipCandidate.highlight_score))
        )
    ).scalars().all()
    return {
        "candidates": [
            {
                "id": str(c.id),
                "project_id": str(c.project_id),
                "title": c.title,
                "hook": c.hook,
                "description": c.description,
                "category": c.category,
                "transcript": c.transcript_text,
                "start": c.start_time,
                "end": c.end_time,
                "duration": c.duration,
                "score": c.highlight_score,
                "selection_reason": c.selection_reason,
                "thumbnail": c.thumbnail_url,
                "promoted_clip_id": str(c.promoted_clip_id) if c.promoted_clip_id else None,
            }
            for c in rows
        ]
    }


@router.post("/candidates/{candidate_id}/promote", status_code=status.HTTP_201_CREATED)
async def promote_candidate(
    candidate_id: uuid.UUID,
    user: CurrentUser = Depends(get_current_user),
    db: AsyncSession = Depends(get_db),
):
    cand = await db.get(ClipCandidate, candidate_id)
    if cand is None:
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail="Candidate not found.")
    await require_workspace_member(db, cand.workspace_id, user.id, ("owner", "admin", "editor"))

    if cand.promoted_clip_id:
        existing = await db.get(Clip, cand.promoted_clip_id)
        if existing:
            return _serialize_clip(existing)

    clip = Clip(
        project_id=cand.project_id,
        workspace_id=cand.workspace_id,
        candidate_id=cand.id,
        created_by=user.id,
        title=cand.title,
        hook=cand.hook,
        category=cand.category,
        transcript=cand.transcript_text,
        start_time=cand.start_time,
        end_time=cand.end_time,
        score=cand.highlight_score,
        thumbnail_url=cand.thumbnail_url,
    )
    db.add(clip)
    await db.flush()
    cand.promoted_clip_id = clip.id
    await db.commit()
    return _serialize_clip(clip)


@router.post("", status_code=status.HTTP_201_CREATED)
async def create_clip(
    body: ClipCreateRequest,
    user: CurrentUser = Depends(get_current_user),
    db: AsyncSession = Depends(get_db),
):
    proj = await db.get(Project, body.project_id)
    if proj is None:
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail="Project not found.")
    await require_workspace_member(db, proj.workspace_id, user.id, ("owner", "admin", "editor"))
    if body.end <= body.start:
        raise HTTPException(status_code=status.HTTP_400_BAD_REQUEST, detail="End time must be after start time.")

    clip = Clip(
        project_id=proj.id,
        workspace_id=proj.workspace_id,
        created_by=user.id,
        title=body.title.strip(),
        hook=body.hook.strip(),
        category=body.category,
        transcript=body.transcript.strip(),
        start_time=body.start,
        end_time=body.end,
        score=body.score,
        thumbnail_url=body.thumbnail_url or proj.thumbnail_url,
    )
    db.add(clip)
    await db.commit()
    return _serialize_clip(clip)


@router.get("/{clip_id}")
async def get_clip(
    clip_id: uuid.UUID,
    user: CurrentUser = Depends(get_current_user),
    db: AsyncSession = Depends(get_db),
):
    clip = await db.get(Clip, clip_id)
    if clip is None:
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail="Clip not found.")
    await require_workspace_member(db, clip.workspace_id, user.id)
    edit = await db.get(EditVersion, clip.active_edit_version_id) if clip.active_edit_version_id else None
    return _serialize_clip(clip, edit)


@router.patch("/{clip_id}")
async def update_clip(
    clip_id: uuid.UUID,
    body: ClipUpdateRequest,
    user: CurrentUser = Depends(get_current_user),
    db: AsyncSession = Depends(get_db),
):
    clip = await db.get(Clip, clip_id)
    if clip is None:
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail="Clip not found.")
    await require_workspace_member(db, clip.workspace_id, user.id, ("owner", "admin", "editor"))

    new_start = body.start if body.start is not None else clip.start_time
    new_end = body.end if body.end is not None else clip.end_time
    if new_end <= new_start:
        raise HTTPException(status_code=status.HTTP_400_BAD_REQUEST, detail="End time must be after start time.")

    if body.title is not None:
        clip.title = body.title.strip()
    if body.hook is not None:
        clip.hook = body.hook.strip()
    if body.category is not None:
        clip.category = body.category
    if body.transcript is not None:
        clip.transcript = body.transcript
    if body.selected is not None:
        clip.selected = body.selected
    clip.start_time = new_start
    clip.end_time = new_end

    await db.commit()
    edit = await db.get(EditVersion, clip.active_edit_version_id) if clip.active_edit_version_id else None
    return _serialize_clip(clip, edit)


@router.delete("/{clip_id}")
async def delete_clip(
    clip_id: uuid.UUID,
    user: CurrentUser = Depends(get_current_user),
    db: AsyncSession = Depends(get_db),
):
    clip = await db.get(Clip, clip_id)
    if clip is None:
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail="Clip not found.")
    await require_workspace_member(db, clip.workspace_id, user.id, ("owner", "admin", "editor"))
    await db.delete(clip)
    await db.commit()
    return {"deleted": True}
