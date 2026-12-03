"""Core configuration loaded from environment variables."""

from __future__ import annotations

from functools import lru_cache
from pathlib import Path
from typing import Literal

from pydantic import Field
from pydantic_settings import BaseSettings, SettingsConfigDict


BACKEND_ROOT = Path(__file__).resolve().parents[2]
REPO_ROOT = BACKEND_ROOT.parent


class Settings(BaseSettings):
    model_config = SettingsConfigDict(
        env_file=str(BACKEND_ROOT / ".env"),
        env_file_encoding="utf-8",
        extra="ignore",
    )

    APP_NAME: str = "Spliceform Studio API"
    APP_ENV: Literal["development", "test", "production"] = "development"
    APP_MODE: Literal["local", "supabase"] = "local"

    # Supabase (Mode A)
    SUPABASE_URL: str = ""
    SUPABASE_ANON_KEY: str = ""
    SUPABASE_SERVICE_ROLE_KEY: str = ""
    SUPABASE_JWT_SECRET: str = ""

    # Database
    DATABASE_URL: str = f"sqlite+aiosqlite:///{(BACKEND_ROOT / 'spliceform_local.db').as_posix()}"

    # Security
    JWT_SECRET: str = "dev-only-change-this-secret-key-min-32-characters"
    JWT_ALGORITHM: str = "HS256"
    ACCESS_TOKEN_EXPIRE_MINUTES: int = 60
    REFRESH_TOKEN_EXPIRE_DAYS: int = 14
    TOKEN_ENCRYPTION_KEY: str = ""

    # Redis & Celery
    REDIS_URL: str = "redis://localhost:6379/0"
    CELERY_ALWAYS_EAGER: bool = True

    # AI & Speech
    OLLAMA_BASE_URL: str = "http://localhost:11434"
    OLLAMA_MODEL: str = "llama3.2"
    WHISPER_MODEL: str = "base"
    WHISPER_DEVICE: str = "cpu"
    WHISPER_COMPUTE_TYPE: str = "int8"

    # Storage
    STORAGE_PROVIDER: Literal["local", "supabase"] = "local"
    LOCAL_STORAGE_PATH: str = str(BACKEND_ROOT / "storage_data")
    SUPABASE_STORAGE_BUCKET: str = "spliceform-media"
    MAX_UPLOAD_MB: int = 350
    WORKSPACE_QUOTA_MB: int = 5120
    EXPORT_RETENTION_DAYS: int = 14

    # URLs & CORS
    FRONTEND_URL: str = "http://localhost:3000"
    BACKEND_URL: str = "http://localhost:8000"
    CORS_ORIGINS: str = "http://localhost:3000,http://127.0.0.1:3000"

    # Optional Social OAuth Credentials
    YOUTUBE_CLIENT_ID: str = ""
    YOUTUBE_CLIENT_SECRET: str = ""
    INSTAGRAM_CLIENT_ID: str = ""
    INSTAGRAM_CLIENT_SECRET: str = ""
    TIKTOK_CLIENT_KEY: str = ""
    TIKTOK_CLIENT_SECRET: str = ""

    # Sample media location
    SAMPLE_MEDIA_PATH: str = str(REPO_ROOT / "spliceform" / "public" / "media")

    @property
    def cors_origin_list(self) -> list[str]:
        return [origin.strip() for origin in self.CORS_ORIGINS.split(",") if origin.strip()]

    @property
    def max_upload_bytes(self) -> int:
        return self.MAX_UPLOAD_MB * 1024 * 1024

    @property
    def workspace_quota_bytes(self) -> int:
        return self.WORKSPACE_QUOTA_MB * 1024 * 1024

    @property
    def local_storage_dir(self) -> Path:
        path = Path(self.LOCAL_STORAGE_PATH)
        if not path.is_absolute():
            path = (BACKEND_ROOT / path).resolve()
        path.mkdir(parents=True, exist_ok=True)
        return path

    @property
    def supabase_enabled(self) -> bool:
        return bool(self.SUPABASE_URL and (self.SUPABASE_JWT_SECRET or self.SUPABASE_ANON_KEY))

    @property
    def is_postgres(self) -> bool:
        return self.DATABASE_URL.startswith("postgresql")


@lru_cache
def get_settings() -> Settings:
    return Settings()
