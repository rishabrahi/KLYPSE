"""Source URL validation and authorized public metadata retrieval (YouTube, Twitch, Kick, direct links)."""

from __future__ import annotations

import re
import uuid
from typing import Any
from urllib.parse import quote, urlparse

import httpx
from fastapi import APIRouter, Depends, HTTPException, status
from pydantic import BaseModel
from sqlalchemy import select
from sqlalchemy.ext.asyncio import AsyncSession

from app.core.dependencies import CurrentUser, get_current_user, require_workspace_member
from app.core.security import validate_external_url
from app.database.connection import get_db
from app.models.projects import Project, SourceReference

router = APIRouter(prefix="/imports", tags=["Imports"])

DIRECT_VIDEO_RE = re.compile(r"\.(mp4|webm|ogv|mov|m4v)$", re.IGNORECASE)


class ValidateImportRequest(BaseModel):
    url: str


def identify_platform(url: str) -> tuple[str, str | None]:
    parsed = urlparse(url)
    host = (parsed.hostname or "").lower().removeprefix("www.").removeprefix("m.")
    if host in {"youtube.com", "youtu.be"}:
        vid = None
        if host == "youtu.be":
            vid = parsed.path.strip("/").split("/")[0] or None
        elif "v=" in parsed.query:
            for part in parsed.query.split("&"):
                if part.startswith("v="):
                    vid = part[2:]
                    break
        elif "/shorts/" in parsed.path:
            vid = parsed.path.split("/shorts/", 1)[-1].split("/")[0]
        return "YouTube", vid
    if host == "twitch.tv":
        slug = parsed.path.strip("/").split("/")[0] or None
        return "Twitch", slug
    if host == "kick.com":
        slug = parsed.path.strip("/").split("/")[0] or None
        return "Kick", slug
    if DIRECT_VIDEO_RE.search(parsed.path):
        return "Direct link", None
    return "External link", None


async def inspect_source_url(raw_url: str) -> dict[str, Any]:
    safe_url = validate_external_url(raw_url, resolve_dns=True)
    platform, ext_id = identify_platform(safe_url)
    is_direct = platform == "Direct link"

    result: dict[str, Any] = {
        "url": safe_url,
        "platform": platform,
        "external_id": ext_id,
        "title": f"{platform} video",
        "author_name": None,
        "thumbnail_url": None,
        "is_direct_media": is_direct,
        "is_accessible": is_direct,
        "access_status": "direct_playable" if is_direct else "reference_only",
        "access_note": (
            "Direct video URL validated for browser/server playback."
            if is_direct
            else (
                f"{platform} watch links are saved as source references. "
                "Spliceform does not bypass DRM or platform restrictions; upload the original video file "
                "or connect an authorized media source to run AI clipping."
            )
        ),
    }

    if platform == "YouTube":
        try:
            async with httpx.AsyncClient(timeout=5.0) as client:
                oembed = await client.get(
                    f"https://www.youtube.com/oembed?url={quote(safe_url, safe='')}&format=json"
                )
                if oembed.status_code == 200:
                    data = oembed.json()
                    result["title"] = data.get("title") or result["title"]
                    result["author_name"] = data.get("author_name")
                    result["thumbnail_url"] = data.get("thumbnail_url")
        except Exception:
            pass
    elif is_direct:
        try:
            async with httpx.AsyncClient(timeout=5.0, follow_redirects=False) as client:
                head = await client.head(safe_url)
                if head.status_code >= 400:
                    result["is_accessible"] = False
                    result["access_status"] = "unreachable"
                    result["access_note"] = f"Direct URL returned HTTP {head.status_code}."
        except Exception as exc:
            result["is_accessible"] = False
            result["access_status"] = "unreachable"
            result["access_note"] = f"Could not reach direct video URL ({exc})."

    return result


@router.post("/validate")
async def validate_import_url(
    body: ValidateImportRequest,
    user: CurrentUser = Depends(get_current_user),
):
    try:
        return await inspect_source_url(body.url)
    except ValueError as exc:
        raise HTTPException(status_code=status.HTTP_400_BAD_REQUEST, detail=str(exc)) from exc


@router.get("/{project_id}")
async def get_project_source_reference(
    project_id: uuid.UUID,
    user: CurrentUser = Depends(get_current_user),
    db: AsyncSession = Depends(get_db),
):
    proj = await db.get(Project, project_id)
    if proj is None:
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail="Project not found.")
    await require_workspace_member(db, proj.workspace_id, user.id)

    ref = (
        await db.execute(select(SourceReference).where(SourceReference.project_id == project_id).limit(1))
    ).scalar_one_or_none()
    if ref is None:
        return {"project_id": str(project_id), "reference": None}
    return {
        "project_id": str(project_id),
        "reference": {
            "id": str(ref.id),
            "url": ref.url,
            "platform": ref.platform,
            "external_id": ref.external_id,
            "title": ref.title,
            "author_name": ref.author_name,
            "thumbnail_url": ref.thumbnail_url,
            "is_direct_media": ref.is_direct_media,
            "is_accessible": ref.is_accessible,
            "access_status": ref.access_status,
            "access_note": ref.access_note,
        },
    }
