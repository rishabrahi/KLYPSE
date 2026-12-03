"""Versioned video editor persistence, history restore, and clip duplication."""

from __future__ import annotations

import uuid
from typing import Any, Literal

from fastapi import APIRouter, Depends, HTTPException, status
from pydantic import BaseModel, Field
from sqlalchemy import desc, func, select
from sqlalchemy.ext.asyncio import AsyncSession

from app.core.dependencies import CurrentUser, get_current_user, require_workspace_member
from app.database.connection import get_db
from app.models.editing import CaptionSegment, CaptionTrack, Clip, EditVersion

router = APIRouter(prefix="/editor", tags=["Editor"])


class EditorSaveRequest(BaseModel):
    title: str | None = Field(default=None, min_length=1, max_length=200)
    hook: str | None = Field(default=None, max_length=500)
    start_time: float = Field(ge=0.0)
    end_time: float = Field(gt=0.0)
    aspect_ratio: Literal["9:16", "1:1", "16:9", "4:5"] = "9:16"
    crop_mode: Literal["center", "fit", "blur", "smart"] = "center"
    position_x: float = Field(default=50.0, ge=0.0, le=100.0)
    position_y: float = Field(default=50.0, ge=0.0, le=100.0)
    safe_zone: bool = True
    volume: int = Field(default=100, ge=0, le=200)
    muted: bool = False
    caption_text: str = ""
    caption_style: dict[str, Any] = Field(default_factory=dict)
    text_overlays: list[dict[str, Any]] = Field(default_factory=list)
    reframing: dict[str, Any] = Field(default_factory=dict)
    export_resolution: Literal["720p", "1080p", "4k"] = "1080p"
    export_quality: Literal["low", "medium", "high"] = "high"
    notes: str = ""


def _serialize_version(ev: EditVersion) -> dict[str, Any]:
    return {
        "id": str(ev.id),
        "clip_id": str(ev.clip_id),
        "version_number": ev.version_number,
        "start_time": ev.start_time,
        "end_time": ev.end_time,
        "aspect_ratio": ev.aspect_ratio,
        "crop_mode": ev.crop_mode,
        "position_x": ev.position_x,
        "position_y": ev.position_y,
        "safe_zone": ev.safe_zone,
        "volume": ev.volume,
        "muted": ev.muted,
        "caption_text": ev.caption_text,
        "caption_style": ev.caption_style_json,
        "text_overlays": ev.text_overlays_json,
        "reframing": ev.reframing_json,
        "export_resolution": ev.export_resolution,
        "export_quality": ev.export_quality,
        "notes": ev.notes,
        "created_at": ev.created_at.isoformat(),
    }


@router.get("/{clip_id}")
async def load_editor_state(
    clip_id: uuid.UUID,
    user: CurrentUser = Depends(get_current_user),
    db: AsyncSession = Depends(get_db),
):
    clip = await db.get(Clip, clip_id)
    if clip is None:
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail="Clip not found.")
    await require_workspace_member(db, clip.workspace_id, user.id)

    ev = await db.get(EditVersion, clip.active_edit_version_id) if clip.active_edit_version_id else None
    if ev is None:
        ev = (
            await db.execute(
                select(EditVersion).where(EditVersion.clip_id == clip.id).order_by(desc(EditVersion.version_number)).limit(1)
            )
        ).scalar_one_or_none()

    return {
        "clip": {
            "id": str(clip.id),
            "projectId": str(clip.project_id),
            "title": clip.title,
            "hook": clip.hook,
            "start": clip.start_time,
            "end": clip.end_time,
            "transcript": clip.transcript,
            "thumbnail": clip.thumbnail_url,
        },
        "active_version": _serialize_version(ev) if ev else None,
    }


@router.put("/{clip_id}")
async def save_editor_state(
    clip_id: uuid.UUID,
    body: EditorSaveRequest,
    user: CurrentUser = Depends(get_current_user),
    db: AsyncSession = Depends(get_db),
):
    clip = await db.get(Clip, clip_id)
    if clip is None:
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail="Clip not found.")
    await require_workspace_member(db, clip.workspace_id, user.id, ("owner", "admin", "editor"))
    if body.end_time <= body.start_time:
        raise HTTPException(status_code=status.HTTP_400_BAD_REQUEST, detail="End time must be after start time.")

    if body.title is not None:
        clip.title = body.title.strip()
    if body.hook is not None:
        clip.hook = body.hook.strip()
    clip.start_time = body.start_time
    clip.end_time = body.end_time
    clip.transcript = body.caption_text

    max_ver = (
        await db.execute(
            select(func.coalesce(func.max(EditVersion.version_number), 0)).where(EditVersion.clip_id == clip.id)
        )
    ).scalar_one()

    ev = EditVersion(
        clip_id=clip.id,
        workspace_id=clip.workspace_id,
        created_by=user.id,
        version_number=int(max_ver) + 1,
        start_time=body.start_time,
        end_time=body.end_time,
        aspect_ratio=body.aspect_ratio,
        crop_mode=body.crop_mode,
        position_x=body.position_x,
        position_y=body.position_y,
        safe_zone=body.safe_zone,
        volume=body.volume,
        muted=body.muted,
        caption_text=body.caption_text,
        caption_style_json=body.caption_style,
        text_overlays_json=body.text_overlays,
        reframing_json=body.reframing,
        export_resolution=body.export_resolution,
        export_quality=body.export_quality,
        notes=body.notes,
    )
    db.add(ev)
    await db.flush()
    clip.active_edit_version_id = ev.id

    # Keep CaptionTrack synchronized
    track = (await db.execute(select(CaptionTrack).where(CaptionTrack.clip_id == clip.id))).scalar_one_or_none()
    if track is None:
        track = CaptionTrack(
            clip_id=clip.id,
            workspace_id=clip.workspace_id,
            preset=str(body.caption_style.get("preset", "dynamic")),
            style_json=body.caption_style,
            enabled=bool(body.caption_style.get("enabled", True)),
        )
        db.add(track)
        await db.flush()
    else:
        track.preset = str(body.caption_style.get("preset", track.preset))
        track.style_json = body.caption_style
        track.enabled = bool(body.caption_style.get("enabled", True))

    existing_segs = (
        await db.execute(select(CaptionSegment).where(CaptionSegment.caption_track_id == track.id))
    ).scalars().all()
    if not existing_segs and body.caption_text.strip():
        db.add(
            CaptionSegment(
                caption_track_id=track.id,
                segment_index=0,
                start_time=0.0,
                end_time=max(0.5, round(body.end_time - body.start_time, 3)),
                text=body.caption_text.strip(),
                words_json=[],
            )
        )

    await db.commit()
    return {"saved": True, "version": _serialize_version(ev)}


@router.get("/{clip_id}/versions")
async def list_versions(
    clip_id: uuid.UUID,
    user: CurrentUser = Depends(get_current_user),
    db: AsyncSession = Depends(get_db),
):
    clip = await db.get(Clip, clip_id)
    if clip is None:
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail="Clip not found.")
    await require_workspace_member(db, clip.workspace_id, user.id)

    versions = (
        await db.execute(
            select(EditVersion).where(EditVersion.clip_id == clip.id).order_by(desc(EditVersion.version_number))
        )
    ).scalars().all()
    return {"active_version_id": str(clip.active_edit_version_id) if clip.active_edit_version_id else None, "versions": [_serialize_version(v) for v in versions]}


@router.post("/{clip_id}/versions/{version_id}/restore")
async def restore_version(
    clip_id: uuid.UUID,
    version_id: uuid.UUID,
    user: CurrentUser = Depends(get_current_user),
    db: AsyncSession = Depends(get_db),
):
    clip = await db.get(Clip, clip_id)
    if clip is None:
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail="Clip not found.")
    await require_workspace_member(db, clip.workspace_id, user.id, ("owner", "admin", "editor"))

    ev = await db.get(EditVersion, version_id)
    if ev is None or ev.clip_id != clip.id:
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail="Edit version not found.")

    clip.active_edit_version_id = ev.id
    clip.start_time = ev.start_time
    clip.end_time = ev.end_time
    clip.transcript = ev.caption_text
    await db.commit()
    return {"restored": True, "version": _serialize_version(ev)}


@router.post("/{clip_id}/duplicate", status_code=status.HTTP_201_CREATED)
async def duplicate_edit_clip(
    clip_id: uuid.UUID,
    user: CurrentUser = Depends(get_current_user),
    db: AsyncSession = Depends(get_db),
):
    clip = await db.get(Clip, clip_id)
    if clip is None:
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail="Clip not found.")
    await require_workspace_member(db, clip.workspace_id, user.id, ("owner", "admin", "editor"))

    dup = Clip(
        project_id=clip.project_id,
        workspace_id=clip.workspace_id,
        created_by=user.id,
        title=f"{clip.title} (Copy)"[:200],
        hook=clip.hook,
        category=clip.category,
        transcript=clip.transcript,
        start_time=clip.start_time,
        end_time=clip.end_time,
        score=clip.score,
        thumbnail_url=clip.thumbnail_url,
    )
    db.add(dup)
    await db.flush()

    src_ev = await db.get(EditVersion, clip.active_edit_version_id) if clip.active_edit_version_id else None
    if src_ev:
        new_ev = EditVersion(
            clip_id=dup.id,
            workspace_id=dup.workspace_id,
            created_by=user.id,
            version_number=1,
            start_time=src_ev.start_time,
            end_time=src_ev.end_time,
            aspect_ratio=src_ev.aspect_ratio,
            crop_mode=src_ev.crop_mode,
            position_x=src_ev.position_x,
            position_y=src_ev.position_y,
            safe_zone=src_ev.safe_zone,
            volume=src_ev.volume,
            muted=src_ev.muted,
            caption_text=src_ev.caption_text,
            caption_style_json=dict(src_ev.caption_style_json),
            text_overlays_json=list(src_ev.text_overlays_json),
            reframing_json=dict(src_ev.reframing_json),
            export_resolution=src_ev.export_resolution,
            export_quality=src_ev.export_quality,
            notes="Duplicated edit",
        )
        db.add(new_ev)
        await db.flush()
        dup.active_edit_version_id = new_ev.id

    await db.commit()
    return {"id": str(dup.id), "title": dup.title}
