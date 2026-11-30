"""Phase 1 tests for Trips CRUD, RBAC roles, and Invite link flows."""

import uuid

import pytest
from httpx import AsyncClient


async def _register_user(client: AsyncClient, email: str, display_name: str) -> tuple[str, str]:
    resp = await client.post(
        "/api/v1/auth/register",
        json={
            "email": email,
            "password": "travel-password-123",
            "display_name": display_name,
        },
    )
    assert resp.status_code == 201
    payload = resp.json()
    return payload["user"]["id"], payload["tokens"]["access_token"]


@pytest.mark.asyncio
async def test_trip_crud_archive_restore_and_validation(client: AsyncClient) -> None:
    owner_id, owner_token = await _register_user(client, "owner@triptale.app", "Owner")
    headers = {"Authorization": f"Bearer {owner_token}"}

    # Invalid date range rejected.
    bad_dates = await client.post(
        "/api/v1/trips",
        headers=headers,
        json={
            "title": "Backwards Trip",
            "start_date": "2026-10-10",
            "end_date": "2026-10-01",
            "default_timezone": "Asia/Tokyo",
        },
    )
    assert bad_dates.status_code == 422

    # Invalid timezone rejected.
    bad_tz = await client.post(
        "/api/v1/trips",
        headers=headers,
        json={"title": "Bad TZ", "default_timezone": "Mars/Olympus"},
    )
    assert bad_tz.status_code == 422

    # Create trip.
    create_resp = await client.post(
        "/api/v1/trips",
        headers=headers,
        json={
            "title": "Kyoto Autumn Escape",
            "description": "Temples and matcha",
            "start_date": "2026-11-01",
            "end_date": "2026-11-07",
            "default_timezone": "Asia/Tokyo",
        },
    )
    assert create_resp.status_code == 201
    detail = create_resp.json()
    trip_id = detail["trip"]["id"]
    assert detail["trip"]["my_role"] == "owner"
    assert detail["trip"]["member_count"] == 1
    assert detail["members"][0]["user_id"] == owner_id

    # List active trips.
    list_active = await client.get("/api/v1/trips?status=active", headers=headers)
    assert list_active.status_code == 200
    assert len(list_active.json()) == 1

    # Update trip metadata and cover_media_id.
    cover_uuid = str(uuid.uuid4())
    patch_resp = await client.patch(
        f"/api/v1/trips/{trip_id}",
        headers=headers,
        json={"title": "Kyoto & Nara Escape", "cover_media_id": cover_uuid},
    )
    assert patch_resp.status_code == 200
    assert patch_resp.json()["trip"]["title"] == "Kyoto & Nara Escape"
    assert patch_resp.json()["trip"]["cover_media_id"] == cover_uuid

    # Archive & restore lifecycle.
    archive_resp = await client.post(f"/api/v1/trips/{trip_id}/archive", headers=headers)
    assert archive_resp.status_code == 200
    assert archive_resp.json()["trip"]["status"] == "archived"

    active_after_archive = await client.get("/api/v1/trips?status=active", headers=headers)
    assert active_after_archive.json() == []
    archived_list = await client.get("/api/v1/trips?status=archived", headers=headers)
    assert len(archived_list.json()) == 1

    restore_resp = await client.post(f"/api/v1/trips/{trip_id}/restore", headers=headers)
    assert restore_resp.status_code == 200
    assert restore_resp.json()["trip"]["status"] == "active"

    # Delete trip.
    del_resp = await client.delete(f"/api/v1/trips/{trip_id}", headers=headers)
    assert del_resp.status_code == 204
    after_del = await client.get(f"/api/v1/trips/{trip_id}", headers=headers)
    assert after_del.status_code == 404


@pytest.mark.asyncio
async def test_trip_invites_and_rbac_enforcement(client: AsyncClient) -> None:
    owner_id, owner_token = await _register_user(client, "lead@triptale.app", "Lead")
    contrib_id, contrib_token = await _register_user(client, "contrib@triptale.app", "Contrib")
    viewer_id, viewer_token = await _register_user(client, "viewer@triptale.app", "Viewer")
    outsider_id, outsider_token = await _register_user(client, "outsider@triptale.app", "Outsider")
    del outsider_id

    owner_headers = {"Authorization": f"Bearer {owner_token}"}
    contrib_headers = {"Authorization": f"Bearer {contrib_token}"}
    viewer_headers = {"Authorization": f"Bearer {viewer_token}"}
    outsider_headers = {"Authorization": f"Bearer {outsider_token}"}

    created = await client.post(
        "/api/v1/trips",
        headers=owner_headers,
        json={"title": "Dolomites Trek", "default_timezone": "Europe/Rome"},
    )
    trip_id = created.json()["trip"]["id"]

    # Outsider cannot view trip or create invites.
    outsider_get = await client.get(f"/api/v1/trips/{trip_id}", headers=outsider_headers)
    assert outsider_get.status_code == 403
    assert (
        await client.post(
            f"/api/v1/trips/{trip_id}/invites",
            headers=outsider_headers,
            json={"role": "viewer"},
        )
    ).status_code == 403

    # Owner creates contributor invite (max 1 use) and viewer invite.
    c_invite = await client.post(
        f"/api/v1/trips/{trip_id}/invites",
        headers=owner_headers,
        json={"role": "contributor", "max_uses": 1, "expires_in_hours": 48},
    )
    assert c_invite.status_code == 201
    c_code = c_invite.json()["code"]

    v_invite = await client.post(
        f"/api/v1/trips/{trip_id}/invites",
        headers=owner_headers,
        json={"role": "viewer"},
    )
    assert v_invite.status_code == 201
    v_invite_id = v_invite.json()["id"]
    v_code = v_invite.json()["code"]

    # Contributor previews and accepts contributor invite.
    preview = await client.get(f"/api/v1/trips/invites/{c_code}", headers=contrib_headers)
    assert preview.status_code == 200
    assert preview.json()["is_valid"] is True
    assert preview.json()["role"] == "contributor"

    accept = await client.post(f"/api/v1/trips/invites/{c_code}/accept", headers=contrib_headers)
    assert accept.status_code == 200
    assert accept.json()["trip"]["my_role"] == "contributor"
    assert accept.json()["trip"]["member_count"] == 2

    # Max uses exhausted: viewer cannot use the 1-use contributor invite.
    exhausted_accept = await client.post(
        f"/api/v1/trips/invites/{c_code}/accept",
        headers=viewer_headers,
    )
    assert exhausted_accept.status_code == 422

    # Viewer joins via viewer invite.
    v_accept = await client.post(f"/api/v1/trips/invites/{v_code}/accept", headers=viewer_headers)
    assert v_accept.status_code == 200
    assert v_accept.json()["trip"]["my_role"] == "viewer"

    # Duplicate invite accept returns 409 conflict.
    dup_accept = await client.post(f"/api/v1/trips/invites/{v_code}/accept", headers=viewer_headers)
    assert dup_accept.status_code == 409

    # Contributor & viewer CANNOT edit trip, archive, create invites, or change roles.
    for non_owner_headers in (contrib_headers, viewer_headers):
        assert (
            await client.patch(
                f"/api/v1/trips/{trip_id}",
                headers=non_owner_headers,
                json={"title": "Hijacked"},
            )
        ).status_code == 403
        assert (
            await client.post(f"/api/v1/trips/{trip_id}/archive", headers=non_owner_headers)
        ).status_code == 403
        assert (
            await client.post(
                f"/api/v1/trips/{trip_id}/invites",
                headers=non_owner_headers,
                json={"role": "viewer"},
            )
        ).status_code == 403
        assert (
            await client.patch(
                f"/api/v1/trips/{trip_id}/members/{viewer_id}",
                headers=non_owner_headers,
                json={"role": "owner"},
            )
        ).status_code == 403

    # Owner promotes viewer to contributor, then cannot demote self as sole owner.
    promote = await client.patch(
        f"/api/v1/trips/{trip_id}/members/{viewer_id}",
        headers=owner_headers,
        json={"role": "contributor"},
    )
    assert promote.status_code == 200
    roles_by_uid = {m["user_id"]: m["role"] for m in promote.json()}
    assert roles_by_uid[viewer_id] == "contributor"

    sole_owner_demote = await client.patch(
        f"/api/v1/trips/{trip_id}/members/{owner_id}",
        headers=owner_headers,
        json={"role": "contributor"},
    )
    assert sole_owner_demote.status_code == 422

    # Non-owner cannot remove another member, but can leave trip themselves.
    assert (
        await client.delete(
            f"/api/v1/trips/{trip_id}/members/{viewer_id}",
            headers=contrib_headers,
        )
    ).status_code == 403
    assert (
        await client.delete(
            f"/api/v1/trips/{trip_id}/members/{contrib_id}",
            headers=contrib_headers,
        )
    ).status_code == 204

    # Owner revokes viewer invite; subsequent accept fails.
    revoke = await client.delete(
        f"/api/v1/trips/{trip_id}/invites/{v_invite_id}",
        headers=owner_headers,
    )
    assert revoke.status_code == 204
    revoked_accept = await client.post(
        f"/api/v1/trips/invites/{v_code}/accept",
        headers=outsider_headers,
    )
    assert revoked_accept.status_code == 422
    revoked_preview = await client.get(f"/api/v1/trips/invites/{v_code}", headers=outsider_headers)
    assert revoked_preview.status_code == 200
    assert revoked_preview.json()["is_valid"] is False
