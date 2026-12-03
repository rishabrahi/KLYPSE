"""Pytest fixtures for isolated async FastAPI + SQLAlchemy testing."""

from __future__ import annotations

import os
import sys
from pathlib import Path

import pytest
import pytest_asyncio
from httpx import ASGITransport, AsyncClient

BACKEND_DIR = Path(__file__).resolve().parents[1]
if str(BACKEND_DIR) not in sys.path:
    sys.path.insert(0, str(BACKEND_DIR))


@pytest_asyncio.fixture()
async def test_app(tmp_path: Path):
    db_file = tmp_path / "test_spliceform.db"
    storage_dir = tmp_path / "storage"
    storage_dir.mkdir(parents=True, exist_ok=True)

    os.environ["APP_ENV"] = "test"
    os.environ["APP_MODE"] = "local"
    os.environ["DATABASE_URL"] = f"sqlite+aiosqlite:///{db_file.as_posix()}"
    os.environ["LOCAL_STORAGE_PATH"] = str(storage_dir)
    os.environ["JWT_SECRET"] = "test-secret-key-at-least-32-chars-long-1234"
    os.environ["CELERY_ALWAYS_EAGER"] = "true"
    os.environ["OLLAMA_BASE_URL"] = "http://127.0.0.1:59999"  # guaranteed unreachable unless mocked

    from app.core.config import get_settings
    from app.database.connection import close_db, init_db

    get_settings.cache_clear()
    await close_db()
    await init_db()

    from app.main import create_app

    app = create_app()
    yield app

    await close_db()
    get_settings.cache_clear()


@pytest_asyncio.fixture()
async def client(test_app):
    transport = ASGITransport(app=test_app)
    async with AsyncClient(transport=transport, base_url="http://testserver") as ac:
        yield ac
