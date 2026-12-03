"""FastAPI authentication, workspace RBAC, and audit logging dependencies."""

from __future__ import annotations

import uuid
from dataclasses import dataclass
from typing import Any, Iterable

from fastapi import Depends, HTTPException, Request, status
from fastapi.security import HTTPAuthorizationCredentials, HTTPBearer
from sqlalchemy import select
from sqlalchemy.ext.asyncio import AsyncSession

from app.core.security import decode_jwt
from app.database.connection import get_db
from app.models.system import AuditLog
from app.models.users import Profile, Workspace, WorkspaceMember

bearer_scheme = HTTPBearer(auto_error=False)


@dataclass
class CurrentUser:
    id: uuid.UUID
    email: str
    auth_provider: str


async def ensure_user_profile_and_workspace(
    db: AsyncSession, user_id: uuid.UUID, email: str, display_name: str | None = None
) -> Profile:
    """Ensure a Profile and at least one Workspace exist for an authenticated user (e.g., first Supabase login)."""
    profile = await db.get(Profile, user_id)
    if profile is None:
        name = (display_name or (email.split("@")[0] if email else "Creator"))[:120]
        profile = Profile(
            id=user_id,
            email=email,
            display_name=name or "Creator",
            preferences={
                "theme": "dark",
                "reducedMotion": False,
                "notifyProjects": True,
                "notifyPublishing": False,
                "language": "English",
                "ratio": "9:16",
                "remember": True,
                "speechModel": "base",
                "speechLanguage": "Auto-detect",
                "provider": {"provider": "Ollama", "model": "llama3.2", "baseUrl": "http://localhost:11434/v1"},
            },
        )
        db.add(profile)
        await db.flush()

    # Check if user belongs to any workspace
    membership = (
        await db.execute(select(WorkspaceMember).where(WorkspaceMember.user_id == user_id).limit(1))
    ).scalar_one_or_none()

    if membership is None:
        initials = "".join(part[0] for part in profile.display_name.split()[:2]).upper() or "S"
        ws = Workspace(
            owner_id=user_id,
            name=f"{profile.display_name} Studio"[:100],
            avatar=initials[:3],
            color="#dcf66b",
        )
        db.add(ws)
        await db.flush()
        db.add(WorkspaceMember(workspace_id=ws.id, user_id=user_id, role="owner", invited_by=user_id))
        profile.active_workspace_id = ws.id
        await db.commit()
    elif profile.active_workspace_id is None:
        profile.active_workspace_id = membership.workspace_id
        await db.commit()
    else:
        await db.commit()

    return profile


async def get_current_user(
    credentials: HTTPAuthorizationCredentials | None = Depends(bearer_scheme),
    db: AsyncSession = Depends(get_db),
) -> CurrentUser:
    if credentials is None or not credentials.credentials:
        raise HTTPException(
            status_code=status.HTTP_401_UNAUTHORIZED,
            detail="Authentication required.",
            headers={"WWW-Authenticate": "Bearer"},
        )

    claims = decode_jwt(credentials.credentials)
    if claims.get("type") == "refresh":
        raise HTTPException(status_code=status.HTTP_401_UNAUTHORIZED, detail="Refresh token cannot be used here.")

    sub = claims.get("sub")
    if not sub:
        raise HTTPException(status_code=status.HTTP_401_UNAUTHORIZED, detail="Token missing subject.")
    try:
        user_id = uuid.UUID(str(sub))
    except ValueError as exc:
        raise HTTPException(status_code=status.HTTP_401_UNAUTHORIZED, detail="Invalid subject UUID.") from exc

    email = str(claims.get("email") or "")
    provider = str(claims.get("_auth_provider") or "local")
    user_meta = claims.get("user_metadata") or {}
    display_name = user_meta.get("display_name") if isinstance(user_meta, dict) else None

    await ensure_user_profile_and_workspace(db, user_id, email, display_name)
    return CurrentUser(id=user_id, email=email, auth_provider=provider)


async def get_optional_user(
    credentials: HTTPAuthorizationCredentials | None = Depends(bearer_scheme),
    db: AsyncSession = Depends(get_db),
) -> CurrentUser | None:
    if credentials is None or not credentials.credentials:
        return None
    return await get_current_user(credentials, db)


async def require_workspace_member(
    db: AsyncSession,
    workspace_id: uuid.UUID,
    user_id: uuid.UUID,
    allowed_roles: Iterable[str] = ("owner", "admin", "editor", "viewer"),
) -> WorkspaceMember:
    ws = await db.get(Workspace, workspace_id)
    if ws is None:
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail="Workspace not found.")

    member = (
        await db.execute(
            select(WorkspaceMember).where(
                WorkspaceMember.workspace_id == workspace_id,
                WorkspaceMember.user_id == user_id,
            )
        )
    ).scalar_one_or_none()

    if member is None:
        raise HTTPException(status_code=status.HTTP_403_FORBIDDEN, detail="You do not have access to this workspace.")

    if member.role not in set(allowed_roles):
        raise HTTPException(
            status_code=status.HTTP_403_FORBIDDEN,
            detail=f"Workspace role '{member.role}' cannot perform this action.",
        )
    return member


async def record_audit(
    db: AsyncSession,
    action: str,
    resource_type: str,
    resource_id: str = "",
    user_id: uuid.UUID | None = None,
    workspace_id: uuid.UUID | None = None,
    request: Request | None = None,
    details: dict[str, Any] | None = None,
) -> None:
    ip = request.client.host if request and request.client else None
    db.add(
        AuditLog(
            user_id=user_id,
            workspace_id=workspace_id,
            action=action,
            resource_type=resource_type,
            resource_id=str(resource_id),
            ip_address=ip,
            details_json=details or {},
        )
    )
    await db.flush()
