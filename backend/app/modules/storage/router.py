"""Storage usage reporting, workspace quotas, authorized file retrieval, and temp cleanup."""

from __future__ import annotations

import uuid
from datetime import datetime, timedelta, timezone

from fastapi import APIRouter, Depends, HTTPException, Query, status
from fastapi.responses import FileResponse
from sqlalchemy import func, select
from sqlalchemy.ext.asyncio import AsyncSession

from app.core.config import get_settings
from app.core.dependencies import CurrentUser, get_current_user, get_optional_user, require_workspace_member
from app.database.connection import get_db
from app.models.projects import MediaAsset, Project
from app.models.system import StorageRecord
from app.models.users import Profile, Workspace
from app.services.storage_provider import get_storage_provider

router = APIRouter(prefix="/storage", tags=["Storage"])


@router.get("/summary")
async def storage_summary(
    workspace_id: uuid.UUID | None = None,
    user: CurrentUser = Depends(get_current_user),
    db: AsyncSession = Depends(get_db),
):
    if workspace_id is None:
        prof = await db.get(Profile, user.id)
        workspace_id = prof.active_workspace_id if prof else None
    if workspace_id is None:
        return {"used_bytes": 0, "quota_bytes": get_settings().workspace_quota_bytes, "breakdown": {}, "projects": []}

    await require_workspace_member(db, workspace_id, user.id)
    ws = await db.get(Workspace, workspace_id)
    quota = ws.storage_quota_bytes if ws else get_settings().workspace_quota_bytes

    rows = (
        await db.execute(
            select(StorageRecord.record_type, func.coalesce(func.sum(StorageRecord.size_bytes), 0))
            .where(StorageRecord.workspace_id == workspace_id)
            .group_by(StorageRecord.record_type)
        )
    ).all()
    breakdown = {rtype: int(total) for rtype, total in rows}
    used_bytes = sum(breakdown.values())

    projects = (
        await db.execute(select(Project).where(Project.workspace_id == workspace_id).order_by(Project.created_at.desc()))
    ).scalars().all()
    assets = (
        await db.execute(select(MediaAsset).where(MediaAsset.workspace_id == workspace_id))
    ).scalars().all()
    asset_by_proj = {a.project_id: a for a in assets}

    return {
        "workspace_id": str(workspace_id),
        "used_bytes": used_bytes,
        "quota_bytes": quota,
        "provider": get_settings().STORAGE_PROVIDER,
        "breakdown": breakdown,
        "projects": [
            {
                "id": str(p.id),
                "title": p.title,
                "source": p.source,
                "status": p.status,
                "size": p.size_bytes,
                "mediaId": str(asset_by_proj[p.id].id) if p.id in asset_by_proj else None,
            }
            for p in projects
        ],
    }


@router.get("/object")
async def get_storage_object(
    key: str = Query(..., min_length=1),
    user: CurrentUser | None = Depends(get_optional_user),
    db: AsyncSession = Depends(get_db),
):
    # Thumbnails are scoped under thumbnails/{workspace_id}/...
    parts = key.lstrip("/").split("/")
    if len(parts) < 2 or parts[0] not in {"thumbnails", "exports"}:
        raise HTTPException(status_code=status.HTTP_403_FORBIDDEN, detail="Access denied.")
    if parts[0] == "exports":
        if user is None:
            raise HTTPException(status_code=status.HTTP_401_UNAUTHORIZED, detail="Authentication required.")
        try:
            ws_id = uuid.UUID(parts[1])
        except ValueError as exc:
            raise HTTPException(status_code=status.HTTP_400_BAD_REQUEST, detail="Invalid workspace key.") from exc
        await require_workspace_member(db, ws_id, user.id)

    storage = get_storage_provider()
    try:
        path = storage.resolve_local_path(key)
    except ValueError as exc:
        raise HTTPException(status_code=status.HTTP_400_BAD_REQUEST, detail=str(exc)) from exc
    if not path.exists():
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail="Object not found.")
    return FileResponse(path)


@router.post("/cleanup")
async def cleanup_storage(
    workspace_id: uuid.UUID,
    user: CurrentUser = Depends(get_current_user),
    db: AsyncSession = Depends(get_db),
):
    await require_workspace_member(db, workspace_id, user.id, ("owner", "admin", "editor"))
    cutoff = datetime.now(timezone.utc) - timedelta(days=get_settings().EXPORT_RETENTION_DAYS)

    expired = (
        await db.execute(
            select(StorageRecord).where(
                StorageRecord.workspace_id == workspace_id,
                (StorageRecord.record_type == "temp") | (StorageRecord.expires_at < cutoff),
            )
        )
    ).scalars().all()

    storage = get_storage_provider()
    reclaimed = 0
    for rec in expired:
        reclaimed += rec.size_bytes
        storage.delete(rec.storage_key)
        await db.delete(rec)
    await db.commit()
    return {"cleaned_records": len(expired), "reclaimed_bytes": reclaimed}
