"""AI provider configuration, Ollama local model inspection, and usage tracking."""

from __future__ import annotations

import uuid

from fastapi import APIRouter, Depends, Query
from pydantic import BaseModel, Field
from sqlalchemy import desc, select
from sqlalchemy.ext.asyncio import AsyncSession

from app.core.config import get_settings
from app.core.dependencies import CurrentUser, get_current_user, require_workspace_member
from app.database.connection import get_db
from app.models.system import AIUsageRecord
from app.models.users import Profile
from app.services.llm_service import check_ollama_status, test_provider_connection

router = APIRouter(prefix="/ai", tags=["AI"])


class ProviderTestRequest(BaseModel):
    provider: str = "Ollama"
    model: str = "llama3.2"
    base_url: str = ""
    api_key: str = ""


class AISettingsUpdateRequest(BaseModel):
    provider: str = "Ollama"
    model: str = Field(min_length=1, max_length=120)
    base_url: str = ""


@router.get("/providers")
async def list_providers(user: CurrentUser = Depends(get_current_user)):
    settings = get_settings()
    ollama_info = await check_ollama_status(settings.OLLAMA_BASE_URL)
    return {
        "default_provider": "Ollama",
        "ollama": ollama_info,
        "providers": [
            {
                "name": "Ollama",
                "type": "local_free",
                "base_url": settings.OLLAMA_BASE_URL,
                "models": ollama_info["models"] or ["llama3.2", "qwen2.5:3b", "mistral"],
                "available": ollama_info["available"],
            },
            {
                "name": "Custom OpenAI-compatible",
                "type": "custom_endpoint",
                "base_url": "",
                "models": [],
                "available": True,
            },
        ],
    }


@router.get("/ollama/models")
async def ollama_models(
    base_url: str | None = Query(default=None),
    user: CurrentUser = Depends(get_current_user),
):
    return await check_ollama_status(base_url)


@router.post("/providers/test")
async def test_provider(body: ProviderTestRequest, user: CurrentUser = Depends(get_current_user)):
    return await test_provider_connection(body.provider, body.model, body.base_url, body.api_key)


@router.put("/settings")
async def save_ai_settings(
    body: AISettingsUpdateRequest,
    user: CurrentUser = Depends(get_current_user),
    db: AsyncSession = Depends(get_db),
):
    prof = await db.get(Profile, user.id)
    if prof:
        prefs = dict(prof.preferences or {})
        prefs["provider"] = {
            "provider": body.provider,
            "model": body.model,
            "baseUrl": body.base_url,
        }
        prof.preferences = prefs
        await db.commit()
    return {"saved": True, "provider": {"provider": body.provider, "model": body.model, "baseUrl": body.base_url}}


@router.get("/usage")
async def get_ai_usage(
    workspace_id: uuid.UUID | None = None,
    user: CurrentUser = Depends(get_current_user),
    db: AsyncSession = Depends(get_db),
):
    if workspace_id is None:
        prof = await db.get(Profile, user.id)
        workspace_id = prof.active_workspace_id if prof else None
    if workspace_id is None:
        return {"records": [], "total_requests": 0}

    await require_workspace_member(db, workspace_id, user.id)
    rows = (
        await db.execute(
            select(AIUsageRecord)
            .where(AIUsageRecord.workspace_id == workspace_id)
            .order_by(desc(AIUsageRecord.created_at))
            .limit(100)
        )
    ).scalars().all()

    return {
        "total_requests": len(rows),
        "records": [
            {
                "id": str(r.id),
                "project_id": str(r.project_id) if r.project_id else None,
                "provider": r.provider,
                "model": r.model,
                "operation": r.operation,
                "prompt_tokens": r.prompt_tokens,
                "completion_tokens": r.completion_tokens,
                "duration_ms": r.duration_ms,
                "status": r.status,
                "error_message": r.error_message,
                "created_at": r.created_at.isoformat(),
            }
            for r in rows
        ],
    }
