"""Shared pytest fixtures for TripTale backend tests using an isolated Postgres test DB."""

import asyncio
import os
from collections.abc import AsyncIterator, Iterator
from pathlib import Path
from urllib.parse import urlparse, urlunparse

import asyncpg
import pytest
from httpx import ASGITransport, AsyncClient
from sqlalchemy import text

# Point Settings and SQLAlchemy engine to an isolated test database before importing app.
_base_db_url = os.environ.get(
    "DATABASE_URL",
    "postgresql+asyncpg://triptale:triptale_dev_password@localhost:5433/triptale",
)
_parsed = urlparse(_base_db_url)
_test_db_name = "triptale_test"
_test_db_url = urlunparse(_parsed._replace(path=f"/{_test_db_name}"))
os.environ["DATABASE_URL"] = _test_db_url
os.environ["APP_ENV"] = "test"

from app.core.config import get_settings  # noqa: E402

get_settings.cache_clear()

from app.core.database import Base, engine  # noqa: E402
from app.core.storage import LocalStorageBackend  # noqa: E402
from app.domains.auth import models as _auth_models  # noqa: E401, E402
from app.domains.auth.dependencies import get_auth_storage  # noqa: E402
from app.domains.media import models as _media_models  # noqa: F401, E402
from app.domains.media.dependencies import get_media_storage, get_place_geocoder  # noqa: E402
from app.domains.media.schemas import PlaceSearchResult, ReverseGeocodeResponse  # noqa: E402
from app.domains.timeline import models as _timeline_models  # noqa: F401, E402
from app.domains.trips import models as _trips_models  # noqa: F401, E402
from app.main import app  # noqa: E402

_ = (_auth_models, _media_models, _timeline_models, _trips_models)


async def _ensure_test_database() -> None:
    admin_url = urlunparse(_parsed._replace(scheme="postgresql", path="/postgres"))
    conn = await asyncpg.connect(admin_url)
    try:
        exists = await conn.fetchval(
            "SELECT 1 FROM pg_database WHERE datname = $1",
            _test_db_name,
        )
        if not exists:
            await conn.execute(f'CREATE DATABASE "{_test_db_name}"')
    finally:
        await conn.close()


@pytest.fixture(scope="session", autouse=True)
def _prepare_test_schema() -> Iterator[None]:
    """Ensure isolated test database exists and matches ORM schema for the test session."""

    async def _setup() -> None:
        await _ensure_test_database()
        async with engine.begin() as conn:
            await conn.run_sync(Base.metadata.drop_all)
            await conn.run_sync(Base.metadata.create_all)
        await engine.dispose()

    asyncio.run(_setup())
    yield
    asyncio.run(engine.dispose())


class _OfflineTestGeocoder:
    """Fast deterministic geocoder stub for offline pytest runs."""

    async def search(self, query: str) -> list[PlaceSearchResult]:
        return [
            PlaceSearchResult(
                display_name=f"{query}, Japan",
                name=query,
                latitude=35.0116,
                longitude=135.7681,
                category="place",
                country="Japan",
            )
        ]

    async def reverse(self, latitude: float, longitude: float) -> ReverseGeocodeResponse:
        return ReverseGeocodeResponse(
            place_name="Kyoto, Japan",
            display_name="Kyoto, Kyoto Prefecture, Japan",
            latitude=round(latitude, 7),
            longitude=round(longitude, 7),
        )


@pytest.fixture(autouse=True)
async def _isolate_test_state(tmp_path: Path) -> AsyncIterator[None]:
    """Reset table rows and isolate local storage per test function."""
    storage = LocalStorageBackend(tmp_path / "storage")
    geocoder = _OfflineTestGeocoder()
    app.dependency_overrides[get_auth_storage] = lambda: storage
    app.dependency_overrides[get_media_storage] = lambda: storage
    app.dependency_overrides[get_place_geocoder] = lambda: geocoder
    yield
    app.dependency_overrides.clear()

    table_names = [table.name for table in reversed(Base.metadata.sorted_tables)]
    if table_names:
        async with engine.begin() as conn:
            await conn.execute(
                text(f"TRUNCATE TABLE {', '.join(table_names)} RESTART IDENTITY CASCADE")
            )
    await engine.dispose()


@pytest.fixture
async def client() -> AsyncIterator[AsyncClient]:
    """Async HTTP test client bound to the FastAPI ASGI app."""
    transport = ASGITransport(app=app)
    async with AsyncClient(transport=transport, base_url="http://testserver") as async_client:
        yield async_client
