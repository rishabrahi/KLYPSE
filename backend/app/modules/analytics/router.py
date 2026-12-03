"""Database-backed analytics aggregations (daily/weekly/monthly, pipeline, AI usage, storage)."""

from __future__ import annotations

import uuid
from datetime import datetime, timedelta, timezone
from typing import Any, Literal

from fastapi import APIRouter, Depends, Query
from sqlalchemy import func, select
from sqlalchemy.ext.asyncio import AsyncSession

from app.core.dependencies import CurrentUser, get_current_user, require_workspace_member
from app.database.connection import get_db
from app.models.editing import Clip, ExportJob, ProcessingJob
from app.models.projects import Project
from app.models.system import AIUsageRecord, ScheduledPost, StorageRecord
from app.models.users import Profile

router = APIRouter(prefix="/analytics", tags=["Analytics"])


@router.get("/overview")
async def get_analytics_overview(
    workspace_id: uuid.UUID | None = None,
    range_param: Literal["7d", "30d", "90d"] = Query(default="7d", alias="range"),
    user: CurrentUser = Depends(get_current_user),
    db: AsyncSession = Depends(get_db),
):
    if workspace_id is None:
        prof = await db.get(Profile, user.id)
        workspace_id = prof.active_workspace_id if prof else None
    if workspace_id is None:
        return {"totals": {}, "pipeline": {}, "series": [], "publishing": {}, "storage": {}}

    await require_workspace_member(db, workspace_id, user.id)

    projects = (await db.execute(select(Project).where(Project.workspace_id == workspace_id))).scalars().all()
    clips = (await db.execute(select(Clip).where(Clip.workspace_id == workspace_id))).scalars().all()
    exports = (await db.execute(select(ExportJob).where(ExportJob.workspace_id == workspace_id))).scalars().all()
    posts = (await db.execute(select(ScheduledPost).where(ScheduledPost.workspace_id == workspace_id))).scalars().all()
    ai_runs = (
        await db.execute(select(AIUsageRecord).where(AIUsageRecord.workspace_id == workspace_id))
    ).scalars().all()
    storage_bytes = (
        await db.execute(
            select(func.coalesce(func.sum(StorageRecord.size_bytes), 0)).where(
                StorageRecord.workspace_id == workspace_id
            )
        )
    ).scalar_one()

    now = datetime.now(timezone.utc)
    days = {"7d": 7, "30d": 30, "90d": 90}[range_param]
    start_dt = now - timedelta(days=days)

    # Bucket real records into daily (7d), weekly (30d), or monthly (90d) points
    series: list[dict[str, Any]] = []
    if range_param == "7d":
        for offset in range(6, -1, -1):
            day = (now - timedelta(days=offset)).date()
            p_cnt = sum(1 for p in projects if p.created_at.date() == day)
            c_cnt = sum(1 for c in clips if c.created_at.date() == day)
            series.append({"label": day.strftime("%a"), "videos": p_cnt, "clips": c_cnt})
    elif range_param == "30d":
        for w in range(4):
            w_end = now - timedelta(days=(3 - w) * 7)
            w_start = w_end - timedelta(days=7)
            p_cnt = sum(1 for p in projects if w_start <= p.created_at.replace(tzinfo=timezone.utc) < w_end)
            c_cnt = sum(1 for c in clips if w_start <= c.created_at.replace(tzinfo=timezone.utc) < w_end)
            series.append({"label": f"Week {w + 1}", "videos": p_cnt, "clips": c_cnt})
    else:
        for m in range(3):
            m_end = now - timedelta(days=(2 - m) * 30)
            m_start = m_end - timedelta(days=30)
            p_cnt = sum(1 for p in projects if m_start <= p.created_at.replace(tzinfo=timezone.utc) < m_end)
            c_cnt = sum(1 for c in clips if m_start <= c.created_at.replace(tzinfo=timezone.utc) < m_end)
            series.append({"label": f"Month {m + 1}", "videos": p_cnt, "clips": c_cnt})

    ready_projects = sum(1 for p in projects if p.status == "ready")
    analyzing_projects = sum(1 for p in projects if p.status == "analyzing")
    draft_projects = sum(1 for p in projects if p.status == "draft")
    avg_ai_ms = int(sum(r.duration_ms for r in ai_runs) / len(ai_runs)) if ai_runs else 0

    return {
        "workspace_id": str(workspace_id),
        "range": range_param,
        "totals": {
            "total_projects": len(projects),
            "videos_processed": ready_projects,
            "total_clips": len(clips),
            "total_exports": len(exports),
            "successful_exports": sum(1 for e in exports if e.status == "completed"),
            "failed_exports": sum(1 for e in exports if e.status == "failed"),
        },
        "pipeline": {
            "draft_sources": draft_projects,
            "analyzing": analyzing_projects,
            "export_queued": sum(1 for e in exports if e.status in {"pending", "queued", "processing"}),
            "ai_requests": len(ai_runs),
            "avg_processing_ms": avg_ai_ms,
        },
        "storage": {
            "used_bytes": int(storage_bytes),
            "uploaded_count": sum(1 for p in projects if p.source == "upload"),
        },
        "publishing": {
            "scheduled": sum(1 for p in posts if p.status == "scheduled"),
            "published": sum(1 for p in posts if p.status == "published"),
            "failed": sum(1 for p in posts if p.status == "failed"),
        },
        "series": series,
        "recent_activity": [
            {
                "id": str(p.id),
                "title": p.title,
                "status": p.status,
                "created_at": p.created_at.isoformat(),
            }
            for p in sorted(projects, key=lambda x: x.created_at, reverse=True)[:5]
            if p.created_at.replace(tzinfo=timezone.utc) >= start_dt
        ],
    }
