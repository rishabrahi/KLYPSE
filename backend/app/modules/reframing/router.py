"""Smart video reframing routes using OpenCV subject/face tracking."""

from __future__ import annotations

import asyncio
import uuid
from typing import Literal

from fastapi import APIRouter, Depends, HTTPException, status
from pydantic import BaseModel, Field
from sqlalchemy import desc, select
from sqlalchemy.ext.asyncio import AsyncSession

from app.core.dependencies import CurrentUser, get_current_user, require_workspace_member
from app.database.connection import get_db
from app.models.editing import Clip, EditVersion
from app.models.projects import MediaAsset, Project
from app.services.pipeline_service import resolve_project_video_path
from app.services.reframing_service import analyze_smart_reframe

router = APIRouter(prefix="/reframing", tags=["Reframing"])


class ReframeAnalyzeRequest(BaseModel):
    aspect_ratio: Literal["9:16", "1:1", "16:9", "4:5"] = "9:16"
    start_time: float | None = Field(default=None, ge=0.0)
    end_time: float | None = Field(default=None, gt=0.0)


class ReframeManualRequest(BaseModel):
    aspect_ratio: Literal["9:16", "1:1", "16:9", "4:5"] = "9:16"
    crop_mode: Literal["center", "fit", "blur", "smart"] = "center"
    position_x: float = Field(ge=0.0, le=100.0)
    position_y: float = Field(ge=0.0, le=100.0)


@router.post("/{clip_id}/analyze")
async def run_smart_reframe(
    clip_id: uuid.UUID,
    body: ReframeAnalyzeRequest | None = None,
    user: CurrentUser = Depends(get_current_user),
    db: AsyncSession = Depends(get_db),
):
    clip = await db.get(Clip, clip_id)
    if clip is None:
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail="Clip not found.")
    await require_workspace_member(db, clip.workspace_id, user.id, ("owner", "admin", "editor"))

    proj = await db.get(Project, clip.project_id)
    if proj is None:
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail="Project not found.")
    asset = (await db.execute(select(MediaAsset).where(MediaAsset.project_id == proj.id).limit(1))).scalar_one_or_none()
    video_path = resolve_project_video_path(proj, asset)
    if video_path is None:
        raise HTTPException(status_code=status.HTTP_400_BAD_REQUEST, detail="Playable source video is required for smart reframing.")

    req = body or ReframeAnalyzeRequest()
    s = req.start_time if req.start_time is not None else clip.start_time
    e = req.end_time if req.end_time is not None else clip.end_time
    res = await asyncio.to_thread(
        analyze_smart_reframe,
        video_path,
        start_time=s,
        end_time=e,
        aspect_ratio=req.aspect_ratio,
    )

    reframe_payload = {
        "aspect_ratio": res.aspect_ratio,
        "avg_center_x": res.avg_center_x,
        "avg_center_y": res.avg_center_y,
        "faces_detected": res.faces_detected,
        "crop_box": res.crop_box,
        "keyframes": res.keyframes,
    }

    edit = await db.get(EditVersion, clip.active_edit_version_id) if clip.active_edit_version_id else None
    if edit is not None:
        edit.reframing_json = reframe_payload
        edit.position_x = res.avg_center_x
        edit.position_y = res.avg_center_y
        edit.aspect_ratio = req.aspect_ratio
        edit.crop_mode = "smart"
        await db.commit()

    return {"clip_id": str(clip.id), "reframing": reframe_payload}


@router.get("/{clip_id}")
async def get_reframing(
    clip_id: uuid.UUID,
    user: CurrentUser = Depends(get_current_user),
    db: AsyncSession = Depends(get_db),
):
    clip = await db.get(Clip, clip_id)
    if clip is None:
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail="Clip not found.")
    await require_workspace_member(db, clip.workspace_id, user.id)

    edit = await db.get(EditVersion, clip.active_edit_version_id) if clip.active_edit_version_id else None
    if edit is None:
        edit = (
            await db.execute(
                select(EditVersion).where(EditVersion.clip_id == clip.id).order_by(desc(EditVersion.version_number)).limit(1)
            )
        ).scalar_one_or_none()

    return {
        "clip_id": str(clip.id),
        "aspect_ratio": edit.aspect_ratio if edit else "9:16",
        "crop_mode": edit.crop_mode if edit else "center",
        "position_x": edit.position_x if edit else 50.0,
        "position_y": edit.position_y if edit else 50.0,
        "reframing": edit.reframing_json if edit else {},
    }


@router.put("/{clip_id}")
async def save_manual_reframe(
    clip_id: uuid.UUID,
    body: ReframeManualRequest,
    user: CurrentUser = Depends(get_current_user),
    db: AsyncSession = Depends(get_db),
):
    clip = await db.get(Clip, clip_id)
    if clip is None:
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail="Clip not found.")
    await require_workspace_member(db, clip.workspace_id, user.id, ("owner", "admin", "editor"))

    edit = await db.get(EditVersion, clip.active_edit_version_id) if clip.active_edit_version_id else None
    if edit is None:
        edit = EditVersion(
            clip_id=clip.id,
            workspace_id=clip.workspace_id,
            created_by=user.id,
            version_number=1,
            start_time=clip.start_time,
            end_time=clip.end_time,
        )
        db.add(edit)
        await db.flush()
        clip.active_edit_version_id = edit.id

    edit.aspect_ratio = body.aspect_ratio
    edit.crop_mode = body.crop_mode
    edit.position_x = body.position_x
    edit.position_y = body.position_y
    await db.commit()
    return {"saved": True, "aspect_ratio": edit.aspect_ratio, "crop_mode": edit.crop_mode, "position_x": edit.position_x, "position_y": edit.position_y}
