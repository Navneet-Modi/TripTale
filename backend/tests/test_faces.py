"""Tests for automatic OpenCV face analysis, similarity clustering, and person tagging sync."""

import io
import json

import pytest
from httpx import AsyncClient
from PIL import Image, ImageDraw

from app.domains.media.dependencies import get_face_engine
from app.domains.media.faces import DetectedFacePayload, compute_centroid, cosine_similarity
from app.main import app


def _make_marker_webp(marker: tuple[int, int, int], pattern_idx: int) -> bytes:
    img = Image.new("RGB", (240, 240), marker)
    draw = ImageDraw.Draw(img)
    # Distinct asymmetrical geometry per image so pHash does not flag them as near-duplicates,
    # while preserving pixel (5, 5) as `marker` for `_FakeFaceEngine`.
    if pattern_idx == 0:
        draw.rectangle([24, 24, 210, 110], fill=(30, 180, 120))
        draw.ellipse([140, 130, 220, 210], fill=(240, 220, 60))
    elif pattern_idx == 1:
        draw.polygon([(20, 210), (120, 30), (220, 210)], fill=(230, 160, 40))
        draw.rectangle([30, 30, 80, 180], fill=(20, 40, 90))
    else:
        draw.rectangle([100, 20, 220, 220], fill=(40, 200, 210))
        draw.line([(20, 20), (220, 220)], fill=(255, 255, 255), width=16)
    buf = io.BytesIO()
    img.save(buf, format="WEBP", quality=85)
    return buf.getvalue()


class _FakeFaceEngine:
    """Deterministic FaceEngine mapping photo average RGB color to synthetic SFace vectors."""

    async def detect_and_embed(self, image_bytes: bytes) -> list[DetectedFacePayload]:
        with Image.open(io.BytesIO(image_bytes)) as img:
            px = img.convert("RGB").getpixel((5, 5))
            r, g, b = int(px[0]), int(px[1]), int(px[2])

        crop = io.BytesIO()
        Image.new("RGB", (64, 64), (r, g, b)).save(crop, format="WEBP", quality=80)
        crop_bytes = crop.getvalue()

        # Red-tinted -> Person A; Blue-tinted -> Person B; Violet -> both A & B
        emb_a = [1.0, 0.0, 0.0] + [0.0] * 125
        emb_b = [0.0, 1.0, 0.0] + [0.0] * 125
        results: list[DetectedFacePayload] = []
        if r >= 180 and b < 120:
            results.append(
                DetectedFacePayload(
                    bbox_x=0.2,
                    bbox_y=0.2,
                    bbox_w=0.3,
                    bbox_h=0.35,
                    confidence=0.96,
                    embedding=emb_a,
                    crop_webp=crop_bytes,
                )
            )
        elif b >= 180 and r < 120:
            results.append(
                DetectedFacePayload(
                    bbox_x=0.3,
                    bbox_y=0.25,
                    bbox_w=0.28,
                    bbox_h=0.32,
                    confidence=0.92,
                    embedding=emb_b,
                    crop_webp=crop_bytes,
                )
            )
        elif r >= 180 and b >= 180:
            results.append(
                DetectedFacePayload(
                    bbox_x=0.1,
                    bbox_y=0.2,
                    bbox_w=0.25,
                    bbox_h=0.28,
                    confidence=0.94,
                    embedding=emb_a,
                    crop_webp=crop_bytes,
                )
            )
            results.append(
                DetectedFacePayload(
                    bbox_x=0.6,
                    bbox_y=0.2,
                    bbox_w=0.25,
                    bbox_h=0.28,
                    confidence=0.91,
                    embedding=emb_b,
                    crop_webp=crop_bytes,
                )
            )
        return results


def test_face_embedding_math() -> None:
    a = [1.0, 0.0, 0.0]
    b = [0.8, 0.6, 0.0]
    c = [0.0, 1.0, 0.0]
    assert cosine_similarity(a, a) == pytest.approx(1.0)
    assert cosine_similarity(a, c) == pytest.approx(0.0)
    centroid = compute_centroid([a, b])
    assert cosine_similarity(centroid, a) > 0.9


@pytest.mark.asyncio
async def test_face_clustering_naming_sync_and_merge(client: AsyncClient) -> None:
    app.dependency_overrides[get_face_engine] = lambda: _FakeFaceEngine()
    try:
        owner_res = await client.post(
            "/api/v1/auth/register",
            json={
                "email": "face_owner@triptale.app",
                "password": "password1234",
                "display_name": "Elena",
            },
        )
        owner_data = owner_res.json()
        owner_headers = {"Authorization": f"Bearer {owner_data['tokens']['access_token']}"}

        viewer_res = await client.post(
            "/api/v1/auth/register",
            json={
                "email": "face_viewer@triptale.app",
                "password": "password1234",
                "display_name": "Noah",
            },
        )
        viewer_data = viewer_res.json()
        viewer_id = viewer_data["user"]["id"]
        viewer_headers = {"Authorization": f"Bearer {viewer_data['tokens']['access_token']}"}

        trip_res = await client.post(
            "/api/v1/trips",
            headers=owner_headers,
            json={"title": "Face Discovery Trip", "default_timezone": "UTC"},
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

        # Upload 3 photos: red (A), blue (B), violet (A + B)
        files = [
            ("files", ("a_solo.webp", _make_marker_webp((220, 40, 40), 0), "image/webp")),
            ("files", ("b_solo.webp", _make_marker_webp((40, 40, 220), 1), "image/webp")),
            ("files", ("group.webp", _make_marker_webp((220, 40, 220), 2), "image/webp")),
        ]
        meta = [
            {"filename": "a_solo.webp", "latitude": 35.01, "longitude": 135.67},
            {"filename": "b_solo.webp", "latitude": 35.02, "longitude": 135.68},
            {"filename": "group.webp", "latitude": 35.03, "longitude": 135.69},
        ]
        up_res = await client.post(
            f"/api/v1/media/trips/{trip_id}/upload",
            headers=owner_headers,
            files=files,
            data={"client_metadata_json": json.dumps(meta)},
        )
        assert up_res.status_code == 201

        # Viewer cannot trigger face scan
        viewer_scan = await client.post(
            f"/api/v1/media/trips/{trip_id}/analyze-faces",
            headers=viewer_headers,
            json={"force_rescan": False},
        )
        assert viewer_scan.status_code == 403

        # Owner runs face clustering
        scan_res = await client.post(
            f"/api/v1/media/trips/{trip_id}/analyze-faces",
            headers=owner_headers,
            json={"force_rescan": False},
        )
        assert scan_res.status_code == 200
        scan_data = scan_res.json()
        assert scan_data["scanned_photos"] == 3
        assert scan_data["faces_detected"] == 4
        clusters = scan_data["clusters"]
        assert len(clusters) == 2
        assert all(c["photo_count"] == 2 for c in clusters)
        assert all(c["avatar_url"] for c in clusters)

        # Signed face crop URL renders cleanly without bearer header; invalid sig fails
        crop_url = clusters[0]["avatar_url"]
        crop_ok = await client.get(crop_url)
        assert crop_ok.status_code == 200
        assert crop_ok.headers["content-type"] == "image/webp"

        crop_bad = await client.get(
            f"/api/v1/media/faces/{clusters[0]['representative_face_id']}/crop?exp=9999999999&sig=bad"
        )
        assert crop_bad.status_code == 403

        # Name cluster[0] -> links to Noah (`viewer_id`) and auto-tags photos in that cluster
        cluster_a_id = clusters[0]["id"]
        cluster_b_id = clusters[1]["id"]
        rename_res = await client.patch(
            f"/api/v1/media/trips/{trip_id}/face-clusters/{cluster_a_id}",
            headers=owner_headers,
            json={"user_id": viewer_id},
        )
        assert rename_res.status_code == 200
        named = next(c for c in rename_res.json() if c["id"] == cluster_a_id)
        assert named["user_id"] == viewer_id
        assert named["display_label"] == "Noah"

        # Story Lens for Noah returns the 2 photos automatically tagged via cluster naming
        story_media = await client.get(
            f"/api/v1/media/trips/{trip_id}?story_user_id={viewer_id}",
            headers=viewer_headers,
        )
        assert story_media.status_code == 200
        assert len(story_media.json()) == 2
        assert all(
            any(t["user_id"] == viewer_id for t in m["person_tags"]) for m in story_media.json()
        )

        # Merge cluster B into cluster A -> combined 3 distinct photos tagged with Noah
        merge_res = await client.post(
            f"/api/v1/media/trips/{trip_id}/face-clusters/merge",
            headers=owner_headers,
            json={"source_cluster_id": cluster_b_id, "target_cluster_id": cluster_a_id},
        )
        assert merge_res.status_code == 200
        merged_clusters = merge_res.json()
        assert len(merged_clusters) == 1
        assert merged_clusters[0]["photo_count"] == 3
        assert merged_clusters[0]["face_count"] == 4
    finally:
        app.dependency_overrides.pop(get_face_engine, None)


@pytest.mark.asyncio
async def test_face_clusters_sorted_by_frequency(client: AsyncClient) -> None:
    app.dependency_overrides[get_face_engine] = lambda: _FakeFaceEngine()
    try:
        owner_res = await client.post(
            "/api/v1/auth/register",
            json={
                "email": "freq_owner@triptale.app",
                "password": "password1234",
                "display_name": "Maya",
            },
        )
        owner_headers = {"Authorization": f"Bearer {owner_res.json()['tokens']['access_token']}"}
        trip_res = await client.post(
            "/api/v1/trips",
            headers=owner_headers,
            json={"title": "Face Frequency Trip", "default_timezone": "UTC"},
        )
        trip_id = trip_res.json()["trip"]["id"]

        # Person A (red) appears in 1 photo, Person B (blue) appears in 2 photos.
        files = [
            ("files", ("a_one.webp", _make_marker_webp((220, 40, 40), 0), "image/webp")),
            ("files", ("b_one.webp", _make_marker_webp((40, 40, 220), 1), "image/webp")),
            ("files", ("b_two.webp", _make_marker_webp((40, 40, 220), 2), "image/webp")),
        ]
        up_res = await client.post(
            f"/api/v1/media/trips/{trip_id}/upload",
            headers=owner_headers,
            files=files,
        )
        assert up_res.status_code == 201

        scan_res = await client.post(
            f"/api/v1/media/trips/{trip_id}/analyze-faces",
            headers=owner_headers,
            json={"force_rescan": False},
        )
        assert scan_res.status_code == 200
        clusters = scan_res.json()["clusters"]
        assert len(clusters) == 2
        assert [c["photo_count"] for c in clusters] == [2, 1]

        listed = await client.get(
            f"/api/v1/media/trips/{trip_id}/face-clusters",
            headers=owner_headers,
        )
        assert listed.status_code == 200
        assert [c["photo_count"] for c in listed.json()] == [2, 1]
    finally:
        app.dependency_overrides.pop(get_face_engine, None)
