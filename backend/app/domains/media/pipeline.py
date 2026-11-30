"""Photo decoding, EXIF extraction, HEIC conversion, WebP variants, and pHash pipeline."""

import io
import math
from dataclasses import dataclass
from datetime import UTC, datetime, timedelta, timezone
from typing import Any
from zoneinfo import ZoneInfo, ZoneInfoNotFoundError

import imagehash
from PIL import ExifTags, Image, ImageFile, ImageOps, UnidentifiedImageError
from pillow_heif import register_heif_opener

register_heif_opener()
ImageFile.LOAD_TRUNCATED_IMAGES = True

DISPLAY_MAX_DIMENSION = 1600
THUMB_MAX_DIMENSION = 480
PHASH_NEAR_DUPLICATE_THRESHOLD = 5

ALLOWED_IMAGE_EXTENSIONS = {".jpg", ".jpeg", ".png", ".webp", ".heic", ".heif"}


@dataclass(frozen=True)
class ClientExifHint:
    """Optional client-extracted EXIF fallback when Data Saver Mode strips headers."""

    captured_at_utc: datetime | None = None
    captured_tz_offset_minutes: int | None = None
    latitude: float | None = None
    longitude: float | None = None


@dataclass(frozen=True)
class VariantArtifact:
    """Processed image variant ready to persist to StorageBackend."""

    variant_type: str
    data: bytes
    mime_type: str
    width: int
    height: int


@dataclass(frozen=True)
class ProcessedPhoto:
    """Full output of the photo processing pipeline."""

    width: int
    height: int
    perceptual_hash: str
    captured_at_utc: datetime | None
    captured_tz_offset_minutes: int | None
    latitude: float | None
    longitude: float | None
    rescue_status: str
    exif_raw: dict[str, Any]
    display_variant: VariantArtifact
    thumb_variant: VariantArtifact


def _clean_text(raw: str) -> str:
    """Strip null bytes and non-printable control chars so Postgres JSONB accepts text."""
    return raw.replace("\x00", "").strip()


def _to_json_primitive(value: Any) -> Any:
    if value is None or isinstance(value, bool):
        return value
    if isinstance(value, int):
        return value
    if isinstance(value, float):
        return value if math.isfinite(value) else None
    if isinstance(value, str):
        return _clean_text(value)
    if isinstance(value, bytes):
        return _clean_text(value.decode("utf-8", errors="replace"))[:200]
    if hasattr(value, "numerator") and hasattr(value, "denominator"):
        denom = float(value.denominator)
        if not denom:
            return None
        num = float(value.numerator) / denom
        return num if math.isfinite(num) else None
    if isinstance(value, (tuple, list)):
        return [_to_json_primitive(item) for item in value]
    return _clean_text(str(value))


def _rational_to_float(value: Any) -> float | None:
    if value is None:
        return None
    if isinstance(value, (int, float)):
        val = float(value)
        return val if math.isfinite(val) else None
    if hasattr(value, "numerator") and hasattr(value, "denominator"):
        denom = float(value.denominator)
        if not denom:
            return None
        val = float(value.numerator) / denom
        return val if math.isfinite(val) else None
    if isinstance(value, tuple) and len(value) == 2 and value[1]:
        val = float(value[0]) / float(value[1])
        return val if math.isfinite(val) else None
    return None


def _decode_exif_ref(ref: Any) -> str:
    if ref is None:
        return ""
    if isinstance(ref, bytes):
        return _clean_text(ref.decode("ascii", errors="ignore")).upper()
    return _clean_text(str(ref)).upper()


def _parse_gps_coord(dms_tuple: Any, ref: Any) -> float | None:
    if isinstance(dms_tuple, (int, float)):
        decimal = float(dms_tuple)
    elif isinstance(dms_tuple, (tuple, list)) and len(dms_tuple) == 3:
        deg = _rational_to_float(dms_tuple[0])
        minutes = _rational_to_float(dms_tuple[1])
        seconds = _rational_to_float(dms_tuple[2])
        if deg is None or minutes is None or seconds is None:
            return None
        decimal = deg + (minutes / 60.0) + (seconds / 3600.0)
    else:
        return None

    if not math.isfinite(decimal):
        return None

    ref_str = _decode_exif_ref(ref)
    if ref_str in {"S", "W"}:
        decimal = -abs(decimal)
    elif ref_str in {"N", "E"}:
        decimal = abs(decimal)
    if not (-180.0 <= decimal <= 180.0):
        return None
    return round(decimal, 7)


def _parse_offset_minutes(offset_str: Any) -> int | None:
    if not offset_str:
        return None
    raw = _decode_exif_ref(offset_str)
    if raw == "Z":
        return 0
    if len(raw) >= 6 and raw[0] in {"+", "-"} and raw[3] == ":":
        try:
            sign = 1 if raw[0] == "+" else -1
            hours = int(raw[1:3])
            minutes = int(raw[4:6])
            return sign * (hours * 60 + minutes)
        except ValueError:
            return None
    return None


def _parse_exif_datetime(
    dt_raw: Any,
    offset_raw: Any,
    default_timezone: str,
) -> tuple[datetime | None, int | None]:
    if not dt_raw:
        return None, None
    dt_str = (
        _clean_text(dt_raw.decode("ascii", errors="ignore"))
        if isinstance(dt_raw, bytes)
        else _clean_text(str(dt_raw))
    )
    parsed_naive: datetime | None = None
    for fmt in ("%Y:%m:%d %H:%M:%S", "%Y-%m-%d %H:%M:%S", "%Y:%m:%d %H:%M:%S.%f"):
        try:
            parsed_naive = datetime.strptime(dt_str, fmt)
            break
        except ValueError:
            continue
    if parsed_naive is None:
        return None, None

    offset_minutes = _parse_offset_minutes(offset_raw)
    if offset_minutes is not None:
        tz = timezone(timedelta(minutes=offset_minutes))
        aware = parsed_naive.replace(tzinfo=tz)
        return aware.astimezone(UTC), offset_minutes

    try:
        tz_info = ZoneInfo(default_timezone)
    except ZoneInfoNotFoundError:
        tz_info = ZoneInfo("UTC")

    localized = parsed_naive.replace(tzinfo=tz_info)
    utc_offset = localized.utcoffset()
    computed_minutes = int(utc_offset.total_seconds() // 60) if utc_offset else 0
    return localized.astimezone(UTC), computed_minutes


def compute_rescue_status(
    captured_at_utc: datetime | None,
    latitude: float | None,
    longitude: float | None,
) -> str:
    """Classify rescue status based on timestamp and GPS presence."""
    has_time = captured_at_utc is not None
    has_gps = latitude is not None and longitude is not None
    if has_time and has_gps:
        return "placed"
    if has_time and not has_gps:
        return "needs_location"
    if not has_time and has_gps:
        return "needs_timestamp"
    return "needs_both"


def _encode_webp_variant(
    oriented_img: Image.Image,
    max_dimension: int,
    quality: int,
    variant_type: str,
) -> VariantArtifact:
    working = oriented_img.copy()
    working.thumbnail((max_dimension, max_dimension), Image.Resampling.LANCZOS)
    if working.mode not in ("RGB", "RGBA"):
        working = working.convert("RGBA" if "A" in working.getbands() else "RGB")
    buf = io.BytesIO()
    working.save(buf, format="WEBP", quality=quality, method=4)
    return VariantArtifact(
        variant_type=variant_type,
        data=buf.getvalue(),
        mime_type="image/webp",
        width=working.width,
        height=working.height,
    )


def extract_exif_and_process_photo(
    raw_bytes: bytes,
    default_timezone: str = "UTC",
    client_hint: ClientExifHint | None = None,
) -> ProcessedPhoto:
    """Decode photo (including HEIC), extract EXIF, compute pHash, and build WebP variants."""
    try:
        img = Image.open(io.BytesIO(raw_bytes))
        img.load()
    except (UnidentifiedImageError, OSError, ValueError) as exc:
        raise ValueError("Unsupported or corrupted image file") from exc

    exif = img.getexif()
    exif_ifd = exif.get_ifd(ExifTags.IFD.Exif) if exif else {}
    gps_ifd = exif.get_ifd(ExifTags.IFD.GPSInfo) if exif else {}

    dt_raw = exif_ifd.get(36867) or exif_ifd.get(36868) or exif.get(306)
    offset_raw = exif_ifd.get(36881) or exif_ifd.get(36882) or exif_ifd.get(36880)
    captured_at_utc, tz_offset_minutes = _parse_exif_datetime(
        dt_raw,
        offset_raw,
        default_timezone,
    )

    lat = _parse_gps_coord(gps_ifd.get(2), gps_ifd.get(1))
    lon = _parse_gps_coord(gps_ifd.get(4), gps_ifd.get(3))
    if lat is not None and not (-90.0 <= lat <= 90.0):
        lat = None
    if lat is None or lon is None:
        lat = None
        lon = None

    if captured_at_utc is None and client_hint and client_hint.captured_at_utc is not None:
        captured_at_utc = client_hint.captured_at_utc
        tz_offset_minutes = client_hint.captured_tz_offset_minutes

    if (lat is None or lon is None) and client_hint:
        if client_hint.latitude is not None and client_hint.longitude is not None:
            if math.isfinite(client_hint.latitude) and math.isfinite(client_hint.longitude):
                lat = round(client_hint.latitude, 7)
                lon = round(client_hint.longitude, 7)

    exif_raw: dict[str, Any] = {}
    exif_fields = {
        "make": exif.get(271),
        "model": exif.get(272),
        "lens_model": exif_ifd.get(42036),
        "iso": exif_ifd.get(34855),
        "f_number": exif_ifd.get(33437),
        "exposure_time": exif_ifd.get(33434),
        "focal_length": exif_ifd.get(37386),
        "datetime_original": dt_raw,
        "offset_time": offset_raw,
    }
    for key, val in exif_fields.items():
        if val is not None:
            cleaned = _to_json_primitive(val)
            if cleaned is not None and cleaned != "":
                exif_raw[key] = cleaned

    oriented = ImageOps.exif_transpose(img)
    width, height = oriented.size
    phash = str(imagehash.phash(oriented.convert("RGB")))

    display_variant = _encode_webp_variant(
        oriented,
        max_dimension=DISPLAY_MAX_DIMENSION,
        quality=84,
        variant_type="display",
    )
    thumb_variant = _encode_webp_variant(
        oriented,
        max_dimension=THUMB_MAX_DIMENSION,
        quality=78,
        variant_type="thumb",
    )

    rescue_status = compute_rescue_status(captured_at_utc, lat, lon)

    return ProcessedPhoto(
        width=width,
        height=height,
        perceptual_hash=phash,
        captured_at_utc=captured_at_utc,
        captured_tz_offset_minutes=tz_offset_minutes,
        latitude=lat,
        longitude=lon,
        rescue_status=rescue_status,
        exif_raw=exif_raw,
        display_variant=display_variant,
        thumb_variant=thumb_variant,
    )


def is_near_duplicate_phash(hash_a: str, hash_b: str) -> bool:
    """Return True if two 64-bit hex perceptual hashes are within near-duplicate threshold."""
    try:
        distance = imagehash.hex_to_hash(hash_a) - imagehash.hex_to_hash(hash_b)
        return int(distance) <= PHASH_NEAR_DUPLICATE_THRESHOLD
    except ValueError:
        return False
