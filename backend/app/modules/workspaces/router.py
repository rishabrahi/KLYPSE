"""Workspace (Creator studio) CRUD and RBAC member management."""

from __future__ import annotations

import uuid

from fastapi import APIRouter, Depends, HTTPException, status
from sqlalchemy import func, select
from sqlalchemy.ext.asyncio import AsyncSession

from app.core.config import get_settings
from app.core.dependencies import CurrentUser, get_current_user, record_audit, require_workspace_member
from app.database.connection import get_db
from app.models.projects import Project
from app.models.users import Profile, Workspace, WorkspaceMember
from app.schemas.common import (
    MemberInviteRequest,
    MemberRoleUpdateRequest,
    WorkspaceCreateRequest,
    WorkspaceUpdateRequest,
)

router = APIRouter(prefix="/workspaces", tags=["Workspaces"])


def _serialize_workspace(ws: Workspace, role: str, project_count: int = 0) -> dict:
    return {
        "id": str(ws.id),
        "owner_id": str(ws.owner_id),
        "name": ws.name,
        "avatar": ws.avatar,
        "color": ws.color,
        "language": ws.language,
        "captionStyle": ws.caption_style,
        "aspectRatio": ws.aspect_ratio,
        "clipDuration": ws.clip_duration,
        "aiPreference": ws.ai_preference,
        "publishingPreference": ws.publishing_preference,
        "role": role,
        "project_count": project_count,
        "storage_quota_bytes": ws.storage_quota_bytes,
        "created_at": ws.created_at.isoformat(),
    }


@router.get("")
async def list_workspaces(user: CurrentUser = Depends(get_current_user), db: AsyncSession = Depends(get_db)):
    rows = (
        await db.execute(
            select(Workspace, WorkspaceMember.role)
            .join(WorkspaceMember, WorkspaceMember.workspace_id == Workspace.id)
            .where(WorkspaceMember.user_id == user.id)
            .order_by(Workspace.created_at.asc())
        )
    ).all()

    counts_rows = (
        await db.execute(
            select(Project.workspace_id, func.count(Project.id))
            .where(Project.workspace_id.in_([ws.id for ws, _ in rows] or [uuid.uuid4()]))
            .group_by(Project.workspace_id)
        )
    ).all()
    counts = {ws_id: count for ws_id, count in counts_rows}

    return {"workspaces": [_serialize_workspace(ws, role, counts.get(ws.id, 0)) for ws, role in rows]}


@router.post("", status_code=status.HTTP_201_CREATED)
async def create_workspace(
    body: WorkspaceCreateRequest,
    user: CurrentUser = Depends(get_current_user),
    db: AsyncSession = Depends(get_db),
):
    settings = get_settings()
    initials = body.avatar.strip().upper() or "".join(w[0] for w in body.name.split()[:2]).upper() or "S"
    ws = Workspace(
        owner_id=user.id,
        name=body.name.strip(),
        avatar=initials[:3],
        color=body.color,
        language=body.language,
        caption_style=body.caption_style,
        aspect_ratio=body.aspect_ratio,
        clip_duration=body.clip_duration,
        ai_preference=body.ai_preference,
        publishing_preference=body.publishing_preference,
        storage_quota_bytes=settings.workspace_quota_bytes,
    )
    db.add(ws)
    await db.flush()
    db.add(WorkspaceMember(workspace_id=ws.id, user_id=user.id, role="owner", invited_by=user.id))

    profile = await db.get(Profile, user.id)
    if profile:
        profile.active_workspace_id = ws.id

    await record_audit(db, "workspace.create", "workspace", str(ws.id), user_id=user.id, workspace_id=ws.id)
    await db.commit()
    return _serialize_workspace(ws, "owner", 0)


@router.get("/{workspace_id}")
async def get_workspace(
    workspace_id: uuid.UUID,
    user: CurrentUser = Depends(get_current_user),
    db: AsyncSession = Depends(get_db),
):
    member = await require_workspace_member(db, workspace_id, user.id)
    ws = await db.get(Workspace, workspace_id)
    assert ws is not None
    members_rows = (
        await db.execute(
            select(WorkspaceMember, Profile)
            .join(Profile, Profile.id == WorkspaceMember.user_id)
            .where(WorkspaceMember.workspace_id == workspace_id)
        )
    ).all()
    return {
        **_serialize_workspace(ws, member.role),
        "members": [
            {
                "user_id": str(prof.id),
                "email": prof.email,
                "display_name": prof.display_name,
                "role": wm.role,
                "joined_at": wm.created_at.isoformat(),
            }
            for wm, prof in members_rows
        ],
    }


@router.patch("/{workspace_id}")
async def update_workspace(
    workspace_id: uuid.UUID,
    body: WorkspaceUpdateRequest,
    user: CurrentUser = Depends(get_current_user),
    db: AsyncSession = Depends(get_db),
):
    member = await require_workspace_member(db, workspace_id, user.id, ("owner", "admin"))
    ws = await db.get(Workspace, workspace_id)
    assert ws is not None

    for field, attr in [
        ("name", "name"),
        ("avatar", "avatar"),
        ("color", "color"),
        ("language", "language"),
        ("caption_style", "caption_style"),
        ("aspect_ratio", "aspect_ratio"),
        ("clip_duration", "clip_duration"),
        ("ai_preference", "ai_preference"),
        ("publishing_preference", "publishing_preference"),
    ]:
        val = getattr(body, field)
        if val is not None:
            setattr(ws, attr, val.strip() if isinstance(val, str) else val)

    await record_audit(db, "workspace.update", "workspace", str(ws.id), user_id=user.id, workspace_id=ws.id)
    await db.commit()
    return _serialize_workspace(ws, member.role)


@router.delete("/{workspace_id}")
async def delete_workspace(
    workspace_id: uuid.UUID,
    user: CurrentUser = Depends(get_current_user),
    db: AsyncSession = Depends(get_db),
):
    await require_workspace_member(db, workspace_id, user.id, ("owner",))
    ws = await db.get(Workspace, workspace_id)
    assert ws is not None

    other = (
        await db.execute(
            select(WorkspaceMember.workspace_id)
            .where(WorkspaceMember.user_id == user.id, WorkspaceMember.workspace_id != workspace_id)
            .limit(1)
        )
    ).scalar_one_or_none()
    if other is None:
        raise HTTPException(
            status_code=status.HTTP_400_BAD_REQUEST,
            detail="You must keep at least one active workspace.",
        )

    profile = await db.get(Profile, user.id)
    if profile and profile.active_workspace_id == workspace_id:
        profile.active_workspace_id = other

    await record_audit(db, "workspace.delete", "workspace", str(workspace_id), user_id=user.id)
    await db.delete(ws)
    await db.commit()
    return {"deleted": True, "active_workspace_id": str(other)}


@router.post("/{workspace_id}/members", status_code=status.HTTP_201_CREATED)
async def invite_member(
    workspace_id: uuid.UUID,
    body: MemberInviteRequest,
    user: CurrentUser = Depends(get_current_user),
    db: AsyncSession = Depends(get_db),
):
    await require_workspace_member(db, workspace_id, user.id, ("owner", "admin"))
    target_profile = (
        await db.execute(select(Profile).where(Profile.email == body.email.strip().lower()))
    ).scalar_one_or_none()
    if target_profile is None:
        raise HTTPException(
            status_code=status.HTTP_404_NOT_FOUND,
            detail="No registered Spliceform user found with that email address.",
        )

    existing = (
        await db.execute(
            select(WorkspaceMember).where(
                WorkspaceMember.workspace_id == workspace_id,
                WorkspaceMember.user_id == target_profile.id,
            )
        )
    ).scalar_one_or_none()
    if existing:
        existing.role = body.role
    else:
        db.add(
            WorkspaceMember(
                workspace_id=workspace_id,
                user_id=target_profile.id,
                role=body.role,
                invited_by=user.id,
            )
        )

    await record_audit(
        db,
        "workspace.member_invite",
        "workspace_member",
        str(target_profile.id),
        user_id=user.id,
        workspace_id=workspace_id,
        details={"role": body.role},
    )
    await db.commit()
    return {
        "user_id": str(target_profile.id),
        "email": target_profile.email,
        "display_name": target_profile.display_name,
        "role": body.role,
    }


@router.patch("/{workspace_id}/members/{member_user_id}")
async def update_member_role(
    workspace_id: uuid.UUID,
    member_user_id: uuid.UUID,
    body: MemberRoleUpdateRequest,
    user: CurrentUser = Depends(get_current_user),
    db: AsyncSession = Depends(get_db),
):
    await require_workspace_member(db, workspace_id, user.id, ("owner", "admin"))
    target = (
        await db.execute(
            select(WorkspaceMember).where(
                WorkspaceMember.workspace_id == workspace_id,
                WorkspaceMember.user_id == member_user_id,
            )
        )
    ).scalar_one_or_none()
    if target is None:
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail="Workspace member not found.")
    if target.role == "owner":
        raise HTTPException(status_code=status.HTTP_400_BAD_REQUEST, detail="Cannot change owner role.")
    target.role = body.role
    await db.commit()
    return {"user_id": str(member_user_id), "role": target.role}


@router.delete("/{workspace_id}/members/{member_user_id}")
async def remove_member(
    workspace_id: uuid.UUID,
    member_user_id: uuid.UUID,
    user: CurrentUser = Depends(get_current_user),
    db: AsyncSession = Depends(get_db),
):
    await require_workspace_member(db, workspace_id, user.id, ("owner", "admin"))
    target = (
        await db.execute(
            select(WorkspaceMember).where(
                WorkspaceMember.workspace_id == workspace_id,
                WorkspaceMember.user_id == member_user_id,
            )
        )
    ).scalar_one_or_none()
    if target is None:
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail="Workspace member not found.")
    if target.role == "owner":
        raise HTTPException(status_code=status.HTTP_400_BAD_REQUEST, detail="Cannot remove workspace owner.")
    await db.delete(target)
    await db.commit()
    return {"removed": True}
