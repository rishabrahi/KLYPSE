"""Authentication routes supporting Mode A (Supabase Auth) and Mode B (Local PostgreSQL/SQLite)."""

from __future__ import annotations

import secrets
import uuid
from datetime import datetime, timedelta, timezone

import httpx
from fastapi import APIRouter, Depends, HTTPException, Request, status
from sqlalchemy import select, text
from sqlalchemy.ext.asyncio import AsyncSession

from app.core.config import get_settings
from app.core.dependencies import (
    CurrentUser,
    ensure_user_profile_and_workspace,
    get_current_user,
    record_audit,
)
from app.core.security import (
    create_access_token,
    create_refresh_token,
    decode_jwt,
    hash_password,
    verify_password,
)
from app.database.connection import get_db
from app.models.users import LocalAuthUser, Profile, Workspace, WorkspaceMember
from app.schemas.common import (
    ForgotPasswordRequest,
    LoginRequest,
    RefreshRequest,
    RegisterRequest,
    ResetPasswordRequest,
    TokenResponse,
    VerifyEmailRequest,
)

router = APIRouter(prefix="/auth", tags=["Auth"])


async def _serialize_user_bundle(db: AsyncSession, profile: Profile) -> dict:
    memberships = (
        await db.execute(
            select(Workspace, WorkspaceMember.role)
            .join(WorkspaceMember, WorkspaceMember.workspace_id == Workspace.id)
            .where(WorkspaceMember.user_id == profile.id)
        )
    ).all()
    workspaces = [
        {
            "id": str(ws.id),
            "name": ws.name,
            "avatar": ws.avatar,
            "color": ws.color,
            "role": role,
            "language": ws.language,
            "caption_style": ws.caption_style,
            "aspect_ratio": ws.aspect_ratio,
            "clip_duration": ws.clip_duration,
            "ai_preference": ws.ai_preference,
            "publishing_preference": ws.publishing_preference,
        }
        for ws, role in memberships
    ]
    return {
        "id": str(profile.id),
        "email": profile.email,
        "display_name": profile.display_name,
        "active_workspace_id": str(profile.active_workspace_id) if profile.active_workspace_id else None,
        "preferences": profile.preferences,
        "workspaces": workspaces,
    }


async def _sync_pg_auth_user(db: AsyncSession, user_id: uuid.UUID, email: str, password_hash: str) -> None:
    settings = get_settings()
    if not settings.is_postgres:
        return
    await db.execute(
        text(
            """
            INSERT INTO auth.users (id, email, encrypted_password, email_confirmed_at)
            VALUES (:id, :email, :pw, now())
            ON CONFLICT (email) DO NOTHING
            """
        ),
        {"id": str(user_id), "email": email, "pw": password_hash},
    )


@router.post("/register", response_model=TokenResponse, status_code=status.HTTP_201_CREATED)
async def register(body: RegisterRequest, request: Request, db: AsyncSession = Depends(get_db)):
    settings = get_settings()
    email = body.email.strip().lower()

    if settings.APP_MODE == "supabase" and settings.SUPABASE_URL and settings.SUPABASE_ANON_KEY:
        async with httpx.AsyncClient(timeout=10.0) as client:
            resp = await client.post(
                f"{settings.SUPABASE_URL.rstrip('/')}/auth/v1/signup",
                headers={"apikey": settings.SUPABASE_ANON_KEY, "Content-Type": "application/json"},
                json={"email": email, "password": body.password, "data": {"display_name": body.display_name}},
            )
            data = resp.json()
            if resp.status_code >= 400:
                raise HTTPException(status_code=resp.status_code, detail=data.get("msg") or data.get("message") or "Registration failed.")
            user_obj = data.get("user") or {}
            uid = uuid.UUID(user_obj["id"])
            profile = await ensure_user_profile_and_workspace(db, uid, email, body.display_name)
            return TokenResponse(
                access_token=data.get("access_token", ""),
                refresh_token=data.get("refresh_token", ""),
                expires_in=int(data.get("expires_in", 3600)),
                user=await _serialize_user_bundle(db, profile),
            )

    existing = (await db.execute(select(LocalAuthUser).where(LocalAuthUser.email == email))).scalar_one_or_none()
    if existing:
        raise HTTPException(status_code=status.HTTP_409_CONFLICT, detail="An account with this email already exists.")

    uid = uuid.uuid4()
    pw_hash = hash_password(body.password)
    verify_tok = secrets.token_urlsafe(24)
    local_user = LocalAuthUser(
        id=uid,
        email=email,
        encrypted_password=pw_hash,
        email_verified=False,
        verification_token=verify_tok,
    )
    db.add(local_user)
    await _sync_pg_auth_user(db, uid, email, pw_hash)
    await db.flush()

    profile = await ensure_user_profile_and_workspace(db, uid, email, body.display_name)
    await record_audit(db, "user.register", "user", str(uid), user_id=uid, request=request)
    await db.commit()

    return TokenResponse(
        access_token=create_access_token(str(uid), email),
        refresh_token=create_refresh_token(str(uid), email),
        expires_in=settings.ACCESS_TOKEN_EXPIRE_MINUTES * 60,
        user=await _serialize_user_bundle(db, profile),
    )


@router.post("/login", response_model=TokenResponse)
async def login(body: LoginRequest, request: Request, db: AsyncSession = Depends(get_db)):
    settings = get_settings()
    email = body.email.strip().lower()

    if settings.APP_MODE == "supabase" and settings.SUPABASE_URL and settings.SUPABASE_ANON_KEY:
        async with httpx.AsyncClient(timeout=10.0) as client:
            resp = await client.post(
                f"{settings.SUPABASE_URL.rstrip('/')}/auth/v1/token?grant_type=password",
                headers={"apikey": settings.SUPABASE_ANON_KEY, "Content-Type": "application/json"},
                json={"email": email, "password": body.password},
            )
            data = resp.json()
            if resp.status_code >= 400:
                raise HTTPException(status_code=status.HTTP_401_UNAUTHORIZED, detail=data.get("error_description") or "Invalid email or password.")
            uid = uuid.UUID(data["user"]["id"])
            profile = await ensure_user_profile_and_workspace(db, uid, email)
            return TokenResponse(
                access_token=data["access_token"],
                refresh_token=data["refresh_token"],
                expires_in=int(data.get("expires_in", 3600)),
                user=await _serialize_user_bundle(db, profile),
            )

    user = (await db.execute(select(LocalAuthUser).where(LocalAuthUser.email == email))).scalar_one_or_none()
    if user is None or not verify_password(body.password, user.encrypted_password):
        raise HTTPException(status_code=status.HTTP_401_UNAUTHORIZED, detail="Invalid email or password.")

    profile = await ensure_user_profile_and_workspace(db, user.id, email)
    await record_audit(db, "user.login", "user", str(user.id), user_id=user.id, request=request)
    await db.commit()

    return TokenResponse(
        access_token=create_access_token(str(user.id), email),
        refresh_token=create_refresh_token(str(user.id), email),
        expires_in=settings.ACCESS_TOKEN_EXPIRE_MINUTES * 60,
        user=await _serialize_user_bundle(db, profile),
    )


@router.post("/refresh", response_model=TokenResponse)
async def refresh_token(body: RefreshRequest, db: AsyncSession = Depends(get_db)):
    settings = get_settings()
    if settings.APP_MODE == "supabase" and settings.SUPABASE_URL and settings.SUPABASE_ANON_KEY:
        async with httpx.AsyncClient(timeout=10.0) as client:
            resp = await client.post(
                f"{settings.SUPABASE_URL.rstrip('/')}/auth/v1/token?grant_type=refresh_token",
                headers={"apikey": settings.SUPABASE_ANON_KEY, "Content-Type": "application/json"},
                json={"refresh_token": body.refresh_token},
            )
            data = resp.json()
            if resp.status_code >= 400:
                raise HTTPException(status_code=status.HTTP_401_UNAUTHORIZED, detail="Invalid refresh token.")
            uid = uuid.UUID(data["user"]["id"])
            profile = await ensure_user_profile_and_workspace(db, uid, data["user"].get("email", ""))
            return TokenResponse(
                access_token=data["access_token"],
                refresh_token=data["refresh_token"],
                expires_in=int(data.get("expires_in", 3600)),
                user=await _serialize_user_bundle(db, profile),
            )

    claims = decode_jwt(body.refresh_token)
    if claims.get("type") != "refresh":
        raise HTTPException(status_code=status.HTTP_401_UNAUTHORIZED, detail="Invalid refresh token.")
    uid = uuid.UUID(claims["sub"])
    email = str(claims.get("email") or "")
    profile = await ensure_user_profile_and_workspace(db, uid, email)
    return TokenResponse(
        access_token=create_access_token(str(uid), email),
        refresh_token=create_refresh_token(str(uid), email),
        expires_in=settings.ACCESS_TOKEN_EXPIRE_MINUTES * 60,
        user=await _serialize_user_bundle(db, profile),
    )


@router.post("/logout")
async def logout(user: CurrentUser = Depends(get_current_user), db: AsyncSession = Depends(get_db)):
    await record_audit(db, "user.logout", "user", str(user.id), user_id=user.id)
    await db.commit()
    return {"ok": True}


@router.post("/forgot-password")
async def forgot_password(body: ForgotPasswordRequest, db: AsyncSession = Depends(get_db)):
    settings = get_settings()
    email = body.email.strip().lower()
    if settings.APP_MODE == "supabase" and settings.SUPABASE_URL and settings.SUPABASE_ANON_KEY:
        async with httpx.AsyncClient(timeout=10.0) as client:
            await client.post(
                f"{settings.SUPABASE_URL.rstrip('/')}/auth/v1/recover",
                headers={"apikey": settings.SUPABASE_ANON_KEY, "Content-Type": "application/json"},
                json={"email": email},
            )
        return {"ok": True, "message": "If an account exists, a recovery email was dispatched via Supabase Auth."}

    user = (await db.execute(select(LocalAuthUser).where(LocalAuthUser.email == email))).scalar_one_or_none()
    if user:
        token = secrets.token_urlsafe(24)
        user.recovery_token = token
        user.recovery_sent_at = datetime.now(timezone.utc)
        await db.commit()
        if settings.APP_ENV != "production":
            return {"ok": True, "message": "Recovery token generated (local dev mode).", "dev_recovery_token": token}
    return {"ok": True, "message": "If an account exists, recovery instructions have been issued."}


@router.post("/reset-password")
async def reset_password(body: ResetPasswordRequest, db: AsyncSession = Depends(get_db)):
    user = (
        await db.execute(select(LocalAuthUser).where(LocalAuthUser.recovery_token == body.token))
    ).scalar_one_or_none()
    if user is None or user.recovery_sent_at is None:
        raise HTTPException(status_code=status.HTTP_400_BAD_REQUEST, detail="Invalid or expired recovery token.")
    sent = user.recovery_sent_at
    if sent.tzinfo is None:
        sent = sent.replace(tzinfo=timezone.utc)
    if datetime.now(timezone.utc) - sent > timedelta(hours=2):
        raise HTTPException(status_code=status.HTTP_400_BAD_REQUEST, detail="Recovery token has expired.")
    user.encrypted_password = hash_password(body.new_password)
    user.recovery_token = None
    user.recovery_sent_at = None
    await db.commit()
    return {"ok": True, "message": "Password updated."}


@router.post("/verify-email")
async def verify_email(body: VerifyEmailRequest, db: AsyncSession = Depends(get_db)):
    user = (
        await db.execute(select(LocalAuthUser).where(LocalAuthUser.verification_token == body.token))
    ).scalar_one_or_none()
    if user is None:
        raise HTTPException(status_code=status.HTTP_400_BAD_REQUEST, detail="Invalid verification token.")
    user.email_verified = True
    user.verification_token = None
    await db.commit()
    return {"ok": True, "message": "Email verified."}


@router.get("/me")
async def get_me(user: CurrentUser = Depends(get_current_user), db: AsyncSession = Depends(get_db)):
    profile = await db.get(Profile, user.id)
    if profile is None:
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail="Profile not found.")
    return await _serialize_user_bundle(db, profile)
