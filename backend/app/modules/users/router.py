"""User profile, preferences, and account deletion routes."""

from __future__ import annotations

import httpx
from fastapi import APIRouter, Depends, HTTPException, status
from sqlalchemy.ext.asyncio import AsyncSession

from app.core.config import get_settings
from app.core.dependencies import CurrentUser, get_current_user, record_audit, require_workspace_member
from app.database.connection import get_db
from app.models.users import LocalAuthUser, Profile
from app.schemas.common import PreferencesUpdateRequest, ProfileUpdateRequest

router = APIRouter(prefix="/users", tags=["Users"])


@router.get("/me")
async def get_profile(user: CurrentUser = Depends(get_current_user), db: AsyncSession = Depends(get_db)):
    profile = await db.get(Profile, user.id)
    if profile is None:
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail="Profile not found.")
    return {
        "id": str(profile.id),
        "email": profile.email,
        "display_name": profile.display_name,
        "avatar_url": profile.avatar_url,
        "active_workspace_id": str(profile.active_workspace_id) if profile.active_workspace_id else None,
        "preferences": profile.preferences,
        "storage_quota_bytes": profile.storage_quota_bytes,
    }


@router.patch("/me")
async def update_profile(
    body: ProfileUpdateRequest,
    user: CurrentUser = Depends(get_current_user),
    db: AsyncSession = Depends(get_db),
):
    profile = await db.get(Profile, user.id)
    if profile is None:
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail="Profile not found.")

    if body.display_name is not None:
        profile.display_name = body.display_name.strip()
    if body.email is not None:
        profile.email = body.email.strip().lower()
    if body.active_workspace_id is not None:
        await require_workspace_member(db, body.active_workspace_id, user.id)
        profile.active_workspace_id = body.active_workspace_id

    await db.commit()
    return {
        "id": str(profile.id),
        "email": profile.email,
        "display_name": profile.display_name,
        "active_workspace_id": str(profile.active_workspace_id) if profile.active_workspace_id else None,
        "preferences": profile.preferences,
    }


@router.put("/me/preferences")
async def update_preferences(
    body: PreferencesUpdateRequest,
    user: CurrentUser = Depends(get_current_user),
    db: AsyncSession = Depends(get_db),
):
    profile = await db.get(Profile, user.id)
    if profile is None:
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail="Profile not found.")

    prefs = dict(profile.preferences or {})
    updates = body.model_dump(exclude_none=True)
    # Never allow persisting raw provider API keys in profile preferences
    if "provider" in updates and isinstance(updates["provider"], dict):
        updates["provider"].pop("apiKey", None)
        updates["provider"].pop("api_key", None)
    prefs.update(updates)
    profile.preferences = prefs
    await db.commit()
    return {"preferences": profile.preferences}


@router.delete("/me")
async def delete_account(user: CurrentUser = Depends(get_current_user), db: AsyncSession = Depends(get_db)):
    settings = get_settings()
    await record_audit(db, "user.delete", "user", str(user.id), user_id=user.id)

    local_auth = await db.get(LocalAuthUser, user.id)
    if local_auth:
        await db.delete(local_auth)

    profile = await db.get(Profile, user.id)
    if profile:
        await db.delete(profile)
    await db.commit()

    if settings.APP_MODE == "supabase" and settings.SUPABASE_URL and settings.SUPABASE_SERVICE_ROLE_KEY:
        async with httpx.AsyncClient(timeout=10.0) as client:
            await client.delete(
                f"{settings.SUPABASE_URL.rstrip('/')}/auth/v1/admin/users/{user.id}",
                headers={
                    "apikey": settings.SUPABASE_SERVICE_ROLE_KEY,
                    "Authorization": f"Bearer {settings.SUPABASE_SERVICE_ROLE_KEY}",
                },
            )

    return {"deleted": True}
