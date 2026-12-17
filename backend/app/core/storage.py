"""Pluggable storage backend interface with local filesystem and S3 implementations."""

import asyncio
from abc import ABC, abstractmethod
from collections.abc import AsyncIterator
from pathlib import Path
from typing import Any

import boto3
from botocore.config import Config
from botocore.exceptions import ClientError

from app.core.config import Settings, get_settings


class StorageBackend(ABC):
    """Abstract binary object storage contract."""

    @abstractmethod
    async def save_bytes(self, key: str, data: bytes, content_type: str | None = None) -> str:
        """Persist bytes under the given storage key and return the canonical key."""

    @abstractmethod
    async def read_bytes(self, key: str) -> bytes:
        """Read entire object bytes for the given key."""

    @abstractmethod
    def open_stream(self, key: str, chunk_size: int = 65536) -> AsyncIterator[bytes]:
        """Yield object chunks asynchronously for memory-safe streaming."""

    @abstractmethod
    async def delete(self, key: str) -> None:
        """Delete an object by key if it exists."""

    @abstractmethod
    async def exists(self, key: str) -> bool:
        """Return True if an object exists for the given key."""


class LocalStorageBackend(StorageBackend):
    """Local filesystem storage implementation for development and tests."""

    def __init__(self, root_dir: str | Path) -> None:
        self.root_dir = Path(root_dir).resolve()
        self.root_dir.mkdir(parents=True, exist_ok=True)

    def _resolve_path(self, key: str) -> Path:
        clean_key = key.lstrip("/")
        candidate = (self.root_dir / clean_key).resolve()
        if candidate != self.root_dir and self.root_dir not in candidate.parents:
            raise ValueError(f"Invalid storage key outside root: {key}")
        return candidate

    async def save_bytes(self, key: str, data: bytes, content_type: str | None = None) -> str:
        del content_type
        target = self._resolve_path(key)
        target.parent.mkdir(parents=True, exist_ok=True)
        await asyncio.to_thread(target.write_bytes, data)
        return key.lstrip("/")

    async def read_bytes(self, key: str) -> bytes:
        target = self._resolve_path(key)
        return await asyncio.to_thread(target.read_bytes)

    async def open_stream(self, key: str, chunk_size: int = 65536) -> AsyncIterator[bytes]:
        target = self._resolve_path(key)
        with target.open("rb") as fh:
            while True:
                chunk = await asyncio.to_thread(fh.read, chunk_size)
                if not chunk:
                    break
                yield chunk

    async def delete(self, key: str) -> None:
        target = self._resolve_path(key)
        await asyncio.to_thread(target.unlink, missing_ok=True)

    async def exists(self, key: str) -> bool:
        target = self._resolve_path(key)
        return await asyncio.to_thread(target.exists)


class S3StorageBackend(StorageBackend):
    """S3-compatible object storage adapter (AWS S3, Cloudflare R2, MinIO)."""

    def __init__(
        self,
        bucket_name: str,
        endpoint_url: str | None = None,
        access_key_id: str | None = None,
        secret_access_key: str | None = None,
        region_name: str = "auto",
    ) -> None:
        if not bucket_name:
            raise ValueError("S3_BUCKET_NAME must be configured for S3StorageBackend")
        self.bucket_name = bucket_name
        # Disable default CRC32 trailers so B2/R2/MinIO S3 PUTs stay compatible.
        s3_config = Config(
            request_checksum_calculation="when_required",
            response_checksum_validation="when_required",
        )
        client_kwargs: dict[str, Any] = {"region_name": region_name, "config": s3_config}
        if endpoint_url:
            client_kwargs["endpoint_url"] = endpoint_url
        if access_key_id and secret_access_key:
            client_kwargs["aws_access_key_id"] = access_key_id
            client_kwargs["aws_secret_access_key"] = secret_access_key
        self._client = boto3.client("s3", **client_kwargs)

    async def save_bytes(self, key: str, data: bytes, content_type: str | None = None) -> str:
        clean_key = key.lstrip("/")
        extra: dict[str, Any] = {}
        if content_type:
            extra["ContentType"] = content_type
        await asyncio.to_thread(
            self._client.put_object,
            Bucket=self.bucket_name,
            Key=clean_key,
            Body=data,
            **extra,
        )
        return clean_key

    async def read_bytes(self, key: str) -> bytes:
        clean_key = key.lstrip("/")
        response = await asyncio.to_thread(
            self._client.get_object,
            Bucket=self.bucket_name,
            Key=clean_key,
        )
        body = response["Body"]
        return await asyncio.to_thread(body.read)

    async def open_stream(self, key: str, chunk_size: int = 65536) -> AsyncIterator[bytes]:
        clean_key = key.lstrip("/")
        response = await asyncio.to_thread(
            self._client.get_object,
            Bucket=self.bucket_name,
            Key=clean_key,
        )
        body = response["Body"]
        while True:
            chunk = await asyncio.to_thread(body.read, chunk_size)
            if not chunk:
                break
            yield chunk

    async def delete(self, key: str) -> None:
        clean_key = key.lstrip("/")
        await asyncio.to_thread(
            self._client.delete_object,
            Bucket=self.bucket_name,
            Key=clean_key,
        )

    async def exists(self, key: str) -> bool:
        clean_key = key.lstrip("/")
        try:
            await asyncio.to_thread(
                self._client.head_object,
                Bucket=self.bucket_name,
                Key=clean_key,
            )
            return True
        except ClientError:
            return False


def get_storage_backend(settings: Settings | None = None) -> StorageBackend:
    """Construct the configured StorageBackend instance."""
    cfg = settings or get_settings()
    if cfg.storage_backend == "s3":
        return S3StorageBackend(
            bucket_name=cfg.s3_bucket_name,
            endpoint_url=cfg.s3_endpoint_url or None,
            access_key_id=cfg.s3_access_key_id or None,
            secret_access_key=cfg.s3_secret_access_key or None,
            region_name=cfg.s3_region,
        )
    return LocalStorageBackend(cfg.storage_local_dir)
