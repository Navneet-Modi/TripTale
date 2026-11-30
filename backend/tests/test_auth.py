"""Phase 1 tests for authentication, JWT rotation, and user profiles."""

import io

import pytest
from httpx import AsyncClient
from PIL import Image


def _make_sample_png_bytes() -> bytes:
    img = Image.new("RGB", (64, 64), color=(194, 89, 63))
    buf = io.BytesIO()
    img.save(buf, format="PNG")
    return buf.getvalue()


@pytest.mark.asyncio
async def test_register_login_refresh_rotation_and_logout(client: AsyncClient) -> None:
    register_resp = await client.post(
        "/api/v1/auth/register",
        json={
            "email": "Aarav@TripTale.app",
            "password": "strong-password-123",
            "display_name": "Aarav Mehta",
        },
    )
    assert register_resp.status_code == 201
    reg_data = register_resp.json()
    assert reg_data["user"]["email"] == "aarav@triptale.app"
    assert reg_data["user"]["display_name"] == "Aarav Mehta"
    access_token = reg_data["tokens"]["access_token"]
    refresh_token = reg_data["tokens"]["refresh_token"]

    # Duplicate email returns 409 conflict.
    dup_resp = await client.post(
        "/api/v1/auth/register",
        json={
            "email": "aarav@triptale.app",
            "password": "strong-password-123",
            "display_name": "Duplicate",
        },
    )
    assert dup_resp.status_code == 409

    # Protected /me endpoint works with Bearer access token.
    me_resp = await client.get(
        "/api/v1/auth/me",
        headers={"Authorization": f"Bearer {access_token}"},
    )
    assert me_resp.status_code == 200
    assert me_resp.json()["email"] == "aarav@triptale.app"

    # Wrong password returns 401.
    bad_login = await client.post(
        "/api/v1/auth/login",
        json={"email": "aarav@triptale.app", "password": "wrong-password"},
    )
    assert bad_login.status_code == 401

    # Valid login succeeds.
    login_resp = await client.post(
        "/api/v1/auth/login",
        json={"email": "aarav@triptale.app", "password": "strong-password-123"},
    )
    assert login_resp.status_code == 200
    login_refresh = login_resp.json()["tokens"]["refresh_token"]

    # Refresh rotates token and invalidates the previous token.
    refresh_resp = await client.post(
        "/api/v1/auth/refresh",
        json={"refresh_token": refresh_token},
    )
    assert refresh_resp.status_code == 200
    rotated_refresh = refresh_resp.json()["tokens"]["refresh_token"]
    assert rotated_refresh != refresh_token

    # Replaying an already-rotated refresh token fails with 401 and revokes active tokens.
    replay_resp = await client.post(
        "/api/v1/auth/refresh",
        json={"refresh_token": refresh_token},
    )
    assert replay_resp.status_code == 401

    revoked_resp = await client.post(
        "/api/v1/auth/refresh",
        json={"refresh_token": rotated_refresh},
    )
    assert revoked_resp.status_code == 401

    # Logout revokes an active refresh token cleanly.
    logout_resp = await client.post(
        "/api/v1/auth/logout",
        json={"refresh_token": login_refresh},
    )
    assert logout_resp.status_code == 204
    after_logout = await client.post(
        "/api/v1/auth/refresh",
        json={"refresh_token": login_refresh},
    )
    assert after_logout.status_code == 401


@pytest.mark.asyncio
async def test_profile_update_and_avatar_upload(client: AsyncClient) -> None:
    reg = await client.post(
        "/api/v1/auth/register",
        json={
            "email": "maya@triptale.app",
            "password": "password1234",
            "display_name": "Maya",
        },
    )
    token = reg.json()["tokens"]["access_token"]
    headers = {"Authorization": f"Bearer {token}"}

    patch_resp = await client.patch(
        "/api/v1/auth/me",
        headers=headers,
        json={"display_name": "Maya Lin", "avatar_url": "https://cdn.example.com/maya.jpg"},
    )
    assert patch_resp.status_code == 200
    assert patch_resp.json()["display_name"] == "Maya Lin"
    assert patch_resp.json()["avatar_url"] == "https://cdn.example.com/maya.jpg"

    # Upload an avatar image and verify WebP conversion + retrieval.
    avatar_resp = await client.post(
        "/api/v1/auth/me/avatar",
        headers=headers,
        files={"file": ("portrait.png", _make_sample_png_bytes(), "image/png")},
    )
    assert avatar_resp.status_code == 200
    avatar_url = avatar_resp.json()["avatar_url"]
    assert avatar_url.startswith("/api/v1/auth/avatars/")

    fetch_avatar = await client.get(avatar_url)
    assert fetch_avatar.status_code == 200
    assert fetch_avatar.headers["content-type"] == "image/webp"
    assert len(fetch_avatar.content) > 0

    # Invalid file bytes rejected cleanly.
    bad_avatar = await client.post(
        "/api/v1/auth/me/avatar",
        headers=headers,
        files={"file": ("not-an-image.txt", b"hello world", "text/plain")},
    )
    assert bad_avatar.status_code == 422
