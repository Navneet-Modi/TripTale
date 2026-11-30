"""Phase 6 tests: highlight collections, PNG/PDF export rendering, sharing ACLs, and Explore."""

import io
import json
import random
import zipfile

import pytest
from httpx import AsyncClient
from PIL import Image, ImageDraw


def _make_distinct_webp(seed: int) -> bytes:
    rng = random.Random(seed * 911)
    img = Image.new("RGB", (480, 360), (rng.randint(30, 220), rng.randint(30, 220), 170))
    draw = ImageDraw.Draw(img)
    for _ in range(8):
        x0, y0 = rng.randint(0, 300), rng.randint(0, 220)
        x1, y1 = x0 + rng.randint(40, 140), y0 + rng.randint(40, 110)
        draw.rectangle([x0, y0, x1, y1], fill=(rng.randint(0, 255), rng.randint(0, 255), 80))
    buf = io.BytesIO()
    img.save(buf, format="WEBP", quality=85)
    return buf.getvalue()


async def _create_trip_with_stops(client: AsyncClient):
    owner_res = await client.post(
        "/api/v1/auth/register",
        json={
            "email": "p6_owner@triptale.app",
            "password": "password1234",
            "display_name": "Maya",
        },
    )
    owner_headers = {"Authorization": f"Bearer {owner_res.json()['tokens']['access_token']}"}

    viewer_res = await client.post(
        "/api/v1/auth/register",
        json={
            "email": "p6_viewer@triptale.app",
            "password": "password1234",
            "display_name": "Kai",
        },
    )
    viewer_headers = {"Authorization": f"Bearer {viewer_res.json()['tokens']['access_token']}"}

    trip_res = await client.post(
        "/api/v1/trips",
        headers=owner_headers,
        json={
            "title": "Autumn Kyoto & Nara",
            "description": "Temples, bamboo groves, and warm bowls of ramen.",
            "start_date": "2026-10-12",
            "end_date": "2026-10-15",
            "default_timezone": "Asia/Tokyo",
        },
    )
    trip_id = trip_res.json()["trip"]["id"]

    inv_res = await client.post(
        f"/api/v1/trips/{trip_id}/invites",
        headers=owner_headers,
        json={"role": "viewer"},
    )
    await client.post(
        f"/api/v1/trips/invites/{inv_res.json()['code']}/accept",
        headers=viewer_headers,
    )

    files = [
        ("files", ("kyoto_1.webp", _make_distinct_webp(1), "image/webp")),
        ("files", ("kyoto_2.webp", _make_distinct_webp(2), "image/webp")),
        ("files", ("nara_3.webp", _make_distinct_webp(3), "image/webp")),
    ]
    meta = [
        {
            "filename": "kyoto_1.webp",
            "captured_at_utc": "2026-10-12T01:00:00Z",
            "latitude": 35.0168,
            "longitude": 135.6761,
            "place_name": "Arashiyama",
        },
        {
            "filename": "kyoto_2.webp",
            "captured_at_utc": "2026-10-12T04:00:00Z",
            "latitude": 34.9671,
            "longitude": 135.7727,
            "place_name": "Fushimi Inari",
        },
        {
            "filename": "nara_3.webp",
            "captured_at_utc": "2026-10-13T02:00:00Z",
            "latitude": 34.6851,
            "longitude": 135.8050,
            "place_name": "Nara Park",
        },
    ]
    up_res = await client.post(
        f"/api/v1/media/trips/{trip_id}/upload",
        headers=owner_headers,
        files=files,
        data={"client_metadata_json": json.dumps(meta)},
    )
    assert up_res.status_code == 201
    by_filename = {item["original_filename"]: item["id"] for item in up_res.json()["uploaded"]}
    media_ids = [
        by_filename["kyoto_1.webp"],
        by_filename["kyoto_2.webp"],
        by_filename["nara_3.webp"],
    ]

    tl_res = await client.post(
        f"/api/v1/timeline/trips/{trip_id}/build",
        headers=owner_headers,
        json={"rebuild_mode": "preserve_manual", "auto_group_days": True},
    )
    assert tl_res.status_code == 200
    stops = tl_res.json()["stops"]

    await client.post(
        f"/api/v1/media/{media_ids[0]}/set-cover",
        headers=owner_headers,
    )

    return owner_headers, viewer_headers, trip_id, media_ids, stops


@pytest.mark.asyncio
async def test_highlight_collections_and_exports(client: AsyncClient) -> None:
    owner_headers, viewer_headers, trip_id, media_ids, stops = await _create_trip_with_stops(client)

    # Viewer cannot create highlight collections
    viewer_create = await client.post(
        f"/api/v1/highlights/trips/{trip_id}",
        headers=viewer_headers,
        json={
            "title": "Unauthorized",
            "items": [{"media_id": media_ids[0]}],
        },
    )
    assert viewer_create.status_code == 403

    # Owner creates a curated highlight collection
    create_res = await client.post(
        f"/api/v1/highlights/trips/{trip_id}",
        headers=owner_headers,
        json={
            "title": "Golden Torii & Lanterns",
            "subtitle": "Best stills from Kyoto",
            "theme": "nostalgic_film",
            "items": [
                {
                    "media_id": media_ids[0],
                    "stop_id": stops[0]["id"],
                    "caption_override": "Morning mist",
                },
                {"media_id": media_ids[1], "stop_id": stops[1]["id"]},
                {"media_id": media_ids[2], "stop_id": stops[2]["id"]},
            ],
        },
    )
    assert create_res.status_code == 201
    col = create_res.json()
    col_id = col["id"]
    assert col["theme"] == "nostalgic_film"
    assert len(col["items"]) == 3
    assert col["items"][0]["caption_override"] == "Morning mist"

    # Update collection theme & title
    patch_res = await client.patch(
        f"/api/v1/highlights/{col_id}",
        headers=owner_headers,
        json={"theme": "warm_postcard", "title": "Kyoto Warm Postcards"},
    )
    assert patch_res.status_code == 200
    assert patch_res.json()["theme"] == "warm_postcard"

    # Generate PNG export formats + MP4 reel and validate dimensions + container bytes
    expected_sizes = {
        "story_9x16_png": (1080, 1920),
        "summary_card_png": (1600, 1000),
        "photo_frame_png": (2400, 3000),
    }
    for fmt in expected_sizes:
        exp_res = await client.post(
            f"/api/v1/highlights/{col_id}/exports",
            headers=owner_headers,
            json={"export_format": fmt},
        )
        assert exp_res.status_code == 202

    reel_res = await client.post(
        f"/api/v1/highlights/{col_id}/exports",
        headers=owner_headers,
        json={
            "export_format": "social_reel_mp4",
            "platform": "instagram_reels",
            "music_mood": "warm_acoustic",
        },
    )
    assert reel_res.status_code == 202

    # List collection (as viewer) to inspect ready export download URLs
    listed_res = await client.get(
        f"/api/v1/highlights/trips/{trip_id}",
        headers=viewer_headers,
    )
    assert listed_res.status_code == 200
    artifacts = listed_res.json()[0]["artifacts"]
    assert len(artifacts) == 4
    assert all(a["status"] == "ready" for a in artifacts)

    for art in artifacts:
        dl = await client.get(art["download_url"])
        assert dl.status_code == 200
        if art["export_format"] == "social_reel_mp4":
            assert dl.headers["content-type"] == "video/mp4"
            assert b"ftyp" in dl.content[:64]
            assert art["export_options"]["platform"] == "instagram_reels"
            assert art["export_options"]["resolution"] == "1080x1920@30fps"
            assert "voice_source" not in art["export_options"]
        else:
            assert dl.headers["content-type"] == "image/png"
            assert art["export_options"]["qa_score"] >= 8
            assert art["export_options"].get("studio_theme_id")
            assert art["export_options"].get("map_source")
            assert "..." not in (art["export_options"].get("headline") or "")
            assert "Curator:" in art["export_options"]["agents_summary"]
            with Image.open(io.BytesIO(dl.content)) as rendered:
                assert rendered.size == expected_sizes[art["export_format"]]

    # Verify AI Auto-Edit mode (AI selects best photos, orders arc, and renders 1080p MP4)
    auto_res = await client.post(
        f"/api/v1/highlights/trips/{trip_id}/auto-reel",
        headers=owner_headers,
        json={
            "platform": "tiktok",
            "music_mood": "upbeat_wanderlust",
            "audio_mode": "music_and_sfx",
            "ai_provider": "auto",
            "max_clips": 3,
        },
    )
    assert auto_res.status_code == 202
    auto_id = auto_res.json()["id"]
    listed_after_auto = await client.get(
        f"/api/v1/highlights/trips/{trip_id}",
        headers=owner_headers,
    )
    assert listed_after_auto.status_code == 200
    auto_col = next(c for c in listed_after_auto.json() if c["id"] == auto_id)
    assert len(auto_col["items"]) == 3
    assert auto_col["artifacts"][0]["status"] == "ready"
    assert auto_col["artifacts"][0]["export_options"]["platform"] == "tiktok"
    assert auto_col["artifacts"][0]["export_options"]["resolution"] == "1080x1920@30fps"

    # Inline viewing & per-artifact deletion
    poster_art = next(a for a in artifacts if a["export_format"] == "story_9x16_png")
    inline_art = await client.get(f"{poster_art['download_url']}&inline=true")
    assert inline_art.status_code == 200
    assert inline_art.headers["content-disposition"].startswith("inline;")

    del_art_denied = await client.delete(
        f"/api/v1/highlights/artifacts/{poster_art['id']}",
        headers=viewer_headers,
    )
    assert del_art_denied.status_code == 403

    del_art_ok = await client.delete(
        f"/api/v1/highlights/artifacts/{poster_art['id']}",
        headers=owner_headers,
    )
    assert del_art_ok.status_code == 204
    remaining = (
        await client.get(f"/api/v1/highlights/trips/{trip_id}", headers=owner_headers)
    ).json()
    col_after_del = next(c for c in remaining if c["id"] == col_id)
    assert len(col_after_del["artifacts"]) == 3

    # Delete highlight collection
    del_res = await client.delete(f"/api/v1/highlights/{col_id}", headers=owner_headers)
    assert del_res.status_code == 204


@pytest.mark.asyncio
async def test_sharing_privacy_acls_public_slug_and_explore(client: AsyncClient) -> None:
    owner_headers, viewer_headers, trip_id, media_ids, _stops = await _create_trip_with_stops(
        client
    )

    # Create 1 highlight so public bundle includes highlights
    await client.post(
        f"/api/v1/highlights/trips/{trip_id}",
        headers=owner_headers,
        json={
            "title": "Public Reel",
            "theme": "clean_editorial",
            "items": [{"media_id": media_ids[0]}],
        },
    )

    # Default sharing settings -> group
    initial = await client.get(f"/api/v1/sharing/trips/{trip_id}", headers=viewer_headers)
    assert initial.status_code == 200
    assert initial.json()["visibility"] == "group"

    # Viewer cannot mutate privacy settings
    viewer_patch = await client.patch(
        f"/api/v1/sharing/trips/{trip_id}",
        headers=viewer_headers,
        json={"visibility": "public"},
    )
    assert viewer_patch.status_code == 403

    # Private trip with slug must NOT be publicly accessible or listed in Explore
    priv_patch = await client.patch(
        f"/api/v1/sharing/trips/{trip_id}",
        headers=owner_headers,
        json={"visibility": "private", "share_slug": "kyoto-autumn-story"},
    )
    assert priv_patch.status_code == 200
    assert (await client.get("/api/v1/sharing/public/kyoto-autumn-story")).status_code == 404
    assert (await client.get("/api/v1/sharing/explore")).json() == []

    # Publish publicly with downloads disabled
    pub_patch = await client.patch(
        f"/api/v1/sharing/trips/{trip_id}",
        headers=owner_headers,
        json={
            "visibility": "public",
            "allow_downloads": False,
            "og_title": "Maya's Kyoto Story",
            "og_description": "Three serene days exploring Kyoto and Nara.",
        },
    )
    assert pub_patch.status_code == 200
    assert pub_patch.json()["published_at"] is not None

    explore_res = await client.get("/api/v1/sharing/explore")
    assert explore_res.status_code == 200
    cards = explore_res.json()
    assert len(cards) == 1
    assert cards[0]["share_slug"] == "kyoto-autumn-story"
    assert cards[0]["stop_count"] == 3
    assert cards[0]["photo_count"] == 3

    bundle_res = await client.get("/api/v1/sharing/public/kyoto-autumn-story")
    assert bundle_res.status_code == 200
    bundle = bundle_res.json()
    assert bundle["share"]["og_title"] == "Maya's Kyoto Story"
    assert len(bundle["timeline"]["stops"]) == 3
    assert len(bundle["highlights"]) == 1
    assert all(m["original_url"] == "" for m in bundle["media"])

    # Public ZIP blocked when allow_downloads is false
    blocked_zip = await client.post(
        "/api/v1/sharing/public/kyoto-autumn-story/download-zip",
        json={"media_ids": [media_ids[0]], "include_tagged": True},
    )
    assert blocked_zip.status_code == 403

    # Enable downloads -> public ZIP succeeds cleanly
    await client.patch(
        f"/api/v1/sharing/trips/{trip_id}",
        headers=owner_headers,
        json={"allow_downloads": True},
    )
    zip_res = await client.post(
        "/api/v1/sharing/public/kyoto-autumn-story/download-zip",
        json={"media_ids": [media_ids[0], media_ids[1]], "include_tagged": True},
    )
    assert zip_res.status_code == 200
    with zipfile.ZipFile(io.BytesIO(zip_res.content)) as zf:
        assert sorted(zf.namelist()) == ["kyoto_1.webp", "kyoto_2.webp"]

    # Selective World Sharing: only share 2 of the 3 photos publicly
    await client.patch(
        f"/api/v1/sharing/trips/{trip_id}",
        headers=owner_headers,
        json={"shared_media_ids": [media_ids[0], media_ids[2]]},
    )
    filtered_bundle = (await client.get("/api/v1/sharing/public/kyoto-autumn-story")).json()
    assert [m["id"] for m in filtered_bundle["media"]] == [media_ids[0], media_ids[2]]
    assert len(filtered_bundle["timeline"]["stops"]) == 2
    assert len(filtered_bundle["playback"]["stops"]) == 2

    # Unshared photo cannot be downloaded from the public ZIP endpoint
    unshared_zip = await client.post(
        "/api/v1/sharing/public/kyoto-autumn-story/download-zip",
        json={"media_ids": [media_ids[1]], "include_tagged": True},
    )
    assert unshared_zip.status_code == 403

    # Second trip cannot reuse an active slug
    trip2_res = await client.post(
        "/api/v1/trips",
        headers=owner_headers,
        json={"title": "Second Trip", "default_timezone": "UTC"},
    )
    trip2_id = trip2_res.json()["trip"]["id"]
    dup_slug = await client.patch(
        f"/api/v1/sharing/trips/{trip2_id}",
        headers=owner_headers,
        json={"visibility": "public", "share_slug": "kyoto-autumn-story"},
    )
    assert dup_slug.status_code == 409
