"""Scheduled social media publishing and publishing history endpoints."""

from __future__ import annotations

import uuid
from datetime import datetime, timezone
from typing import Any, Literal

from fastapi import APIRouter, Depends, HTTPException, status
from pydantic import BaseModel, Field
from sqlalchemy import desc, select
from sqlalchemy.ext.asyncio import AsyncSession

from app.core.dependencies import CurrentUser, get_current_user, require_workspace_member
from app.core.security import decrypt_secret
from app.database.connection import get_db
from app.models.editing import Clip, ExportJob
from app.models.system import PublishingHistory, ScheduledPost, SocialAccount
from app.models.users import Profile

router = APIRouter(prefix="/publishing", tags=["Publishing"])


class PostCreateRequest(BaseModel):
    clip_id: uuid.UUID
    platform: Literal["YouTube", "Instagram", "TikTok"]
    title: str = Field(min_length=1, max_length=200)
    description: str = Field(default="", max_length=1500)
    scheduled_at: datetime


class PostUpdateRequest(BaseModel):
    title: str | None = Field(default=None, min_length=1, max_length=200)
    description: str | None = Field(default=None, max_length=1500)
    platform: Literal["YouTube", "Instagram", "TikTok"] | None = None
    scheduled_at: datetime | None = None


def _serialize_post(post: ScheduledPost) -> dict[str, Any]:
    return {
        "id": str(post.id),
        "clipId": str(post.clip_id),
        "workspace_id": str(post.workspace_id),
        "title": post.title,
        "description": post.description,
        "platform": post.platform,
        "scheduledAt": post.scheduled_at.isoformat(),
        "status": post.status,
        "error_message": post.error_message,
    }


@router.get("/posts")
async def list_posts(
    workspace_id: uuid.UUID | None = None,
    user: CurrentUser = Depends(get_current_user),
    db: AsyncSession = Depends(get_db),
):
    if workspace_id is None:
        prof = await db.get(Profile, user.id)
        workspace_id = prof.active_workspace_id if prof else None
    if workspace_id is None:
        return {"posts": [], "history": []}

    await require_workspace_member(db, workspace_id, user.id)
    posts = (
        await db.execute(
            select(ScheduledPost)
            .where(ScheduledPost.workspace_id == workspace_id)
            .order_by(ScheduledPost.scheduled_at.asc())
        )
    ).scalars().all()
    history = (
        await db.execute(
            select(PublishingHistory)
            .where(PublishingHistory.workspace_id == workspace_id)
            .order_by(desc(PublishingHistory.attempted_at))
            .limit(50)
        )
    ).scalars().all()

    return {
        "posts": [_serialize_post(p) for p in posts],
        "history": [
            {
                "id": str(h.id),
                "scheduled_post_id": str(h.scheduled_post_id),
                "platform": h.platform,
                "status": h.status,
                "external_post_id": h.external_post_id,
                "external_url": h.external_url,
                "error_message": h.error_message,
                "attempted_at": h.attempted_at.isoformat(),
            }
            for h in history
        ],
    }


@router.post("/posts", status_code=status.HTTP_201_CREATED)
async def create_post(
    body: PostCreateRequest,
    user: CurrentUser = Depends(get_current_user),
    db: AsyncSession = Depends(get_db),
):
    clip = await db.get(Clip, body.clip_id)
    if clip is None:
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail="Clip not found.")
    await require_workspace_member(db, clip.workspace_id, user.id, ("owner", "admin", "editor"))

    acc = (
        await db.execute(
            select(SocialAccount).where(
                SocialAccount.workspace_id == clip.workspace_id,
                SocialAccount.platform == body.platform,
                SocialAccount.status == "connected",
            )
        )
    ).scalar_one_or_none()

    post = ScheduledPost(
        clip_id=clip.id,
        workspace_id=clip.workspace_id,
        social_account_id=acc.id if acc else None,
        created_by=user.id,
        platform=body.platform,
        title=body.title.strip(),
        description=body.description.strip(),
        scheduled_at=body.scheduled_at,
        status="scheduled",
    )
    db.add(post)
    await db.commit()
    return _serialize_post(post)


@router.patch("/posts/{post_id}")
async def update_post(
    post_id: uuid.UUID,
    body: PostUpdateRequest,
    user: CurrentUser = Depends(get_current_user),
    db: AsyncSession = Depends(get_db),
):
    post = await db.get(ScheduledPost, post_id)
    if post is None:
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail="Scheduled post not found.")
    await require_workspace_member(db, post.workspace_id, user.id, ("owner", "admin", "editor"))

    if body.title is not None:
        post.title = body.title.strip()
    if body.description is not None:
        post.description = body.description.strip()
    if body.platform is not None:
        post.platform = body.platform
    if body.scheduled_at is not None:
        post.scheduled_at = body.scheduled_at

    await db.commit()
    return _serialize_post(post)


@router.delete("/posts/{post_id}")
async def delete_post(
    post_id: uuid.UUID,
    user: CurrentUser = Depends(get_current_user),
    db: AsyncSession = Depends(get_db),
):
    post = await db.get(ScheduledPost, post_id)
    if post is None:
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail="Scheduled post not found.")
    await require_workspace_member(db, post.workspace_id, user.id, ("owner", "admin", "editor"))
    await db.delete(post)
    await db.commit()
    return {"deleted": True}


@router.post("/posts/{post_id}/publish")
async def publish_post_now(
    post_id: uuid.UUID,
    user: CurrentUser = Depends(get_current_user),
    db: AsyncSession = Depends(get_db),
):
    post = await db.get(ScheduledPost, post_id)
    if post is None:
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail="Scheduled post not found.")
    await require_workspace_member(db, post.workspace_id, user.id, ("owner", "admin", "editor"))

    acc = (
        await db.execute(
            select(SocialAccount).where(
                SocialAccount.workspace_id == post.workspace_id,
                SocialAccount.platform == post.platform,
                SocialAccount.status == "connected",
            )
        )
    ).scalar_one_or_none()
    if acc is None or not decrypt_secret(acc.encrypted_access_token):
        msg = f"No connected {post.platform} account with a valid OAuth token. Connect {post.platform} first."
        post.status = "failed"
        post.error_message = msg
        db.add(
            PublishingHistory(
                scheduled_post_id=post.id,
                workspace_id=post.workspace_id,
                platform=post.platform,
                status="failed",
                error_message=msg,
            )
        )
        await db.commit()
        raise HTTPException(status_code=status.HTTP_424_FAILED_DEPENDENCY, detail=msg)

    export = (
        await db.execute(
            select(ExportJob)
            .where(ExportJob.clip_id == post.clip_id, ExportJob.status == "completed")
            .order_by(desc(ExportJob.completed_at))
            .limit(1)
        )
    ).scalar_one_or_none()
    if export is None:
        msg = "Export a rendered video for this clip before publishing."
        post.status = "failed"
        post.error_message = msg
        db.add(
            PublishingHistory(
                scheduled_post_id=post.id,
                workspace_id=post.workspace_id,
                platform=post.platform,
                status="failed",
                error_message=msg,
            )
        )
        await db.commit()
        raise HTTPException(status_code=status.HTTP_409_CONFLICT, detail=msg)

    # Real platform API upload initiation requires platform-specific review & media container endpoint
    msg = (
        f"{post.platform} OAuth account connected, but live upload execution requires verified "
        f"{post.platform} app publishing approval and active upload container."
    )
    post.status = "failed"
    post.error_message = msg
    db.add(
        PublishingHistory(
            scheduled_post_id=post.id,
            workspace_id=post.workspace_id,
            platform=post.platform,
            status="failed",
            error_message=msg,
        )
    )
    await db.commit()
    raise HTTPException(status_code=status.HTTP_501_NOT_IMPLEMENTED, detail=msg)
