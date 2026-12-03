"""Authenticated WebSocket connection manager with optional Redis Pub/Sub bridge."""

from __future__ import annotations

import asyncio
import json
import logging
import uuid
from collections import defaultdict
from typing import Any

from fastapi import WebSocket

from app.core.config import get_settings

logger = logging.getLogger(__name__)


class WebSocketManager:
    def __init__(self) -> None:
        self._connections: dict[str, set[WebSocket]] = defaultdict(set)
        self._lock = asyncio.Lock()
        self._redis_task: asyncio.Task[None] | None = None

    async def connect(self, workspace_id: str, websocket: WebSocket) -> None:
        await websocket.accept()
        async with self._lock:
            self._connections[workspace_id].add(websocket)

    async def disconnect(self, workspace_id: str, websocket: WebSocket) -> None:
        async with self._lock:
            conns = self._connections.get(workspace_id)
            if conns:
                conns.discard(websocket)
                if not conns:
                    del self._connections[workspace_id]

    async def send_local(self, workspace_id: str, event: dict[str, Any]) -> None:
        async with self._lock:
            targets = list(self._connections.get(workspace_id, set()))
        if not targets:
            return
        payload = json.dumps(event, default=str)
        dead: list[WebSocket] = []
        for ws in targets:
            try:
                await ws.send_text(payload)
            except Exception:
                dead.append(ws)
        if dead:
            async with self._lock:
                for ws in dead:
                    self._connections.get(workspace_id, set()).discard(ws)

    async def publish(self, workspace_id: uuid.UUID | str, event_type: str, data: dict[str, Any]) -> None:
        ws_key = str(workspace_id)
        event = {"type": event_type, "workspace_id": ws_key, "data": data}
        await self.send_local(ws_key, event)

        # Also publish over Redis if available for multi-worker delivery
        settings = get_settings()
        try:
            import redis.asyncio as aioredis

            client = aioredis.from_url(settings.REDIS_URL, decode_responses=True)
            try:
                await client.publish(f"spliceform:ws:{ws_key}", json.dumps(event, default=str))
            finally:
                await client.aclose()
        except Exception:
            # Redis is optional when running single-process dev mode
            pass

    async def start_redis_listener(self) -> None:
        settings = get_settings()
        if settings.APP_ENV == "test":
            return

        async def _listen() -> None:
            try:
                import redis.asyncio as aioredis

                client = aioredis.from_url(settings.REDIS_URL, decode_responses=True)
                pubsub = client.pubsub()
                await pubsub.psubscribe("spliceform:ws:*")
                async for message in pubsub.listen():
                    if message.get("type") != "pmessage":
                        continue
                    channel = str(message.get("channel", ""))
                    ws_id = channel.split("spliceform:ws:", 1)[-1]
                    try:
                        event = json.loads(message["data"])
                        await self.send_local(ws_id, event)
                    except Exception:
                        continue
            except Exception as exc:
                logger.info("Redis WebSocket bridge inactive (%s); using in-process broadcast.", exc)

        self._redis_task = asyncio.create_task(_listen())

    async def stop_redis_listener(self) -> None:
        if self._redis_task:
            self._redis_task.cancel()
            try:
                await self._redis_task
            except asyncio.CancelledError:
                pass
            self._redis_task = None


ws_manager = WebSocketManager()


def publish_ws_sync(workspace_id: uuid.UUID | str, event_type: str, data: dict[str, Any]) -> None:
    """Synchronous helper for Celery worker processes to push WS updates via Redis."""
    settings = get_settings()
    ws_key = str(workspace_id)
    event = {"type": event_type, "workspace_id": ws_key, "data": data}
    try:
        import redis

        client = redis.from_url(settings.REDIS_URL, decode_responses=True)
        try:
            client.publish(f"spliceform:ws:{ws_key}", json.dumps(event, default=str))
        finally:
            client.close()
    except Exception:
        pass
