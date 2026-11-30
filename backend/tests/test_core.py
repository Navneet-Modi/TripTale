"""Core infrastructure tests: security, storage adapter, and job runner."""

from pathlib import Path
from uuid import uuid4

import pytest
from fastapi import BackgroundTasks

from app.core.config import Settings
from app.core.jobs import FastAPIJobRunner
from app.core.security import (
    create_access_token,
    create_refresh_token,
    decode_token,
    hash_password,
    verify_password,
)
from app.core.storage import LocalStorageBackend


def test_argon2_password_hash_and_verify() -> None:
    hashed = hash_password("nostalgic-sunset-2026!")
    assert hashed != "nostalgic-sunset-2026!"
    assert verify_password("nostalgic-sunset-2026!", hashed) is True
    assert verify_password("wrong-password", hashed) is False


def test_jwt_access_and_refresh_tokens_round_trip() -> None:
    user_id = uuid4()
    access = create_access_token(user_id, extra_claims={"email": "traveler@triptale.app"})
    refresh = create_refresh_token(user_id, jti="token-jti-123")

    decoded_access = decode_token(access)
    decoded_refresh = decode_token(refresh)

    assert decoded_access["sub"] == str(user_id)
    assert decoded_access["type"] == "access"
    assert decoded_access["email"] == "traveler@triptale.app"

    assert decoded_refresh["sub"] == str(user_id)
    assert decoded_refresh["type"] == "refresh"
    assert decoded_refresh["jti"] == "token-jti-123"


@pytest.mark.asyncio
async def test_local_storage_backend_round_trip_and_traversal_guard(tmp_path: Path) -> None:
    storage = LocalStorageBackend(tmp_path)
    key = "trips/demo/sample.txt"
    payload = b"TripTale test photo bytes"

    saved_key = await storage.save_bytes(key, payload, content_type="text/plain")
    assert saved_key == key
    assert await storage.exists(key) is True
    assert await storage.read_bytes(key) == payload

    chunks = [chunk async for chunk in storage.open_stream(key, chunk_size=8)]
    assert b"".join(chunks) == payload

    await storage.delete(key)
    assert await storage.exists(key) is False

    with pytest.raises(ValueError, match="outside root"):
        await storage.read_bytes("../../etc/passwd")


@pytest.mark.asyncio
async def test_fastapi_job_runner_enqueues_tasks() -> None:
    tasks = BackgroundTasks()
    runner = FastAPIJobRunner(tasks)
    executed: list[str] = []

    def record(value: str) -> None:
        executed.append(value)

    runner.enqueue(record, "processed")
    await tasks()
    assert executed == ["processed"]


def test_settings_normalizes_database_url_and_cors_origins() -> None:
    s1 = Settings(
        _env_file=None,
        database_url="postgres://user:pass@db.example.com:5432/triptale",
        cors_origins="https://triptale.vercel.app/, https://preview.triptale.app",
    )
    assert s1.database_url == "postgresql+asyncpg://user:pass@db.example.com:5432/triptale"
    assert s1.cors_origins == ["https://triptale.vercel.app", "https://preview.triptale.app"]

    s2 = Settings(
        _env_file=None,
        database_url="postgresql://user:pass@localhost:5432/triptale",
        cors_origins='["https://triptale.vercel.app"]',
    )
    assert s2.database_url == "postgresql+asyncpg://user:pass@localhost:5432/triptale"
    assert s2.cors_origins == ["https://triptale.vercel.app"]
