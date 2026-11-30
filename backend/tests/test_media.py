"""Phase 2 tests for media upload, EXIF/HEIC/WebP pipeline, dedup, rescue, and trip cover."""

import io
import json
import zipfile
from fractions import Fraction

import pytest
from httpx import AsyncClient
from PIL import ExifTags, Image, ImageDraw
from pillow_heif import register_heif_opener

from app.domains.media.dependencies import get_place_geocoder
from app.domains.media.schemas import PlaceSearchResult
from app.domains.media.service import NominatimPlaceGeocoder
from app.main import app

register_heif_opener()


def _create_patterned_image(
    width: int = 800,
    height: int = 600,
    seed_shift: int = 0,
) -> Image.Image:
    img = Image.new("RGB", (width, height), color=(245, 240, 230))
    draw = ImageDraw.Draw(img)
    draw.rectangle([40 + seed_shift, 40, 360 + seed_shift, 280], fill=(194, 89, 63))
    draw.ellipse([380, 220, 720, 520], fill=(63, 106, 88))
    draw.line([(0, 0), (width, height)], fill=(28, 25, 23), width=12)
    return img


def _make_jpeg_with_exif(
    width: int = 800,
    height: int = 600,
    *,
    with_gps: bool = True,
    with_datetime: bool = True,
    seed_shift: int = 0,
) -> bytes:
    img = _create_patterned_image(width, height, seed_shift=seed_shift)
    exif = Image.Exif()
    exif[271] = "Fujifilm"
    exif[272] = "X-T5"

    if with_datetime:
        exif_ifd = exif.get_ifd(ExifTags.IFD.Exif)
        exif_ifd[36867] = "2026:11:10 14:30:00"
        exif_ifd[36881] = "+09:00"

    if with_gps:
        gps_ifd = exif.get_ifd(ExifTags.IFD.GPSInfo)
        gps_ifd[1] = "N"
        gps_ifd[2] = (Fraction(35, 1), Fraction(0, 1), Fraction(4176, 100))
        gps_ifd[3] = "E"
        gps_ifd[4] = (Fraction(135, 1), Fraction(46, 1), Fraction(516, 100))

    buf = io.BytesIO()
    img.save(buf, format="JPEG", exif=exif, quality=92)
    return buf.getvalue()


def _make_heic_bytes() -> bytes:
    img = _create_patterned_image(640, 480, seed_shift=60)
    buf = io.BytesIO()
    img.save(buf, format="HEIF")
    return buf.getvalue()


def _make_plain_png_bytes() -> bytes:
    img = Image.new("RGBA", (300, 300), color=(90, 140, 200, 255))
    buf = io.BytesIO()
    img.save(buf, format="PNG")
    return buf.getvalue()


async def _register_and_create_trip(
    client: AsyncClient,
    email: str = "mediaowner@triptale.app",
) -> tuple[str, str]:
    reg = await client.post(
        "/api/v1/auth/register",
        json={"email": email, "password": "strong-password-123", "display_name": "Media Owner"},
    )
    assert reg.status_code == 201
    token = reg.json()["tokens"]["access_token"]
    headers = {"Authorization": f"Bearer {token}"}
    trip = await client.post(
        "/api/v1/trips",
        headers=headers,
        json={"title": "Kyoto Story", "default_timezone": "Asia/Tokyo"},
    )
    assert trip.status_code == 201
    return token, trip.json()["trip"]["id"]


@pytest.mark.asyncio
async def test_upload_exif_heic_variants_and_signed_urls(client: AsyncClient) -> None:
    token, trip_id = await _register_and_create_trip(client)
    headers = {"Authorization": f"Bearer {token}"}

    jpg_bytes = _make_jpeg_with_exif(with_gps=True, with_datetime=True)
    heic_bytes = _make_heic_bytes()
    png_bytes = _make_plain_png_bytes()

    upload_resp = await client.post(
        f"/api/v1/media/trips/{trip_id}/upload",
        headers=headers,
        files=[
            ("files", ("kyoto.jpg", jpg_bytes, "image/jpeg")),
            ("files", ("iphone.heic", heic_bytes, "image/heic")),
            ("files", ("whatsapp.png", png_bytes, "image/png")),
        ],
    )
    assert upload_resp.status_code == 201

    list_resp = await client.get(f"/api/v1/media/trips/{trip_id}", headers=headers)
    assert list_resp.status_code == 200
    items = list_resp.json()
    assert len(items) == 3

    by_name = {item["original_filename"]: item for item in items}

    kyoto = by_name["kyoto.jpg"]
    assert kyoto["processing_status"] == "ready"
    assert kyoto["rescue_status"] == "placed"
    assert kyoto["media_type"] == "photo"
    assert kyoto["captured_at_utc"] is not None
    assert kyoto["captured_tz_offset_minutes"] == 540
    assert abs(kyoto["latitude"] - 35.0116) < 0.001
    assert abs(kyoto["longitude"] - 135.7681) < 0.001
    assert kyoto["exif_raw"]["make"] == "Fujifilm"
    assert kyoto["thumb_url"] is not None
    assert kyoto["display_url"] is not None

    iphone = by_name["iphone.heic"]
    assert iphone["processing_status"] == "ready"
    assert iphone["rescue_status"] == "needs_both"
    assert iphone["thumb_url"] is not None

    whatsapp = by_name["whatsapp.png"]
    assert whatsapp["processing_status"] == "ready"
    assert whatsapp["rescue_status"] == "needs_both"

    # Signed URLs work without Authorization header (for <img> rendering), tampered fails 403.
    thumb_get = await client.get(kyoto["thumb_url"])
    assert thumb_get.status_code == 200
    assert thumb_get.headers["content-type"] == "image/webp"

    tampered = kyoto["thumb_url"][:-4] + "0000"
    assert (await client.get(tampered)).status_code == 403

    # Original bytes preserved identically.
    orig_get = await client.get(kyoto["original_url"])
    assert orig_get.status_code == 200
    assert orig_get.content == jpg_bytes

    # Unsupported file rejected cleanly.
    bad_upload = await client.post(
        f"/api/v1/media/trips/{trip_id}/upload",
        headers=headers,
        files=[("files", ("notes.txt", b"hello", "text/plain"))],
    )
    assert bad_upload.status_code == 422


@pytest.mark.asyncio
async def test_exact_and_near_duplicate_detection_and_resolution(client: AsyncClient) -> None:
    token, trip_id = await _register_and_create_trip(client, "dedup@triptale.app")
    headers = {"Authorization": f"Bearer {token}"}

    original_jpg = _make_jpeg_with_exif(width=1000, height=750, with_gps=True, with_datetime=True)
    # Near-duplicate: resized & re-encoded version of the same patterned scene.
    resized_img = Image.open(io.BytesIO(original_jpg)).resize((500, 375), Image.Resampling.LANCZOS)
    near_buf = io.BytesIO()
    resized_img.save(near_buf, format="JPEG", quality=72)
    near_jpg = near_buf.getvalue()

    first = await client.post(
        f"/api/v1/media/trips/{trip_id}/upload",
        headers=headers,
        files=[("files", ("scene1.jpg", original_jpg, "image/jpeg"))],
    )
    assert first.status_code == 201

    second = await client.post(
        f"/api/v1/media/trips/{trip_id}/upload",
        headers=headers,
        files=[
            ("files", ("scene1_exact.jpg", original_jpg, "image/jpeg")),
            ("files", ("scene1_near.jpg", near_jpg, "image/jpeg")),
        ],
    )
    assert second.status_code == 201

    all_items = (await client.get(f"/api/v1/media/trips/{trip_id}", headers=headers)).json()
    by_name = {i["original_filename"]: i for i in all_items}

    exact = by_name["scene1_exact.jpg"]
    assert exact["is_hidden"] is True
    assert exact["duplicate_of_id"] == by_name["scene1.jpg"]["id"]
    assert exact["duplicate_kind"] == "exact"

    near = by_name["scene1_near.jpg"]
    assert near["is_hidden"] is True
    assert near["duplicate_of_id"] == by_name["scene1.jpg"]["id"]
    assert near["duplicate_kind"] == "near"

    # Keep the near-duplicate, remove the exact duplicate.
    keep_resp = await client.post(
        f"/api/v1/media/{near['id']}/duplicate-decision",
        headers=headers,
        json={"action": "keep"},
    )
    assert keep_resp.status_code == 200
    assert keep_resp.json()["is_hidden"] is False
    assert keep_resp.json()["duplicate_of_id"] is None

    skip_resp = await client.post(
        f"/api/v1/media/{exact['id']}/duplicate-decision",
        headers=headers,
        json={"action": "skip"},
    )
    assert skip_resp.status_code == 200

    visible_only = (
        await client.get(f"/api/v1/media/trips/{trip_id}?include_hidden=false", headers=headers)
    ).json()
    assert len(visible_only) == 2


@pytest.mark.asyncio
async def test_auto_remove_duplicates_skips_exact_and_near_duplicates(client: AsyncClient) -> None:
    token, trip_id = await _register_and_create_trip(client, "autodedup@triptale.app")
    headers = {"Authorization": f"Bearer {token}"}

    original_jpg = _make_jpeg_with_exif(width=1000, height=750, with_gps=True, with_datetime=True)
    resized_img = Image.open(io.BytesIO(original_jpg)).resize((500, 375), Image.Resampling.LANCZOS)
    near_buf = io.BytesIO()
    resized_img.save(near_buf, format="JPEG", quality=72)
    near_jpg = near_buf.getvalue()

    first = await client.post(
        f"/api/v1/media/trips/{trip_id}/upload",
        headers=headers,
        files=[("files", ("scene_orig.jpg", original_jpg, "image/jpeg"))],
        data={"auto_remove_duplicates": "true"},
    )
    assert first.status_code == 201
    assert first.json()["removed_duplicate_count"] == 0

    second = await client.post(
        f"/api/v1/media/trips/{trip_id}/upload",
        headers=headers,
        files=[
            ("files", ("scene_exact.jpg", original_jpg, "image/jpeg")),
            ("files", ("scene_near.jpg", near_jpg, "image/jpeg")),
        ],
        data={"auto_remove_duplicates": "true"},
    )
    assert second.status_code == 201
    second_data = second.json()
    assert second_data["removed_duplicate_count"] >= 1
    assert second_data["duplicate_count"] == 0

    all_items = (await client.get(f"/api/v1/media/trips/{trip_id}", headers=headers)).json()
    assert [i["original_filename"] for i in all_items] == ["scene_orig.jpg"]


@pytest.mark.asyncio
async def test_data_saver_metadata_rescue_tray_cover_and_rbac(client: AsyncClient) -> None:
    owner_token, trip_id = await _register_and_create_trip(client, "lead@triptale.app")
    owner_headers = {"Authorization": f"Bearer {owner_token}"}

    # Register a viewer and a contributor via invites.
    viewer_reg = await client.post(
        "/api/v1/auth/register",
        json={"email": "viewer@triptale.app", "password": "password1234", "display_name": "Viewer"},
    )
    viewer_headers = {"Authorization": f"Bearer {viewer_reg.json()['tokens']['access_token']}"}
    v_inv = await client.post(
        f"/api/v1/trips/{trip_id}/invites",
        headers=owner_headers,
        json={"role": "viewer"},
    )
    await client.post(
        f"/api/v1/trips/invites/{v_inv.json()['code']}/accept",
        headers=viewer_headers,
    )

    contrib_reg = await client.post(
        "/api/v1/auth/register",
        json={
            "email": "contrib@triptale.app",
            "password": "password1234",
            "display_name": "Contributor",
        },
    )
    contrib_headers = {"Authorization": f"Bearer {contrib_reg.json()['tokens']['access_token']}"}
    c_inv = await client.post(
        f"/api/v1/trips/{trip_id}/invites",
        headers=owner_headers,
        json={"role": "contributor"},
    )
    await client.post(
        f"/api/v1/trips/invites/{c_inv.json()['code']}/accept",
        headers=contrib_headers,
    )

    # Viewer cannot upload media.
    plain_png = _make_plain_png_bytes()
    viewer_upload = await client.post(
        f"/api/v1/media/trips/{trip_id}/upload",
        headers=viewer_headers,
        files=[("files", ("blocked.png", plain_png, "image/png"))],
    )
    assert viewer_upload.status_code == 403

    # Upload with Data Saver client_metadata_json fallback + an EXIF-less photo for Rescue Tray.
    meta_json = json.dumps(
        [
            {
                "filename": "datasaver.webp",
                "captured_at_utc": "2026-11-11T08:15:00Z",
                "captured_tz_offset_minutes": 540,
                "latitude": 34.6851,
                "longitude": 135.8048,
            }
        ]
    )
    buf_webp = io.BytesIO()
    _create_patterned_image(400, 300).save(buf_webp, format="WEBP")
    webp_bytes = buf_webp.getvalue()

    up_resp = await client.post(
        f"/api/v1/media/trips/{trip_id}/upload",
        headers=owner_headers,
        files=[
            ("files", ("datasaver.webp", webp_bytes, "image/webp")),
            ("files", ("edited.png", plain_png, "image/png")),
        ],
        data={"client_metadata_json": meta_json},
    )
    assert up_resp.status_code == 201

    items = (await client.get(f"/api/v1/media/trips/{trip_id}", headers=owner_headers)).json()
    by_name = {i["original_filename"]: i for i in items}
    assert by_name["datasaver.webp"]["rescue_status"] == "placed"
    assert abs(by_name["datasaver.webp"]["latitude"] - 34.6851) < 0.0001

    edited = by_name["edited.png"]
    assert edited["rescue_status"] == "needs_both"

    # Batch rescue assigns date + coordinates to edited.png.
    rescue_resp = await client.post(
        f"/api/v1/media/trips/{trip_id}/rescue/batch",
        headers=contrib_headers,
        json={
            "media_ids": [edited["id"]],
            "captured_at_utc": "2026-11-12T10:00:00Z",
            "captured_tz_offset_minutes": 540,
            "latitude": 35.0,
            "longitude": 135.7,
        },
    )
    assert rescue_resp.status_code == 200
    assert rescue_resp.json()[0]["rescue_status"] == "placed"

    # Contributor cannot set trip cover; owner can.
    assert (
        await client.post(
            f"/api/v1/media/{edited['id']}/set-cover",
            headers=contrib_headers,
        )
    ).status_code == 403

    cover_resp = await client.post(
        f"/api/v1/media/{edited['id']}/set-cover",
        headers=owner_headers,
    )
    assert cover_resp.status_code == 200
    assert cover_resp.json()["trip"]["cover_media_id"] == edited["id"]
    assert cover_resp.json()["trip"]["cover_display_url"] is not None
    assert cover_resp.json()["trip"]["cover_thumb_url"] is not None

    # Contributor cannot delete owner's photo; owner deleting cover photo clears trip cover.
    assert (
        await client.delete(f"/api/v1/media/{edited['id']}", headers=contrib_headers)
    ).status_code == 403

    del_resp = await client.delete(f"/api/v1/media/{edited['id']}", headers=owner_headers)
    assert del_resp.status_code == 204
    trip_after = (await client.get(f"/api/v1/trips/{trip_id}", headers=owner_headers)).json()
    assert trip_after["trip"]["cover_media_id"] is None


@pytest.mark.asyncio
async def test_exif_null_bytes_bytes_gps_refs_and_zero_rationals(client: AsyncClient) -> None:
    token, trip_id = await _register_and_create_trip(client, "exif_edge@triptale.app")
    headers = {"Authorization": f"Bearer {token}"}

    img = _create_patterned_image(640, 480)
    exif = Image.Exif()
    exif[271] = "Xiaomi\x00\x00"
    exif[272] = "Mi 14\x00"
    exif_ifd = exif.get_ifd(ExifTags.IFD.Exif)
    exif_ifd[36867] = "2026:11:15 10:20:30\x00"
    exif_ifd[33434] = 0.0

    gps_ifd = exif.get_ifd(ExifTags.IFD.GPSInfo)
    gps_ifd[1] = "S\x00"
    gps_ifd[2] = (Fraction(33, 1), Fraction(52, 1), Fraction(48, 1))
    gps_ifd[3] = "W\x00"
    gps_ifd[4] = (Fraction(151, 1), Fraction(12, 1), Fraction(36, 1))

    buf = io.BytesIO()
    img.save(buf, format="JPEG", exif=exif)

    up = await client.post(
        f"/api/v1/media/trips/{trip_id}/upload",
        headers=headers,
        files=[("files", ("sydney_style.jpg", buf.getvalue(), "image/jpeg"))],
    )
    assert up.status_code == 201

    items = (await client.get(f"/api/v1/media/trips/{trip_id}", headers=headers)).json()
    assert len(items) == 1
    item = items[0]
    assert item["processing_status"] == "ready"
    assert item["rescue_status"] == "placed"
    assert item["exif_raw"]["make"] == "Xiaomi"
    assert item["exif_raw"]["model"] == "Mi 14"
    assert item["latitude"] < 0
    assert item["longitude"] < 0


@pytest.mark.asyncio
async def test_batch_delete_streaming_zip_and_place_search(client: AsyncClient) -> None:
    class FakeGeocoder:
        async def search(self, query: str) -> list[PlaceSearchResult]:
            return [
                PlaceSearchResult(
                    display_name="Kiyomizu-dera, Kyoto, Japan",
                    name="Kiyomizu-dera",
                    latitude=34.9949,
                    longitude=135.7850,
                    category="temple",
                    country="Japan",
                )
            ]

    app.dependency_overrides[get_place_geocoder] = lambda: FakeGeocoder()

    owner_token, trip_id = await _register_and_create_trip(client, "bulk@triptale.app")
    owner_headers = {"Authorization": f"Bearer {owner_token}"}

    search_resp = await client.get("/api/v1/media/places/search?q=Kiyomizu", headers=owner_headers)
    assert search_resp.status_code == 200
    assert search_resp.json()[0]["name"] == "Kiyomizu-dera"

    img1 = _make_jpeg_with_exif(seed_shift=0)
    img2 = _make_jpeg_with_exif(seed_shift=120)
    up = await client.post(
        f"/api/v1/media/trips/{trip_id}/upload",
        headers=owner_headers,
        files=[
            ("files", ("photo.jpg", img1, "image/jpeg")),
            ("files", ("photo.jpg", img2, "image/jpeg")),
        ],
    )
    assert up.status_code == 201

    items = (await client.get(f"/api/v1/media/trips/{trip_id}", headers=owner_headers)).json()
    ids = [i["id"] for i in items]
    assert len(ids) == 2

    # Set first photo as cover, then verify ZIP download contains both uniquely named files.
    await client.post(f"/api/v1/media/{ids[0]}/set-cover", headers=owner_headers)
    zip_resp = await client.post(
        f"/api/v1/media/trips/{trip_id}/download-zip",
        headers=owner_headers,
        json={"media_ids": ids},
    )
    assert zip_resp.status_code == 200
    assert zip_resp.headers["content-type"] == "application/zip"

    with zipfile.ZipFile(io.BytesIO(zip_resp.content)) as zf:
        names = sorted(zf.namelist())
        assert names == ["photo.jpg", "photo_1.jpg"]

    # Batch delete removes both and clears cover_media_id.
    del_resp = await client.post(
        f"/api/v1/media/trips/{trip_id}/delete-batch",
        headers=owner_headers,
        json={"media_ids": ids},
    )
    assert del_resp.status_code == 200
    assert del_resp.json()["deleted_count"] == 2

    remaining = (await client.get(f"/api/v1/media/trips/{trip_id}", headers=owner_headers)).json()
    assert remaining == []
    trip_after = (await client.get(f"/api/v1/trips/{trip_id}", headers=owner_headers)).json()
    assert trip_after["trip"]["cover_media_id"] is None


@pytest.mark.asyncio
async def test_reverse_geocode_and_auto_place_name(client: AsyncClient) -> None:
    # Requires authentication
    unauth = await client.get("/api/v1/media/places/reverse?lat=35.0116&lon=135.7681")
    assert unauth.status_code == 401

    owner_token, trip_id = await _register_and_create_trip(client, "places@triptale.app")
    owner_headers = {"Authorization": f"Bearer {owner_token}"}

    rev_resp = await client.get(
        "/api/v1/media/places/reverse?lat=35.0116&lon=135.7681",
        headers=owner_headers,
    )
    assert rev_resp.status_code == 200
    rev_data = rev_resp.json()
    assert rev_data["place_name"] == "Kyoto, Japan"
    assert rev_data["latitude"] == pytest.approx(35.0116)
    assert rev_data["longitude"] == pytest.approx(135.7681)

    gps_img = _make_jpeg_with_exif(with_gps=True, with_datetime=True, seed_shift=15)
    no_gps_img = _make_jpeg_with_exif(with_gps=False, with_datetime=True, seed_shift=45)

    up = await client.post(
        f"/api/v1/media/trips/{trip_id}/upload",
        headers=owner_headers,
        files=[
            ("files", ("with_gps.jpg", gps_img, "image/jpeg")),
            ("files", ("no_gps.jpg", no_gps_img, "image/jpeg")),
        ],
    )
    assert up.status_code == 201
    uploaded = (await client.get(f"/api/v1/media/trips/{trip_id}", headers=owner_headers)).json()
    gps_item = next(i for i in uploaded if i["original_filename"] == "with_gps.jpg")
    no_gps_item = next(i for i in uploaded if i["original_filename"] == "no_gps.jpg")

    assert gps_item["place_name"] == "Kyoto, Japan"
    assert no_gps_item["place_name"] is None

    # Rescue without explicit place_name should auto-resolve from coordinates
    rescue = await client.post(
        f"/api/v1/media/trips/{trip_id}/rescue/batch",
        headers=owner_headers,
        json={
            "media_ids": [no_gps_item["id"]],
            "latitude": 35.6762,
            "longitude": 139.6503,
        },
    )
    assert rescue.status_code == 200
    assert rescue.json()[0]["place_name"] == "Kyoto, Japan"

    # Explicit place_name on PATCH overrides reverse geocoding
    patch = await client.patch(
        f"/api/v1/media/{no_gps_item['id']}",
        headers=owner_headers,
        json={
            "latitude": 48.8566,
            "longitude": 2.3522,
            "place_name": "Eiffel Tower, Paris",
        },
    )
    assert patch.status_code == 200
    assert patch.json()["place_name"] == "Eiffel Tower, Paris"


def test_nominatim_short_place_prefers_english_and_neighborhood() -> None:
    bengaluru_suburb = {
        "name": "",
        "address": {
            "road": "100 Feet Road",
            "suburb": "Indiranagar",
            "city": "Bengaluru",
            "state": "Karnataka",
            "country": "India",
        },
    }
    assert NominatimPlaceGeocoder._format_short_place(bengaluru_suburb) == "Indiranagar, Bengaluru"

    kyoto_landmark = {
        "name": "清水寺",
        "namedetails": {"name:en": "Kiyomizu-dera"},
        "address": {
            "tourism": "Kiyomizu-dera",
            "suburb": "Higashiyama Ward",
            "city": "Kyoto",
            "country": "Japan",
        },
    }
    assert (
        NominatimPlaceGeocoder._format_short_place(kyoto_landmark)
        == "Kiyomizu-dera, Higashiyama Ward, Kyoto"
    )

    untranslated_poi = {
        "name": "京都市役所",
        "address": {
            "suburb": "Nakagyo Ward",
            "city": "Kyoto",
            "country": "Japan",
        },
    }
    assert NominatimPlaceGeocoder._format_short_place(untranslated_poi) == "Nakagyo Ward, Kyoto"


def test_photon_fuzzy_parser_handles_typos_in_english() -> None:
    photon_features = [
        {
            "type": "Feature",
            "geometry": {"type": "Point", "coordinates": [77.6408, 12.9784]},
            "properties": {
                "name": "Toit Brewpub",
                "street": "100 Feet Road",
                "district": "Indiranagar",
                "city": "Bengaluru",
                "state": "Karnataka",
                "country": "India",
                "osm_value": "pub",
            },
        }
    ]
    parsed = NominatimPlaceGeocoder._parse_photon_features(photon_features, "indranagar bengalor")
    assert len(parsed) == 1
    assert parsed[0].name == "Toit Brewpub, Indiranagar, Bengaluru"
    assert parsed[0].country == "India"
