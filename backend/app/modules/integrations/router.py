"""Official OAuth2 social integrations (YouTube, Instagram, TikTok) with encrypted token storage."""

from __future__ import annotations

import secrets
import uuid
from datetime import datetime, timedelta, timezone
from urllib.parse import urlencode

import httpx
from fastapi import APIRouter, Depends, HTTPException, Query, status
from sqlalchemy import select
from sqlalchemy.ext.asyncio import AsyncSession

from app.core.config import get_settings
from app.core.dependencies import CurrentUser, get_current_user, record_audit, require_workspace_member
from app.core.security import decrypt_secret, encrypt_secret
from app.database.connection import get_db
from app.models.system import SocialAccount
from app.models.users import Profile

router = APIRouter(prefix="/integrations", tags=["Integrations"])

# In-memory short-lived OAuth state store (production deployments with multiple workers can use Redis)
_OAUTH_STATES: dict[str, dict] = {}


def _platform_credentials(platform: str) -> tuple[str, str]:
    settings = get_settings()
    if platform == "YouTube":
        return settings.YOUTUBE_CLIENT_ID, settings.YOUTUBE_CLIENT_SECRET
    if platform == "Instagram":
        return settings.INSTAGRAM_CLIENT_ID, settings.INSTAGRAM_CLIENT_SECRET
    if platform == "TikTok":
        return settings.TIKTOK_CLIENT_KEY, settings.TIKTOK_CLIENT_SECRET
    return "", ""


@router.get("/accounts")
async def list_social_accounts(
    workspace_id: uuid.UUID | None = None,
    user: CurrentUser = Depends(get_current_user),
    db: AsyncSession = Depends(get_db),
):
    if workspace_id is None:
        prof = await db.get(Profile, user.id)
        workspace_id = prof.active_workspace_id if prof else None
    if workspace_id is None:
        return {"platforms": []}

    await require_workspace_member(db, workspace_id, user.id)
    accounts = (
        await db.execute(select(SocialAccount).where(SocialAccount.workspace_id == workspace_id))
    ).scalars().all()
    by_platform = {a.platform: a for a in accounts}

    platforms = []
    for plat in ("YouTube", "Instagram", "TikTok"):
        cid, csec = _platform_credentials(plat)
        configured = bool(cid and csec)
        acc = by_platform.get(plat)
        platforms.append(
            {
                "platform": plat,
                "credentials_configured": configured,
                "connected": bool(acc and acc.status == "connected"),
                "account_id": str(acc.id) if acc else None,
                "account_name": acc.account_name if acc else None,
                "status": acc.status if acc else ("not_connected" if configured else "credentials_required"),
                "requirement_note": (
                    None
                    if configured
                    else f"Set {plat.upper()} OAuth client credentials in backend .env to enable live OAuth connection."
                ),
            }
        )
    return {"workspace_id": str(workspace_id), "platforms": platforms}


@router.post("/{platform}/connect")
async def start_oauth_connect(
    platform: str,
    workspace_id: uuid.UUID,
    user: CurrentUser = Depends(get_current_user),
    db: AsyncSession = Depends(get_db),
):
    if platform not in {"YouTube", "Instagram", "TikTok"}:
        raise HTTPException(status_code=status.HTTP_400_BAD_REQUEST, detail="Unsupported social platform.")
    await require_workspace_member(db, workspace_id, user.id, ("owner", "admin"))

    cid, csec = _platform_credentials(platform)
    if not (cid and csec):
        raise HTTPException(
            status_code=status.HTTP_424_FAILED_DEPENDENCY,
            detail=(
                f"{platform} OAuth credentials are not configured on this backend. "
                f"Add official developer app credentials in backend/.env to connect your {platform} account."
            ),
        )

    settings = get_settings()
    state = secrets.token_urlsafe(24)
    _OAUTH_STATES[state] = {
        "user_id": str(user.id),
        "workspace_id": str(workspace_id),
        "platform": platform,
        "expires_at": datetime.now(timezone.utc) + timedelta(minutes=15),
    }
    redirect_uri = f"{settings.BACKEND_URL.rstrip('/')}/api/v1/integrations/{platform}/callback"

    if platform == "YouTube":
        auth_url = "https://accounts.google.com/o/oauth2/v2/auth?" + urlencode(
            {
                "client_id": cid,
                "redirect_uri": redirect_uri,
                "response_type": "code",
                "scope": "https://www.googleapis.com/auth/youtube.upload https://www.googleapis.com/auth/youtube.readonly",
                "access_type": "offline",
                "prompt": "consent",
                "state": state,
            }
        )
    elif platform == "Instagram":
        auth_url = "https://www.facebook.com/v20.0/dialog/oauth?" + urlencode(
            {
                "client_id": cid,
                "redirect_uri": redirect_uri,
                "scope": "instagram_basic,instagram_content_publish,pages_show_list",
                "response_type": "code",
                "state": state,
            }
        )
    else:
        auth_url = "https://www.tiktok.com/v2/auth/authorize/?" + urlencode(
            {
                "client_key": cid,
                "redirect_uri": redirect_uri,
                "response_type": "code",
                "scope": "user.info.basic,video.publish,video.upload",
                "state": state,
            }
        )

    return {"auth_url": auth_url, "state": state}


@router.get("/{platform}/callback")
async def oauth_callback(
    platform: str,
    code: str = Query(...),
    state: str = Query(...),
    db: AsyncSession = Depends(get_db),
):
    saved = _OAUTH_STATES.pop(state, None)
    if saved is None or saved["platform"] != platform or datetime.now(timezone.utc) > saved["expires_at"]:
        raise HTTPException(status_code=status.HTTP_400_BAD_REQUEST, detail="Invalid or expired OAuth state.")

    cid, csec = _platform_credentials(platform)
    settings = get_settings()
    redirect_uri = f"{settings.BACKEND_URL.rstrip('/')}/api/v1/integrations/{platform}/callback"

    token_data: dict = {}
    async with httpx.AsyncClient(timeout=15.0) as client:
        if platform == "YouTube":
            resp = await client.post(
                "https://oauth2.googleapis.com/token",
                data={
                    "client_id": cid,
                    "client_secret": csec,
                    "code": code,
                    "grant_type": "authorization_code",
                    "redirect_uri": redirect_uri,
                },
            )
            resp.raise_for_status()
            token_data = resp.json()
        elif platform == "Instagram":
            resp = await client.get(
                "https://graph.facebook.com/v20.0/oauth/access_token",
                params={"client_id": cid, "client_secret": csec, "redirect_uri": redirect_uri, "code": code},
            )
            resp.raise_for_status()
            token_data = resp.json()
        else:
            resp = await client.post(
                "https://open.tiktokapis.com/v2/oauth/token/",
                data={
                    "client_key": cid,
                    "client_secret": csec,
                    "code": code,
                    "grant_type": "authorization_code",
                    "redirect_uri": redirect_uri,
                },
            )
            resp.raise_for_status()
            token_data = resp.json()

    access_token = str(token_data.get("access_token") or "")
    refresh_token = str(token_data.get("refresh_token") or "")
    expires_in = int(token_data.get("expires_in") or 3600)
    ws_id = uuid.UUID(saved["workspace_id"])
    uid = uuid.UUID(saved["user_id"])

    existing = (
        await db.execute(
            select(SocialAccount).where(SocialAccount.workspace_id == ws_id, SocialAccount.platform == platform)
        )
    ).scalar_one_or_none()
    if existing:
        existing.encrypted_access_token = encrypt_secret(access_token)
        if refresh_token:
            existing.encrypted_refresh_token = encrypt_secret(refresh_token)
        existing.token_expires_at = datetime.now(timezone.utc) + timedelta(seconds=expires_in)
        existing.status = "connected"
    else:
        db.add(
            SocialAccount(
                workspace_id=ws_id,
                user_id=uid,
                platform=platform,
                external_account_id=str(token_data.get("open_id") or f"{platform.lower()}_{ws_id.hex[:8]}"),
                account_name=f"{platform} Account",
                encrypted_access_token=encrypt_secret(access_token),
                encrypted_refresh_token=encrypt_secret(refresh_token),
                token_expires_at=datetime.now(timezone.utc) + timedelta(seconds=expires_in),
                scopes=str(token_data.get("scope") or ""),
                status="connected",
            )
        )

    await record_audit(db, "integration.connect", "social_account", platform, user_id=uid, workspace_id=ws_id)
    await db.commit()
    return {"connected": True, "platform": platform}


@router.delete("/{platform}")
async def disconnect_platform(
    platform: str,
    workspace_id: uuid.UUID,
    user: CurrentUser = Depends(get_current_user),
    db: AsyncSession = Depends(get_db),
):
    await require_workspace_member(db, workspace_id, user.id, ("owner", "admin"))
    acc = (
        await db.execute(
            select(SocialAccount).where(SocialAccount.workspace_id == workspace_id, SocialAccount.platform == platform)
        )
    ).scalar_one_or_none()
    if acc:
        await db.delete(acc)
        await record_audit(db, "integration.disconnect", "social_account", platform, user_id=user.id, workspace_id=workspace_id)
        await db.commit()
    return {"disconnected": True}
