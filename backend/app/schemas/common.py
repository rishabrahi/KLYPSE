"""Shared Pydantic schemas."""

from __future__ import annotations

import uuid
from datetime import datetime
from typing import Any, Literal

from pydantic import BaseModel, ConfigDict, EmailStr, Field


class ORMBase(BaseModel):
    model_config = ConfigDict(from_attributes=True)


class RegisterRequest(BaseModel):
    email: EmailStr
    password: str = Field(min_length=8, max_length=128)
    display_name: str = Field(min_length=2, max_length=80)


class LoginRequest(BaseModel):
    email: EmailStr
    password: str = Field(min_length=1, max_length=128)


class RefreshRequest(BaseModel):
    refresh_token: str


class ForgotPasswordRequest(BaseModel):
    email: EmailStr


class ResetPasswordRequest(BaseModel):
    token: str
    new_password: str = Field(min_length=8, max_length=128)


class VerifyEmailRequest(BaseModel):
    token: str


class TokenResponse(BaseModel):
    access_token: str
    refresh_token: str
    token_type: str = "bearer"
    expires_in: int
    user: dict[str, Any]


class ProfileUpdateRequest(BaseModel):
    display_name: str | None = Field(default=None, min_length=2, max_length=80)
    email: EmailStr | None = None
    active_workspace_id: uuid.UUID | None = None


class PreferencesUpdateRequest(BaseModel):
    theme: Literal["dark", "light", "system"] | None = None
    reducedMotion: bool | None = None
    notifyProjects: bool | None = None
    notifyPublishing: bool | None = None
    language: str | None = None
    ratio: str | None = None
    remember: bool | None = None
    speechModel: str | None = None
    speechLanguage: str | None = None
    provider: dict[str, Any] | None = None


class WorkspaceCreateRequest(BaseModel):
    name: str = Field(min_length=2, max_length=100)
    avatar: str = Field(default="", max_length=3)
    color: str = Field(default="#dcf66b", pattern=r"^#[\da-fA-F]{6}$")
    language: str = "English"
    caption_style: str = "Dynamic"
    aspect_ratio: str = "9:16"
    clip_duration: int = Field(default=30, ge=5, le=180)
    ai_preference: str = "Balanced"
    publishing_preference: str = "Manual review"


class WorkspaceUpdateRequest(BaseModel):
    name: str | None = Field(default=None, min_length=2, max_length=100)
    avatar: str | None = Field(default=None, max_length=3)
    color: str | None = Field(default=None, pattern=r"^#[\da-fA-F]{6}$")
    language: str | None = None
    caption_style: str | None = None
    aspect_ratio: str | None = None
    clip_duration: int | None = Field(default=None, ge=5, le=180)
    ai_preference: str | None = None
    publishing_preference: str | None = None


class MemberInviteRequest(BaseModel):
    email: EmailStr
    role: Literal["admin", "editor", "viewer"] = "editor"


class MemberRoleUpdateRequest(BaseModel):
    role: Literal["admin", "editor", "viewer"]
