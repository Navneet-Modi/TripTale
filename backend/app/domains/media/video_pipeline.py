"""Video decoding, FFmpeg metadata/ISO-6709 GPS extraction, poster/thumb WebP & 720p MP4."""

from __future__ import annotations

import logging
import math
import re
import subprocess
import tempfile
from dataclasses import dataclass
from datetime import UTC, datetime
from pathlib import Path
from typing import Any

import cv2
import imagehash
import imageio_ffmpeg
from PIL import Image

from app.domains.media.pipeline import (
    DISPLAY_MAX_DIMENSION,
    THUMB_MAX_DIMENSION,
    ClientExifHint,
    VariantArtifact,
    _encode_webp_variant,
    compute_rescue_status,
)

logger = logging.getLogger(__name__)

ALLOWED_VIDEO_EXTENSIONS = {".mp4", ".mov", ".m4v", ".webm"}
VIDEO_CONTENT_TYPE_TO_EXT = {
    "video/mp4": ".mp4",
    "video/quicktime": ".mov",
    "video/x-m4v": ".m4v",
    "video/webm": ".webm",
}
VIDEO_MAX_UPLOAD_BYTES = 200 * 1024 * 1024

_ISO6709_RE = re.compile(r"([+-]\d+(?:\.\d+)?)([+-]\d+(?:\.\d+)?)")
_DURATION_RE = re.compile(r"Duration:\s*(\d+):(\d+):(\d+(?:\.\d+)?)")
_CREATION_TIME_RE = re.compile(r"creation_time\s*:\s*([^\r\n]+)", re.IGNORECASE)
_LOCATION_LINE_RE = re.compile(
    r"(?:location|com\.apple\.quicktime\.location\.ISO6709)\s*:\s*([^\r\n]+)",
    re.IGNORECASE,
)


@dataclass(frozen=True)
class ProcessedVideo:
    """Full output of the video ingestion pipeline."""

    width: int
    height: int
    duration_seconds: float
    perceptual_hash: str
    captured_at_utc: datetime | None
    captured_tz_offset_minutes: int | None
    latitude: float | None
    longitude: float | None
    rescue_status: str
    exif_raw: dict[str, Any]
    display_variant: VariantArtifact
    thumb_variant: VariantArtifact
    poster_variant: VariantArtifact
    transcoded_720p_data: bytes | None
    transcoded_720p_width: int
    transcoded_720p_height: int


def detect_video_extension(filename: str, content_type: str | None, data: bytes) -> str | None:
    """Detect supported video container via extension, MIME, or container magic signature."""
    ext = Path(filename).suffix.lower()
    if ext in ALLOWED_VIDEO_EXTENSIONS:
        return ext
    if content_type and content_type.lower() in VIDEO_CONTENT_TYPE_TO_EXT:
        return VIDEO_CONTENT_TYPE_TO_EXT[content_type.lower()]
    if len(data) >= 12 and data[4:8] == b"ftyp":
        major = data[8:12]
        return ".mov" if major == b"qt  " else ".mp4"
    if len(data) >= 4 and data[:4] == b"\x1a\x45\xdf\xa3":
        return ".webm"
    return None


def _parse_iso6709(raw: str) -> tuple[float | None, float | None]:
    match = _ISO6709_RE.search(raw.strip())
    if not match:
        return None, None
    try:
        lat = round(float(match.group(1)), 7)
        lon = round(float(match.group(2)), 7)
    except ValueError:
        return None, None
    if not (-90.0 <= lat <= 90.0 and -180.0 <= lon <= 180.0):
        return None, None
    return lat, lon


def _parse_creation_time(raw: str) -> datetime | None:
    clean = raw.strip().replace("Z", "+00:00")
    try:
        dt = datetime.fromisoformat(clean)
        if dt.tzinfo is None:
            dt = dt.replace(tzinfo=UTC)
        return dt.astimezone(UTC)
    except ValueError:
        return None


def _probe_ffmpeg_metadata(
    input_path: Path,
) -> tuple[float | None, datetime | None, tuple[float | None, float | None]]:
    ffmpeg_exe = imageio_ffmpeg.get_ffmpeg_exe()
    proc = subprocess.run(
        [ffmpeg_exe, "-i", str(input_path)],
        capture_output=True,
        text=True,
        check=False,
    )
    info = proc.stderr or ""
    duration_sec: float | None = None
    dur_m = _DURATION_RE.search(info)
    if dur_m:
        h, m, s = int(dur_m.group(1)), int(dur_m.group(2)), float(dur_m.group(3))
        duration_sec = round(h * 3600.0 + m * 60.0 + s, 2)

    captured_at: datetime | None = None
    ct_m = _CREATION_TIME_RE.search(info)
    if ct_m:
        captured_at = _parse_creation_time(ct_m.group(1))

    lat, lon = (None, None)
    loc_m = _LOCATION_LINE_RE.search(info)
    if loc_m:
        lat, lon = _parse_iso6709(loc_m.group(1))

    return duration_sec, captured_at, (lat, lon)


def extract_metadata_and_process_video(
    raw_bytes: bytes,
    *,
    filename: str = "clip.mp4",
    default_timezone: str = "UTC",
    client_hint: ClientExifHint | None = None,
    transcode_720p: bool = True,
) -> ProcessedVideo:
    """Decode video clip via OpenCV/FFmpeg, extract keyframe WebPs, pHash, and 720p MP4."""
    _ = default_timezone
    suffix = Path(filename).suffix.lower() or ".mp4"
    with tempfile.TemporaryDirectory(prefix="triptale_vid_in_") as tmp_dir:
        in_path = Path(tmp_dir) / f"input{suffix}"
        in_path.write_bytes(raw_bytes)

        cap = cv2.VideoCapture(str(in_path))
        try:
            if not cap.isOpened():
                raise ValueError("Unsupported or corrupted video file")
            orig_w = int(cap.get(cv2.CAP_PROP_FRAME_WIDTH))
            orig_h = int(cap.get(cv2.CAP_PROP_FRAME_HEIGHT))
            fps = float(cap.get(cv2.CAP_PROP_FPS) or 30.0)
            frame_count = int(cap.get(cv2.CAP_PROP_FRAME_COUNT))

            target_frame = min(max(0, frame_count - 1), max(0, int(frame_count * 0.25)))
            if target_frame > 0:
                cap.set(cv2.CAP_PROP_POS_FRAMES, target_frame)
            ok, bgr_frame = cap.read()
            if not ok or bgr_frame is None:
                cap.set(cv2.CAP_PROP_POS_FRAMES, 0)
                ok, bgr_frame = cap.read()
            if not ok or bgr_frame is None:
                raise ValueError("Video contains no decodable frames")
            rgb_frame = cv2.cvtColor(bgr_frame, cv2.COLOR_BGR2RGB)
        finally:
            cap.release()

        if orig_w <= 0 or orig_h <= 0:
            orig_h, orig_w = rgb_frame.shape[:2]

        ff_dur, ff_dt, (ff_lat, ff_lon) = _probe_ffmpeg_metadata(in_path)
        duration_sec = ff_dur or round(frame_count / max(1.0, fps), 2)
        duration_sec = max(0.1, duration_sec)

        captured_at_utc = ff_dt
        tz_offset = 0 if ff_dt is not None else None
        lat, lon = ff_lat, ff_lon

        if captured_at_utc is None and client_hint and client_hint.captured_at_utc is not None:
            captured_at_utc = client_hint.captured_at_utc
            tz_offset = client_hint.captured_tz_offset_minutes
        if (lat is None or lon is None) and client_hint:
            if (
                client_hint.latitude is not None
                and client_hint.longitude is not None
                and math.isfinite(client_hint.latitude)
                and math.isfinite(client_hint.longitude)
            ):
                lat = round(client_hint.latitude, 7)
                lon = round(client_hint.longitude, 7)

        hero_img = Image.fromarray(rgb_frame, mode="RGB")
        phash = str(imagehash.phash(hero_img))
        display_variant = _encode_webp_variant(
            hero_img, max_dimension=DISPLAY_MAX_DIMENSION, quality=84, variant_type="display"
        )
        thumb_variant = _encode_webp_variant(
            hero_img, max_dimension=THUMB_MAX_DIMENSION, quality=78, variant_type="thumb"
        )
        poster_variant = _encode_webp_variant(
            hero_img, max_dimension=1280, quality=82, variant_type="poster"
        )

        # Generate fast-start 720p H.264 MP4 playable smoothly across all browsers
        out_w = min(1280, orig_w)
        out_w = max(2, out_w - (out_w % 2))
        out_h = max(2, int(round(orig_h * (out_w / max(1, orig_w)))))
        out_h = out_h - (out_h % 2)
        transcoded_bytes: bytes | None = None
        if transcode_720p:
            out_mp4 = Path(tmp_dir) / "transcoded_720p.mp4"
            ffmpeg_exe = imageio_ffmpeg.get_ffmpeg_exe()
            cmd = [
                ffmpeg_exe,
                "-y",
                "-i",
                str(in_path),
                "-vf",
                f"scale={out_w}:{out_h}",
                "-c:v",
                "libx264",
                "-preset",
                "veryfast",
                "-crf",
                "24",
                "-pix_fmt",
                "yuv420p",
                "-c:a",
                "aac",
                "-b:a",
                "128k",
                "-movflags",
                "+faststart",
                str(out_mp4),
            ]
            proc = subprocess.run(cmd, capture_output=True, check=False, timeout=90)
            if proc.returncode == 0 and out_mp4.exists() and out_mp4.stat().st_size > 1000:
                transcoded_bytes = out_mp4.read_bytes()

    exif_raw: dict[str, Any] = {
        "media_kind": "video",
        "fps": round(fps, 2),
        "duration_seconds": duration_sec,
    }
    return ProcessedVideo(
        width=orig_w,
        height=orig_h,
        duration_seconds=duration_sec,
        perceptual_hash=phash,
        captured_at_utc=captured_at_utc,
        captured_tz_offset_minutes=tz_offset,
        latitude=lat,
        longitude=lon,
        rescue_status=compute_rescue_status(captured_at_utc, lat, lon),
        exif_raw=exif_raw,
        display_variant=display_variant,
        thumb_variant=thumb_variant,
        poster_variant=poster_variant,
        transcoded_720p_data=transcoded_bytes,
        transcoded_720p_width=out_w,
        transcoded_720p_height=out_h,
    )
