"""User, local auth, and workspace ORM models."""

from __future__ import annotations

import uuid
from datetime import datetime
from typing import Any

from sqlalchemy import BigInteger, Boolean, DateTime, ForeignKey, Integer, String, Text, UniqueConstraint, Uuid
from sqlalchemy.orm import Mapped, mapped_column

from app.database.base import Base, JSONType, TimestampMixin, UUIDPrimaryKeyMixin, utc_now


class LocalAuthUser(Base, UUIDPrimaryKeyMixin, TimestampMixin):
    """Used in Mode B (local auth) for SQLite/local tests; on PostgreSQL auth.users is also synced."""

    __tablename__ = "local_auth_users"

    email: Mapped[str] = mapped_column(String(320), unique=True, nullable=False, index=True)
    encrypted_password: Mapped[str] = mapped_column(Text, nullable=False)
    email_verified: Mapped[bool] = mapped_column(Boolean, default=False, nullable=False)
    verification_token: Mapped[str | None] = mapped_column(String(128), nullable=True)
    recovery_token: Mapped[str | None] = mapped_column(String(128), nullable=True)
    recovery_sent_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True), nullable=True)


class Profile(Base, TimestampMixin):
    __tablename__ = "profiles"

    id: Mapped[uuid.UUID] = mapped_column(Uuid(as_uuid=True), primary_key=True, default=uuid.uuid4)
    email: Mapped[str] = mapped_column(String(320), default="", nullable=False)
    display_name: Mapped[str] = mapped_column(String(120), default="Creator", nullable=False)
    avatar_url: Mapped[str | None] = mapped_column(Text, nullable=True)
    active_workspace_id: Mapped[uuid.UUID | None] = mapped_column(Uuid(as_uuid=True), nullable=True)
    preferences: Mapped[dict[str, Any]] = mapped_column(JSONType, default=dict, nullable=False)
    storage_quota_bytes: Mapped[int] = mapped_column(BigInteger, default=5368709120, nullable=False)


class Workspace(Base, UUIDPrimaryKeyMixin, TimestampMixin):
    __tablename__ = "workspaces"

    owner_id: Mapped[uuid.UUID] = mapped_column(
        Uuid(as_uuid=True), ForeignKey("profiles.id", ondelete="CASCADE"), nullable=False, index=True
    )
    name: Mapped[str] = mapped_column(String(100), nullable=False)
    avatar: Mapped[str] = mapped_column(String(8), default="S", nullable=False)
    color: Mapped[str] = mapped_column(String(16), default="#dcf66b", nullable=False)
    language: Mapped[str] = mapped_column(String(50), default="English", nullable=False)
    caption_style: Mapped[str] = mapped_column(String(50), default="Dynamic", nullable=False)
    aspect_ratio: Mapped[str] = mapped_column(String(16), default="9:16", nullable=False)
    clip_duration: Mapped[int] = mapped_column(Integer, default=30, nullable=False)
    ai_preference: Mapped[str] = mapped_column(String(50), default="Balanced", nullable=False)
    publishing_preference: Mapped[str] = mapped_column(String(50), default="Manual review", nullable=False)
    storage_quota_bytes: Mapped[int] = mapped_column(BigInteger, default=5368709120, nullable=False)


class WorkspaceMember(Base, UUIDPrimaryKeyMixin, TimestampMixin):
    __tablename__ = "workspace_members"
    __table_args__ = (UniqueConstraint("workspace_id", "user_id", name="uq_workspace_member"),)

    workspace_id: Mapped[uuid.UUID] = mapped_column(
        Uuid(as_uuid=True), ForeignKey("workspaces.id", ondelete="CASCADE"), nullable=False, index=True
    )
    user_id: Mapped[uuid.UUID] = mapped_column(
        Uuid(as_uuid=True), ForeignKey("profiles.id", ondelete="CASCADE"), nullable=False, index=True
    )
    role: Mapped[str] = mapped_column(String(20), default="editor", nullable=False)
    invited_by: Mapped[uuid.UUID | None] = mapped_column(
        Uuid(as_uuid=True), ForeignKey("profiles.id", ondelete="SET NULL"), nullable=True
    )
