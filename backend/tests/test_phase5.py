"""Phase 5 tests: people tags, Personal Story filter, and selective ZIP downloads."""

import io
import json
import random
import zipfile

import pytest
from httpx import AsyncClient
from PIL import Image, ImageDraw


def _make_distinct_webp(seed: int) -> bytes:
    rng = random.Random(seed * 733)
    img = Image.new("RGB", (320, 240), color=(rng.randint(25, 230), rng.randint(25, 230), 180))
    draw = ImageDraw.Draw(img)
    for _ in range(10):
        x0, y0 = rng.randint(0, 200), rng.randint(0, 150)
        x1, y1 = x0 + rng.randint(25, 110), y0 + rng.randint(25, 80)
        draw.rectangle([x0, y0, x1, y1], fill=(rng.randint(0, 255), rng.randint(0, 255), 90))
    buf = io.BytesIO()
    img.save(buf, format="WEBP", quality=85)
    return buf.getvalue()


async def _setup_trip_with_members(client: AsyncClient):
    owner_reg = await client.post(
        "/api/v1/auth/register",
        json={"email": "p5_owner@triptale.app", "password": "password1234", "display_name": "Alex"},
    )
    owner_data = owner_reg.json()
    owner_id = owner_data["user"]["id"]
    owner_headers = {"Authorization": f"Bearer {owner_data['tokens']['access_token']}"}

    contrib_reg = await client.post(
        "/api/v1/auth/register",
        json={
            "email": "p5_contrib@triptale.app",
            "password": "password1234",
            "display_name": "Sam",
        },
    )
    contrib_data = contrib_reg.json()
    contrib_id = contrib_data["user"]["id"]
    contrib_headers = {"Authorization": f"Bearer {contrib_data['tokens']['access_token']}"}

    viewer_reg = await client.post(
        "/api/v1/auth/register",
        json={"email": "p5_viewer@triptale.app", "password": "password1234", "display_name": "Lee"},
    )
    viewer_headers = {"Authorization": f"Bearer {viewer_reg.json()['tokens']['access_token']}"}

    outsider_reg = await client.post(
        "/api/v1/auth/register",
        json={
            "email": "p5_outsider@triptale.app",
            "password": "password1234",
            "display_name": "Outsider",
        },
    )
    outsider_id = outsider_reg.json()["user"]["id"]

    trip_resp = await client.post(
        "/api/v1/trips",
        headers=owner_headers,
        json={"title": "Tokyo Gastronomy", "default_timezone": "Asia/Tokyo"},
    )
    trip_id = trip_resp.json()["trip"]["id"]

    c_inv = await client.post(
        f"/api/v1/trips/{trip_id}/invites",
        headers=owner_headers,
        json={"role": "contributor"},
    )
    await client.post(
        f"/api/v1/trips/invites/{c_inv.json()['code']}/accept",
        headers=contrib_headers,
    )

    v_inv = await client.post(
        f"/api/v1/trips/{trip_id}/invites",
        headers=owner_headers,
        json={"role": "viewer"},
    )
    await client.post(
        f"/api/v1/trips/invites/{v_inv.json()['code']}/accept",
        headers=viewer_headers,
    )

    return {
        "trip_id": trip_id,
        "owner_id": owner_id,
        "owner_headers": owner_headers,
        "contrib_id": contrib_id,
        "contrib_headers": contrib_headers,
        "viewer_headers": viewer_headers,
        "outsider_id": outsider_id,
    }


@pytest.mark.asyncio
async def test_people_tags_personal_story_and_selective_zip(client: AsyncClient) -> None:
    ctx = await _setup_trip_with_members(client)
    trip_id = ctx["trip_id"]
    owner_headers = ctx["owner_headers"]
    contrib_headers = ctx["contrib_headers"]
    viewer_headers = ctx["viewer_headers"]
    contrib_id = ctx["contrib_id"]

    # Day 1: Owner uploads photo_a (Stop 1) & photo_b (Stop 2, far away, untagged initially)
    # Day 2: Contributor uploads photo_c (Stop 3)
    owner_meta = json.dumps(
        [
            {
                "filename": "photo_a.webp",
                "captured_at_utc": "2026-11-10T03:00:00Z",  # Nov 10 JST
                "captured_tz_offset_minutes": 540,
                "latitude": 35.6762,
                "longitude": 139.6503,
            },
            {
                "filename": "photo_b.webp",
                "captured_at_utc": "2026-11-10T08:00:00Z",  # Nov 10 JST
                "captured_tz_offset_minutes": 540,
                "latitude": 35.7100,
                "longitude": 139.8107,
            },
        ]
    )
    await client.post(
        f"/api/v1/media/trips/{trip_id}/upload",
        headers=owner_headers,
        files=[
            ("files", ("photo_a.webp", _make_distinct_webp(11), "image/webp")),
            ("files", ("photo_b.webp", _make_distinct_webp(22), "image/webp")),
        ],
        data={"client_metadata_json": owner_meta},
    )

    contrib_meta = json.dumps(
        [
            {
                "filename": "photo_c.webp",
                "captured_at_utc": "2026-11-11T04:00:00Z",  # Nov 11 JST
                "captured_tz_offset_minutes": 540,
                "latitude": 35.6580,
                "longitude": 139.7016,
            }
        ]
    )
    await client.post(
        f"/api/v1/media/trips/{trip_id}/upload",
        headers=contrib_headers,
        files=[("files", ("photo_c.webp", _make_distinct_webp(33), "image/webp"))],
        data={"client_metadata_json": contrib_meta},
    )

    all_media = (await client.get(f"/api/v1/media/trips/{trip_id}", headers=owner_headers)).json()
    by_name = {m["original_filename"]: m for m in all_media}
    photo_a_id = by_name["photo_a.webp"]["id"]
    photo_b_id = by_name["photo_b.webp"]["id"]
    photo_c_id = by_name["photo_c.webp"]["id"]

    # Viewer cannot tag; tagging non-member fails 422
    assert (
        await client.post(
            f"/api/v1/media/{photo_a_id}/tags",
            headers=viewer_headers,
            json={"display_label": "Friend"},
        )
    ).status_code == 403
    assert (
        await client.post(
            f"/api/v1/media/{photo_a_id}/tags",
            headers=owner_headers,
            json={"user_id": ctx["outsider_id"]},
        )
    ).status_code == 422

    # Owner tags contributor Sam on photo_a, and custom label "Mina" on photo_b
    tag_sam = await client.post(
        f"/api/v1/media/{photo_a_id}/tags",
        headers=owner_headers,
        json={"user_id": contrib_id},
    )
    assert tag_sam.status_code == 201
    assert tag_sam.json()["person_tags"][0]["display_label"] == "Sam"

    # Duplicate member tag rejected
    assert (
        await client.post(
            f"/api/v1/media/{photo_a_id}/tags",
            headers=owner_headers,
            json={"user_id": contrib_id},
        )
    ).status_code == 422

    tag_mina = await client.post(
        f"/api/v1/media/{photo_b_id}/tags",
        headers=owner_headers,
        json={"display_label": "Mina"},
    )
    assert tag_mina.status_code == 201
    mina_tag_id = tag_mina.json()["person_tags"][0]["id"]

    # Contributor cannot remove owner's tag on owner's photo_b
    assert (
        await client.delete(
            f"/api/v1/media/{photo_b_id}/tags/{mina_tag_id}",
            headers=contrib_headers,
        )
    ).status_code == 403

    # Build full timeline -> 3 stops across 2 day chapters
    tl_full = (
        await client.post(
            f"/api/v1/timeline/trips/{trip_id}/build",
            headers=owner_headers,
            json={"rebuild_mode": "reset_all", "auto_group_days": True},
        )
    ).json()
    assert len(tl_full["stops"]) == 3

    # Personal Story for Sam -> includes photo_a (tagged) and photo_c (uploaded), excludes photo_b
    sam_media = (
        await client.get(
            f"/api/v1/media/trips/{trip_id}?story_user_id={contrib_id}",
            headers=viewer_headers,
        )
    ).json()
    assert {m["original_filename"] for m in sam_media} == {"photo_a.webp", "photo_c.webp"}

    sam_tl = (
        await client.get(
            f"/api/v1/timeline/trips/{trip_id}?story_user_id={contrib_id}",
            headers=viewer_headers,
        )
    ).json()
    assert len(sam_tl["stops"]) == 2
    assert {s["media"][0]["original_filename"] for s in sam_tl["stops"]} == {
        "photo_a.webp",
        "photo_c.webp",
    }

    sam_pb = (
        await client.get(
            f"/api/v1/timeline/trips/{trip_id}/playback?story_user_id={contrib_id}",
            headers=viewer_headers,
        )
    ).json()
    assert sam_pb["total_stops"] == 2
    assert len(sam_pb["route_geojson"]["features"]) == 3

    # Selective ZIP by contributor (include_tagged=True) -> photo_a + photo_c
    zip_sam = await client.post(
        f"/api/v1/media/trips/{trip_id}/download-zip",
        headers=viewer_headers,
        json={"contributor_id": contrib_id, "include_tagged": True},
    )
    assert zip_sam.status_code == 200
    with zipfile.ZipFile(io.BytesIO(zip_sam.content)) as zf:
        assert sorted(zf.namelist()) == ["photo_a.webp", "photo_c.webp"]

    # Selective ZIP by local_date (Nov 10 JST) -> photo_a + photo_b
    zip_day1 = await client.post(
        f"/api/v1/media/trips/{trip_id}/download-zip",
        headers=viewer_headers,
        json={"local_date": "2026-11-10"},
    )
    assert zip_day1.status_code == 200
    with zipfile.ZipFile(io.BytesIO(zip_day1.content)) as zf:
        assert sorted(zf.namelist()) == ["photo_a.webp", "photo_b.webp"]

    # Selective ZIP by timeline stop_id
    stop3_id = next(s["id"] for s in tl_full["stops"] if s["media"][0]["id"] == photo_c_id)
    zip_stop3 = await client.post(
        f"/api/v1/timeline/trips/{trip_id}/download-zip",
        headers=viewer_headers,
        json={"stop_id": stop3_id},
    )
    assert zip_stop3.status_code == 200
    with zipfile.ZipFile(io.BytesIO(zip_stop3.content)) as zf:
        assert zf.namelist() == ["photo_c.webp"]

    # Owner can remove custom tag cleanly
    rm_resp = await client.delete(
        f"/api/v1/media/{photo_b_id}/tags/{mina_tag_id}",
        headers=owner_headers,
    )
    assert rm_resp.status_code == 200
    assert rm_resp.json()["person_tags"] == []
