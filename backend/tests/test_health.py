"""Health and OpenAPI contract tests for Phase 0."""

import pytest
from httpx import AsyncClient


@pytest.mark.asyncio
async def test_root_health_returns_ok(client: AsyncClient) -> None:
    response = await client.get("/health")
    assert response.status_code == 200
    payload = response.json()
    assert payload["status"] == "ok"
    assert payload["database"] == "connected"
    assert payload["app_name"] == "TripTale"
    assert set(payload["domains"]) == {
        "auth",
        "trips",
        "media",
        "timeline",
        "highlights",
        "sharing",
    }


@pytest.mark.asyncio
async def test_api_v1_health_returns_ok(client: AsyncClient) -> None:
    response = await client.get("/api/v1/health")
    assert response.status_code == 200
    payload = response.json()
    assert payload["status"] == "ok"
    assert payload["database"] == "connected"


@pytest.mark.asyncio
async def test_openapi_schema_exposes_health_contract(client: AsyncClient) -> None:
    response = await client.get("/openapi.json")
    assert response.status_code == 200
    schema = response.json()
    assert "/health" in schema["paths"]
    assert "/api/v1/health" in schema["paths"]
    assert "HealthResponse" in schema["components"]["schemas"]
