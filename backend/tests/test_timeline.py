"""Phase 3 tests for stop clustering, route smoothing, chapters, and group timeline merging."""

import io
import json
import random
from datetime import UTC, datetime, timedelta
from uuid import uuid4

import pytest
from httpx import AsyncClient
from PIL import Image, ImageDraw

from app.domains.timeline.clustering import (
    PlacedPoint,
    cluster_placed_points,
    haversine_meters,
    smooth_route_coordinates,
)


def _make_distinct_webp(seed: int) -> bytes:
    rng = random.Random(seed * 997)
    bg = (rng.randint(20, 240), rng.randint(20, 240), rng.randint(20, 240))
    img = Image.new("RGB", (400, 300), color=bg)
    draw = ImageDraw.Draw(img)
    for _ in range(12):
        color = (rng.randint(0, 255), rng.randint(0, 255), rng.randint(0, 255))
        x0, y0 = rng.randint(0, 300), rng.randint(0, 220)
        x1, y1 = x0 + rng.randint(30, 120), y0 + rng.randint(30, 100)
        if rng.random() > 0.5:
            draw.rectangle([x0, y0, x1, y1], fill=color)
        else:
            draw.ellipse([x0, y0, x1, y1], fill=color)
    buf = io.BytesIO()
    img.save(buf, format="WEBP", quality=85)
    return buf.getvalue()


def test_cluster_placed_points_and_route_smoothing() -> None:
    t0 = datetime(2026, 11, 10, 9, 0, tzinfo=UTC)
    points = [
        # Cluster 1: two photos 50m apart within 10 minutes
        PlacedPoint(media_id=uuid4(), captured_at_utc=t0, latitude=35.0116, longitude=135.7681),
        PlacedPoint(
            media_id=uuid4(),
            captured_at_utc=t0 + timedelta(minutes=10),
            latitude=35.0119,
            longitude=135.7684,
        ),
        # Cluster 2: 4km away
        PlacedPoint(
            media_id=uuid4(),
            captured_at_utc=t0 + timedelta(hours=1),
            latitude=35.0450,
            longitude=135.7681,
        ),
        # Cluster 3: same area as cluster 1, 3 hours later (exceeds time gap)
        PlacedPoint(
            media_id=uuid4(),
            captured_at_utc=t0 + timedelta(hours=4),
            latitude=35.0117,
            longitude=135.7682,
        ),
    ]
    stops = cluster_placed_points(points, max_distance_meters=350.0, max_time_gap_minutes=120)
    assert len(stops) == 3
    assert len(stops[0].media_ids) == 2
    assert len(stops[1].media_ids) == 1
    assert len(stops[2].media_ids) == 1

    # Route smoothing dampens a sudden GPS spike outlier that snaps right back.
    raw_coords = [
        (35.0116, 135.7681),
        (35.1200, 135.9200),  # Spike > 15km away and immediately returns
        (35.0120, 135.7685),
    ]
    smoothed = smooth_route_coordinates(raw_coords)
    assert smoothed[0] == raw_coords[0]
    assert smoothed[2] == raw_coords[2]
    # Smoothed middle point is pulled substantially back toward the anchor corridor.
    spike_dist = haversine_meters(*raw_coords[0], *raw_coords[1])
    dampened_dist = haversine_meters(*raw_coords[0], *smoothed[1])
    assert dampened_dist < spike_dist * 0.5


@pytest.mark.asyncio
async def test_group_timeline_clustering_merge_split_reorder_and_chapters(
    client: AsyncClient,
) -> None:
    # Register owner, contributor, and viewer.
    owner_reg = await client.post(
        "/api/v1/auth/register",
        json={"email": "tl_owner@triptale.app", "password": "password1234", "display_name": "Alex"},
    )
    owner_headers = {"Authorization": f"Bearer {owner_reg.json()['tokens']['access_token']}"}

    contrib_reg = await client.post(
        "/api/v1/auth/register",
        json={
            "email": "tl_contrib@triptale.app",
            "password": "password1234",
            "display_name": "Sam",
        },
    )
    contrib_headers = {"Authorization": f"Bearer {contrib_reg.json()['tokens']['access_token']}"}

    viewer_reg = await client.post(
        "/api/v1/auth/register",
        json={"email": "tl_viewer@triptale.app", "password": "password1234", "display_name": "Lee"},
    )
    viewer_headers = {"Authorization": f"Bearer {viewer_reg.json()['tokens']['access_token']}"}

    trip_resp = await client.post(
        "/api/v1/trips",
        headers=owner_headers,
        json={"title": "Kyoto Group Story", "default_timezone": "Asia/Tokyo"},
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

    # Owner uploads 2 photos at Fushimi Inari (Day 1) and 1 at Arashiyama (Day 2).
    owner_meta = json.dumps(
        [
            {
                "filename": "p1.webp",
                "captured_at_utc": "2026-11-10T01:00:00Z",
                "captured_tz_offset_minutes": 540,
                "latitude": 34.9671,
                "longitude": 135.7727,
            },
            {
                "filename": "p2.webp",
                "captured_at_utc": "2026-11-10T01:15:00Z",
                "captured_tz_offset_minutes": 540,
                "latitude": 34.9675,
                "longitude": 135.7730,
            },
            {
                "filename": "p3.webp",
                "captured_at_utc": "2026-11-11T02:00:00Z",
                "captured_tz_offset_minutes": 540,
                "latitude": 35.0094,
                "longitude": 135.6668,
            },
        ]
    )
    up1 = await client.post(
        f"/api/v1/media/trips/{trip_id}/upload",
        headers=owner_headers,
        files=[
            ("files", ("p1.webp", _make_distinct_webp(1), "image/webp")),
            ("files", ("p2.webp", _make_distinct_webp(2), "image/webp")),
            ("files", ("p3.webp", _make_distinct_webp(3), "image/webp")),
        ],
        data={"client_metadata_json": owner_meta},
    )
    assert up1.status_code == 201

    # Contributor uploads 1 photo near Fushimi Inari around the same time (merges into Stop 1!).
    contrib_meta = json.dumps(
        [
            {
                "filename": "p4_sam.webp",
                "captured_at_utc": "2026-11-10T01:20:00Z",
                "captured_tz_offset_minutes": 540,
                "latitude": 34.9673,
                "longitude": 135.7729,
            }
        ]
    )
    up2 = await client.post(
        f"/api/v1/media/trips/{trip_id}/upload",
        headers=contrib_headers,
        files=[("files", ("p4_sam.webp", _make_distinct_webp(4), "image/webp"))],
        data={"client_metadata_json": contrib_meta},
    )
    assert up2.status_code == 201

    # Before building, unassigned_placed_count is 4.
    pre_tl = await client.get(f"/api/v1/timeline/trips/{trip_id}", headers=viewer_headers)
    assert pre_tl.status_code == 200
    assert pre_tl.json()["unassigned_placed_count"] == 4

    # Viewer cannot build timeline.
    assert (
        await client.post(
            f"/api/v1/timeline/trips/{trip_id}/build",
            headers=viewer_headers,
            json={},
        )
    ).status_code == 403

    # Build timeline as owner -> 2 stops (Fushimi Inari with 3 photos, Arashiyama with 1)
    # and 2 automatic Day chapters.
    built = await client.post(
        f"/api/v1/timeline/trips/{trip_id}/build",
        headers=owner_headers,
        json={"rebuild_mode": "reset_all", "auto_group_days": True},
    )
    assert built.status_code == 200
    tl = built.json()
    assert tl["unassigned_placed_count"] == 0
    assert len(tl["stops"]) == 2
    assert len(tl["stops"][0]["media"]) == 3
    assert {m["uploader_name"] for m in tl["stops"][0]["media"]} == {"Alex", "Sam"}
    assert len(tl["chapters"]) == 2
    assert tl["chapters"][0]["title"].startswith("Day 1")
    assert {c["display_name"]: c["photo_count"] for c in tl["contributors"]} == {
        "Alex": 3,
        "Sam": 1,
    }

    stop1 = tl["stops"][0]
    stop2 = tl["stops"][1]

    # Split Stop 1 by moving Sam's photo into a new stop.
    sam_photo_id = next(m["id"] for m in stop1["media"] if m["uploader_name"] == "Sam")
    split_resp = await client.post(
        f"/api/v1/timeline/stops/{stop1['id']}/split",
        headers=contrib_headers,
        json={"media_ids": [sam_photo_id], "new_title": "Sam's Shrine Shot"},
    )
    assert split_resp.status_code == 200
    assert len(split_resp.json()["stops"]) == 3

    # Reorder stops.
    s_ids = [s["id"] for s in split_resp.json()["stops"]]
    reordered = [s_ids[2], s_ids[0], s_ids[1]]
    reorder_resp = await client.post(
        f"/api/v1/timeline/trips/{trip_id}/stops/reorder",
        headers=owner_headers,
        json={"ordered_ids": reordered},
    )
    assert reorder_resp.status_code == 200
    assert [s["id"] for s in reorder_resp.json()["stops"]] == reordered

    # Create activity chapter & assign a stop, then delete chapter cleanly.
    ch_resp = await client.post(
        f"/api/v1/timeline/trips/{trip_id}/chapters",
        headers=contrib_headers,
        json={
            "title": "Bamboo Forest Walk",
            "chapter_type": "activity",
            "activity_tag": "trek",
            "stop_ids": [stop2["id"]],
        },
    )
    assert ch_resp.status_code == 201
    activity_ch = next(c for c in ch_resp.json()["chapters"] if c["title"] == "Bamboo Forest Walk")
    assert activity_ch["activity_tag"] == "trek"

    # Merge two stops back together.
    merge_resp = await client.post(
        f"/api/v1/timeline/trips/{trip_id}/stops/merge",
        headers=owner_headers,
        json={"stop_ids": [s_ids[0], s_ids[1]], "title": "Fushimi Inari Combined"},
    )
    assert merge_resp.status_code == 200
    assert len(merge_resp.json()["stops"]) == 2
    assert any(s["title"] == "Fushimi Inari Combined" for s in merge_resp.json()["stops"])

    # Viewer cannot delete chapter, contributor can.
    assert (
        await client.delete(
            f"/api/v1/timeline/chapters/{activity_ch['id']}",
            headers=viewer_headers,
        )
    ).status_code == 403
    del_ch = await client.delete(
        f"/api/v1/timeline/chapters/{activity_ch['id']}",
        headers=contrib_headers,
    )
    assert del_ch.status_code == 200


@pytest.mark.asyncio
async def test_timeline_auto_populates_stop_place_names(client: AsyncClient) -> None:
    owner_reg = await client.post(
        "/api/v1/auth/register",
        json={"email": "tl_places@triptale.app", "password": "password1234", "display_name": "Kai"},
    )
    owner_headers = {"Authorization": f"Bearer {owner_reg.json()['tokens']['access_token']}"}
    trip_resp = await client.post(
        "/api/v1/trips",
        headers=owner_headers,
        json={"title": "Places Trip", "default_timezone": "Asia/Tokyo"},
    )
    trip_id = trip_resp.json()["trip"]["id"]

    img = _make_distinct_webp(seed=77)
    up = await client.post(
        f"/api/v1/media/trips/{trip_id}/upload",
        headers=owner_headers,
        files=[("files", ("kyoto.webp", img, "image/webp"))],
        data={
            "client_metadata_json": json.dumps(
                [
                    {
                        "filename": "kyoto.webp",
                        "captured_at_utc": "2026-11-12T10:00:00Z",
                        "captured_tz_offset_minutes": 540,
                        "latitude": 35.0116,
                        "longitude": 135.7681,
                    }
                ]
            )
        },
    )
    assert up.status_code == 201

    built = await client.post(
        f"/api/v1/timeline/trips/{trip_id}/build",
        headers=owner_headers,
        json={"rebuild_mode": "reset_all", "auto_group_days": True},
    )
    assert built.status_code == 200
    stops = built.json()["stops"]
    assert len(stops) == 1
    assert stops[0]["place_name"] == "Kyoto, Japan"
    assert stops[0]["title"] == "Kyoto, Japan"

    # Explicit stop update preserves custom place_name
    updated = await client.patch(
        f"/api/v1/timeline/stops/{stops[0]['id']}",
        headers=owner_headers,
        json={"place_name": "Kiyomizu-dera, Kyoto", "latitude": 34.9949, "longitude": 135.7850},
    )
    assert updated.status_code == 200
    assert updated.json()["stops"][0]["place_name"] == "Kiyomizu-dera, Kyoto"


@pytest.mark.asyncio
async def test_trip_playback_geojson_and_permissions(client: AsyncClient) -> None:
    owner_reg = await client.post(
        "/api/v1/auth/register",
        json={"email": "pb_owner@triptale.app", "password": "password1234", "display_name": "Mina"},
    )
    owner_headers = {"Authorization": f"Bearer {owner_reg.json()['tokens']['access_token']}"}

    outsider_reg = await client.post(
        "/api/v1/auth/register",
        json={
            "email": "pb_outsider@triptale.app",
            "password": "password1234",
            "display_name": "Outsider",
        },
    )
    outsider_headers = {"Authorization": f"Bearer {outsider_reg.json()['tokens']['access_token']}"}

    trip_resp = await client.post(
        "/api/v1/trips",
        headers=owner_headers,
        json={"title": "Playback Route Trip", "default_timezone": "Asia/Tokyo"},
    )
    trip_id = trip_resp.json()["trip"]["id"]

    # Unauthenticated & non-member blocked
    assert (await client.get(f"/api/v1/timeline/trips/{trip_id}/playback")).status_code == 401
    assert (
        await client.get(f"/api/v1/timeline/trips/{trip_id}/playback", headers=outsider_headers)
    ).status_code == 403

    # Empty playback payload before building stops
    empty_pb = await client.get(f"/api/v1/timeline/trips/{trip_id}/playback", headers=owner_headers)
    assert empty_pb.status_code == 200
    assert empty_pb.json()["total_stops"] == 0
    assert empty_pb.json()["bounds"] is None
    assert empty_pb.json()["route_geojson"] == {"type": "FeatureCollection", "features": []}

    # Upload 2 photos 5km apart -> 2 ordered stops
    meta = json.dumps(
        [
            {
                "filename": "stop1.webp",
                "captured_at_utc": "2026-11-12T08:00:00Z",
                "captured_tz_offset_minutes": 540,
                "latitude": 35.0116,
                "longitude": 135.7681,
            },
            {
                "filename": "stop2.webp",
                "captured_at_utc": "2026-11-12T11:00:00Z",
                "captured_tz_offset_minutes": 540,
                "latitude": 35.0490,
                "longitude": 135.7920,
            },
        ]
    )
    up = await client.post(
        f"/api/v1/media/trips/{trip_id}/upload",
        headers=owner_headers,
        files=[
            ("files", ("stop1.webp", _make_distinct_webp(101), "image/webp")),
            ("files", ("stop2.webp", _make_distinct_webp(202), "image/webp")),
        ],
        data={"client_metadata_json": meta},
    )
    assert up.status_code == 201

    build_resp = await client.post(
        f"/api/v1/timeline/trips/{trip_id}/build",
        headers=owner_headers,
        json={"rebuild_mode": "reset_all", "auto_group_days": True},
    )
    assert build_resp.status_code == 200

    pb_resp = await client.get(f"/api/v1/timeline/trips/{trip_id}/playback", headers=owner_headers)
    assert pb_resp.status_code == 200
    pb = pb_resp.json()

    assert pb["total_stops"] == 2
    assert len(pb["stops"]) == 2
    assert pb["stops"][0]["stop_index"] == 0
    assert pb["stops"][1]["stop_index"] == 1
    assert pb["stops"][0]["markers"][0]["thumb_url"] is not None
    assert pb["stops"][0]["markers"][0]["uploader_name"] == "Mina"
    assert pb["stops"][0]["place_name"] == "Kyoto, Japan"

    geojson = pb["route_geojson"]
    assert geojson["type"] == "FeatureCollection"
    # 1 LineString route + 2 Point stop features
    assert len(geojson["features"]) == 3
    route_feature = geojson["features"][0]
    assert route_feature["geometry"]["type"] == "LineString"
    assert route_feature["properties"] == {"kind": "route", "stop_count": 2}
    assert len(route_feature["geometry"]["coordinates"]) == 2

    point_features = [f for f in geojson["features"] if f["geometry"]["type"] == "Point"]
    assert len(point_features) == 2
    assert [f["properties"]["stop_index"] for f in point_features] == [0, 1]

    bounds = pb["bounds"]
    assert bounds["min_latitude"] <= bounds["max_latitude"]
    assert bounds["min_longitude"] <= bounds["max_longitude"]
