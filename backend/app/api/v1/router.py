"""API v1 router and authenticated WebSocket endpoint."""

from __future__ import annotations

import uuid

from fastapi import APIRouter, Depends, Query, WebSocket, WebSocketDisconnect, status
from sqlalchemy.ext.asyncio import AsyncSession

from app.core.rate_limit import rate_limit_dependency
from app.core.security import decode_jwt
from app.database.connection import get_db, get_session_factory
from app.models.users import WorkspaceMember
from app.modules.ai.router import router as ai_router
from app.modules.analytics.router import router as analytics_router
from app.modules.auth.router import router as auth_router
from app.modules.captions.router import router as captions_router
from app.modules.clips.router import router as clips_router
from app.modules.editing.router import router as editing_router
from app.modules.exports.router import router as exports_router
from app.modules.imports.router import router as imports_router
from app.modules.integrations.router import router as integrations_router
from app.modules.live.router import router as live_router
from app.modules.media.router import router as media_router
from app.modules.notifications.router import router as notifications_router
from app.modules.projects.router import router as projects_router
from app.modules.publishing.router import router as publishing_router
from app.modules.reframing.router import router as reframing_router
from app.modules.storage.router import router as storage_router
from app.modules.transcription.router import router as transcription_router
from app.modules.users.router import router as users_router
from app.modules.workspaces.router import router as workspaces_router
from app.websocket.manager import ws_manager
from sqlalchemy import select

api_router = APIRouter(prefix="/api/v1", dependencies=[Depends(rate_limit_dependency)])

for sub_router in (
    auth_router,
    users_router,
    workspaces_router,
    projects_router,
    media_router,
    imports_router,
    transcription_router,
    ai_router,
    clips_router,
    captions_router,
    reframing_router,
    editing_router,
    live_router,
    exports_router,
    publishing_router,
    integrations_router,
    analytics_router,
    storage_router,
    notifications_router,
):
    api_router.include_router(sub_router)


@api_router.websocket("/ws")
async def workspace_websocket(
    websocket: WebSocket,
    token: str = Query(...),
    workspace_id: uuid.UUID = Query(...),
):
    try:
        claims = decode_jwt(token)
        user_id = uuid.UUID(str(claims["sub"]))
    except Exception:
        await websocket.close(code=status.WS_1008_POLICY_VIOLATION)
        return

    factory = get_session_factory()
    async with factory() as db:
        member = (
            await db.execute(
                select(WorkspaceMember).where(
                    WorkspaceMember.workspace_id == workspace_id,
                    WorkspaceMember.user_id == user_id,
                )
            )
        ).scalar_one_or_none()
        if member is None:
            await websocket.close(code=status.WS_1008_POLICY_VIOLATION)
            return

    ws_key = str(workspace_id)
    await ws_manager.connect(ws_key, websocket)
    await websocket.send_json({"type": "connected", "workspace_id": ws_key})
    try:
        while True:
            msg = await websocket.receive_text()
            if msg == "ping":
                await websocket.send_json({"type": "pong"})
    except WebSocketDisconnect:
        await ws_manager.disconnect(ws_key, websocket)
    except Exception:
        await ws_manager.disconnect(ws_key, websocket)
