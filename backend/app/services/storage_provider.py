"""Storage provider abstraction supporting local filesystem and Supabase Storage."""

from __future__ import annotations

import shutil
from abc import ABC, abstractmethod
from pathlib import Path

from app.core.config import get_settings


class StorageProvider(ABC):
    name: str

    @abstractmethod
    def save_bytes(self, key: str, data: bytes, content_type: str = "application/octet-stream") -> str:
        """Persist bytes under key and return the canonical storage key."""

    @abstractmethod
    def save_file(self, key: str, src_path: Path, content_type: str = "application/octet-stream") -> str:
        """Persist a local file under key and return the canonical storage key."""

    @abstractmethod
    def resolve_local_path(self, key: str) -> Path:
        """Return a readable local path (downloading to temp cache if remote)."""

    @abstractmethod
    def delete(self, key: str) -> None:
        """Delete object if it exists."""

    @abstractmethod
    def exists(self, key: str) -> bool:
        """Check whether key exists."""

    @abstractmethod
    def size(self, key: str) -> int:
        """Return object byte size."""


class LocalStorageProvider(StorageProvider):
    name = "local"

    def __init__(self, root: Path | None = None) -> None:
        self.root = (root or get_settings().local_storage_dir).resolve()
        self.root.mkdir(parents=True, exist_ok=True)

    def _safe_path(self, key: str) -> Path:
        cleaned = key.lstrip("/\\").replace("\\", "/")
        target = (self.root / cleaned).resolve()
        if target != self.root and self.root not in target.parents:
            raise ValueError("Invalid storage key path traversal attempt.")
        return target

    def save_bytes(self, key: str, data: bytes, content_type: str = "application/octet-stream") -> str:
        target = self._safe_path(key)
        target.parent.mkdir(parents=True, exist_ok=True)
        tmp = target.with_suffix(target.suffix + ".tmp")
        tmp.write_bytes(data)
        tmp.replace(target)
        return key.lstrip("/\\").replace("\\", "/")

    def save_file(self, key: str, src_path: Path, content_type: str = "application/octet-stream") -> str:
        target = self._safe_path(key)
        target.parent.mkdir(parents=True, exist_ok=True)
        if src_path.resolve() != target:
            shutil.copyfile(src_path, target)
        return key.lstrip("/\\").replace("\\", "/")

    def resolve_local_path(self, key: str) -> Path:
        return self._safe_path(key)

    def delete(self, key: str) -> None:
        target = self._safe_path(key)
        if target.exists() and target.is_file():
            target.unlink()

    def exists(self, key: str) -> bool:
        target = self._safe_path(key)
        return target.exists() and target.is_file()

    def size(self, key: str) -> int:
        target = self._safe_path(key)
        return target.stat().st_size if target.exists() else 0


class SupabaseStorageProvider(StorageProvider):
    name = "supabase"

    def __init__(self) -> None:
        settings = get_settings()
        if not (settings.SUPABASE_URL and settings.SUPABASE_SERVICE_ROLE_KEY):
            raise RuntimeError("Supabase Storage requires SUPABASE_URL and SUPABASE_SERVICE_ROLE_KEY.")
        from supabase import create_client

        self.client = create_client(settings.SUPABASE_URL, settings.SUPABASE_SERVICE_ROLE_KEY)
        self.bucket = settings.SUPABASE_STORAGE_BUCKET
        self.cache = LocalStorageProvider(settings.local_storage_dir / "_supabase_cache")

    def save_bytes(self, key: str, data: bytes, content_type: str = "application/octet-stream") -> str:
        clean_key = key.lstrip("/\\").replace("\\", "/")
        self.client.storage.from_(self.bucket).upload(
            clean_key,
            data,
            file_options={"content-type": content_type, "upsert": "true"},
        )
        self.cache.save_bytes(clean_key, data, content_type)
        return clean_key

    def save_file(self, key: str, src_path: Path, content_type: str = "application/octet-stream") -> str:
        return self.save_bytes(key, src_path.read_bytes(), content_type)

    def resolve_local_path(self, key: str) -> Path:
        clean_key = key.lstrip("/\\").replace("\\", "/")
        local = self.cache.resolve_local_path(clean_key)
        if local.exists():
            return local
        data = self.client.storage.from_(self.bucket).download(clean_key)
        self.cache.save_bytes(clean_key, data)
        return local

    def delete(self, key: str) -> None:
        clean_key = key.lstrip("/\\").replace("\\", "/")
        try:
            self.client.storage.from_(self.bucket).remove([clean_key])
        finally:
            self.cache.delete(clean_key)

    def exists(self, key: str) -> bool:
        return self.cache.exists(key)

    def size(self, key: str) -> int:
        return self.cache.size(key)


def get_storage_provider() -> StorageProvider:
    settings = get_settings()
    if settings.STORAGE_PROVIDER == "supabase" and settings.SUPABASE_URL and settings.SUPABASE_SERVICE_ROLE_KEY:
        return SupabaseStorageProvider()
    return LocalStorageProvider()
