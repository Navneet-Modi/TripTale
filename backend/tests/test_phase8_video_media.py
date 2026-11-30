"""Phase 8 tests: native video clip ingestion, 720p transcode, Range streaming & mixed reels."""

from __future__ import annotations

import io
import json
import subprocess
import tempfile
from pathlib import Path

import imageio_ffmpeg
import numpy as np
import pytest
from httpx import AsyncClient
from PIL import Image


def _make_sample_mp4(width: int = 320, height: int = 240, seconds: float = 1.2) -> bytes:
    fps = 15
    total = int(round(fps * seconds))
    ffmpeg_exe = imageio_ffmpeg.get_ffmpeg_exe()
    with tempfile.TemporaryDirectory() as tmp_dir:
        out_path = Path(tmp_dir) / "sample.mp4"
        cmd = [
            ffmpeg_exe,
            "-y",
            "-f",
            "rawvideo",
            "-vcodec",
            "rawvideo",
            "-s",
            f"{width}x{height}",
            "-pix_fmt",
            "rgb24",
            "-r",
            str(fps),
            "-i",
            "-",
            "-c:v",
            "libx264",
            "-preset",
            "ultrafast",
            "-pix_fmt",
            "yuv420p",
            "-movflags",
            "+faststart",
            str(out_path),
        ]
        proc = subprocess.Popen(
            cmd, stdin=subprocess.PIPE, stdout=subprocess.DEVNULL, stderr=subprocess.PIPE
        )
        assert proc.stdin is not None
        for idx in range(total):
            frame = np.full((height, width, 3), 24, dtype=np.uint8)
            frame[:, :, 0] = (40 + idx * 10) % 250
            frame[:, :, 2] = 210
            proc.stdin.write(frame.tobytes())
        proc.stdin.close()
        ret = proc.wait(timeout=30)
        assert ret == 0 and out_path.exists()
        return out_path.read_bytes()


def _make_sample_webp() -> bytes:
    img = Image.new("RGB", (480, 360), (24, 96, 224))
    buf = io.BytesIO()
    img.save(buf, format="WEBP", quality=85)
    return buf.getvalue()


@pytest.mark.asyncio
async def test_video_clip_upload_range_streaming_and_mixed_reel(client: AsyncClient) -> None:
    reg = await client.post(
        "/api/v1/auth/register",
        json={
            "email": "p8_creator@triptale.app",
            "password": "password1234",
            "display_name": "Arjun",
        },
    )
    assert reg.status_code == 201
    headers = {"Authorization": f"Bearer {reg.json()['tokens']['access_token']}"}

    trip_res = await client.post(
        "/api/v1/trips",
        headers=headers,
        json={"title": "Coastal Drive Clips", "default_timezone": "Asia/Kolkata"},
    )
    assert trip_res.status_code == 201
    trip_id = trip_res.json()["trip"]["id"]

    mp4_bytes = _make_sample_mp4()
    webp_bytes = _make_sample_webp()
    meta = [
        {
            "filename": "wave_clip.mp4",
            "captured_at_utc": "2026-11-20T06:00:00Z",
            "latitude": 15.4909,
            "longitude": 73.8278,
            "place_name": "Panjim Jetty",
        },
        {
            "filename": "sunset.webp",
            "captured_at_utc": "2026-11-20T06:10:00Z",
            "latitude": 15.4915,
            "longitude": 73.8285,
            "place_name": "Miramar Shore",
        },
    ]

    up_res = await client.post(
        f"/api/v1/media/trips/{trip_id}/upload",
        headers=headers,
        files=[
            ("files", ("wave_clip.mp4", mp4_bytes, "video/mp4")),
            ("files", ("sunset.webp", webp_bytes, "image/webp")),
        ],
        data={"client_metadata_json": json.dumps(meta)},
    )
    assert up_res.status_code == 201
    listed = (await client.get(f"/api/v1/media/trips/{trip_id}", headers=headers)).json()
    vid_item = next(m for m in listed if m["original_filename"] == "wave_clip.mp4")
    img_item = next(m for m in listed if m["original_filename"] == "sunset.webp")

    assert vid_item["media_type"] == "video"
    assert vid_item["processing_status"] == "ready"
    assert vid_item["duration_seconds"] is not None and vid_item["duration_seconds"] >= 0.8
    assert vid_item["video_url"] is not None
    assert vid_item["thumb_url"] is not None
    assert vid_item["display_url"] is not None

    # Verify HTTP Range 206 byte-serving for video player seeking
    range_res = await client.get(
        vid_item["video_url"],
        headers={"Range": "bytes=0-255"},
    )
    assert range_res.status_code == 206
    assert range_res.headers["accept-ranges"] == "bytes"
    assert range_res.headers["content-range"].startswith("bytes 0-255/")
    assert len(range_res.content) == 256

    # Build timeline & verify playback marker propagates video fields
    tl = await client.post(
        f"/api/v1/timeline/trips/{trip_id}/build",
        headers=headers,
        json={"rebuild_mode": "preserve_manual", "auto_group_days": True},
    )
    assert tl.status_code == 200
    pb = (await client.get(f"/api/v1/timeline/trips/{trip_id}/playback", headers=headers)).json()
    markers = [mk for stop in pb["stops"] for mk in stop["markers"]]
    v_mk = next(mk for mk in markers if mk["media_id"] == vid_item["id"])
    assert v_mk["media_type"] == "video"
    assert v_mk["video_url"] == vid_item["video_url"]

    # Weave photo + video clip cleanly into a mixed 1080p Studio Reel
    col_res = await client.post(
        f"/api/v1/highlights/trips/{trip_id}",
        headers=headers,
        json={
            "title": "Mixed Reel Showcase",
            "theme": "clean_editorial",
            "items": [{"media_id": vid_item["id"]}, {"media_id": img_item["id"]}],
        },
    )
    assert col_res.status_code == 201
    col_id = col_res.json()["id"]

    exp = await client.post(
        f"/api/v1/highlights/{col_id}/exports",
        headers=headers,
        json={"export_format": "social_reel_mp4", "platform": "instagram_reels"},
    )
    assert exp.status_code == 202
    cols = (await client.get(f"/api/v1/highlights/trips/{trip_id}", headers=headers)).json()
    art = cols[0]["artifacts"][0]
    assert art["status"] == "ready"
    dl = await client.get(art["download_url"])
    assert dl.status_code == 200
    assert dl.headers["content-type"] == "video/mp4"
    assert b"ftyp" in dl.content[:64]
