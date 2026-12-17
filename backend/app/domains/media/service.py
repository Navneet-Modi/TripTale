"""Service layer and background processing jobs for the media domain."""

import asyncio
import hashlib
import io
import logging
import zipfile
from collections.abc import AsyncIterator, Sequence
from datetime import date
from pathlib import Path
from typing import Protocol, cast
from uuid import UUID, uuid4
from zoneinfo import ZoneInfo, ZoneInfoNotFoundError

import httpx
from PIL import Image, UnidentifiedImageError
from sqlalchemy import or_, select
from sqlalchemy.ext.asyncio import AsyncSession, async_sessionmaker

from app.core.database import async_session_factory
from app.core.exceptions import ForbiddenError, NotFoundError, ValidationDomainError
from app.core.jobs import JobRunner
from app.core.security import (
    build_signed_face_crop_url,
    build_signed_media_url,
    verify_media_signature,
)
from app.core.storage import StorageBackend
from app.domains.auth.service import AuthService
from app.domains.media.faces import (
    FACE_SIMILARITY_THRESHOLD,
    FaceEngine,
    OpenCVFaceEngine,
    compute_centroid,
    cosine_similarity,
)
from app.domains.media.models import (
    FaceCluster,
    MediaFace,
    MediaItem,
    MediaPersonTag,
    MediaVariant,
)
from app.domains.media.pipeline import (
    ALLOWED_IMAGE_EXTENSIONS,
    ClientExifHint,
    compute_rescue_status,
    extract_exif_and_process_photo,
    is_near_duplicate_phash,
)
from app.domains.media.schemas import (
    AnalyzeFacesResponse,
    BatchDeleteResponse,
    BatchRescueRequest,
    ClientUploadMetadata,
    DuplicateDecisionRequest,
    DuplicateKind,
    FaceClusterResponse,
    MediaItemResponse,
    MediaType,
    MediaUpdateRequest,
    MediaUploadBatchResponse,
    MediaVariantType,
    MergeFaceClustersRequest,
    PersonTagCreateRequest,
    PersonTagResponse,
    PlaceSearchResult,
    ProcessingStatus,
    RescueStatus,
    ReverseGeocodeResponse,
    UpdateFaceClusterRequest,
)
from app.domains.media.video_pipeline import (
    VIDEO_MAX_UPLOAD_BYTES,
    detect_video_extension,
    extract_metadata_and_process_video,
)
from app.domains.trips.schemas import TripDetailResponse, TripUpdateRequest
from app.domains.trips.service import TripsService

logger = logging.getLogger(__name__)

MAX_UPLOAD_BYTES = 50 * 1024 * 1024
MAX_BATCH_FILES = 60

CONTENT_TYPE_TO_EXT = {
    "image/jpeg": ".jpg",
    "image/jpg": ".jpg",
    "image/png": ".png",
    "image/webp": ".webp",
    "image/heic": ".heic",
    "image/heif": ".heif",
}

PIL_FORMAT_TO_EXT = {
    "JPEG": ".jpg",
    "PNG": ".png",
    "WEBP": ".webp",
    "HEIF": ".heic",
}


class PlaceGeocoder(Protocol):
    """Pluggable geocoding provider for place search and reverse geocoding."""

    async def search(self, query: str) -> list[PlaceSearchResult]:
        """Search places matching a query string."""

    async def reverse(self, latitude: float, longitude: float) -> ReverseGeocodeResponse:
        """Resolve a human-readable place name for coordinates."""


class NominatimPlaceGeocoder:
    """OpenStreetMap Nominatim place search and reverse-geocoding adapter."""

    SEARCH_ENDPOINT = "https://nominatim.openstreetmap.org/search"
    REVERSE_ENDPOINT = "https://nominatim.openstreetmap.org/reverse"
    PHOTON_SEARCH_ENDPOINT = "https://photon.komoot.io/api/"

    def __init__(self) -> None:
        self._reverse_cache: dict[tuple[float, float], ReverseGeocodeResponse] = {}

    @staticmethod
    def _is_latin_text(value: str) -> bool:
        return all(ord(ch) <= 0x024F or ch in "’‘–—·" for ch in value)

    @classmethod
    def _format_short_place(cls, row: dict[str, object]) -> str:
        namedetails = row.get("namedetails") if isinstance(row.get("namedetails"), dict) else {}
        address = row.get("address") if isinstance(row.get("address"), dict) else {}

        english_name = str(
            namedetails.get("name:en")
            or namedetails.get("name:en-US")
            or namedetails.get("name:en-GB")
            or namedetails.get("int_name")
            or ""
        ).strip()
        fallback_row_name = str(row.get("name") or "").strip()
        if not english_name and fallback_row_name and cls._is_latin_text(fallback_row_name):
            raw_name = fallback_row_name
        else:
            raw_name = english_name

        poi = str(
            address.get("amenity")
            or address.get("tourism")
            or address.get("historic")
            or address.get("leisure")
            or address.get("park")
            or address.get("shop")
            or address.get("building")
            or ""
        ).strip()
        if poi and not cls._is_latin_text(poi):
            poi = english_name or ""

        neighborhood = str(
            address.get("neighbourhood")
            or address.get("suburb")
            or address.get("quarter")
            or address.get("city_district")
            or address.get("residential")
            or ""
        ).strip()
        road = str(address.get("road") or "").strip()
        city = str(
            address.get("city")
            or address.get("town")
            or address.get("village")
            or address.get("municipality")
            or address.get("state_district")
            or address.get("state")
            or ""
        ).strip()
        country = str(address.get("country") or "").strip()

        area = neighborhood or road
        if area and not cls._is_latin_text(area):
            area = ""
        primary = poi or raw_name

        parts: list[str] = []
        if primary and primary.lower() != city.lower():
            parts.append(primary)
        if area and area.lower() not in {p.lower() for p in parts} and area.lower() != city.lower():
            parts.append(area)
        if city and city.lower() not in {p.lower() for p in parts}:
            parts.append(city)

        # Include country only when we only have a broad city/region match.
        if len(parts) <= 1 and country and country.lower() not in {p.lower() for p in parts}:
            parts.append(country)

        if parts:
            return ", ".join(parts[:3])

        display = str(row.get("display_name") or "").strip()
        if display:
            return ", ".join(p.strip() for p in display.split(",")[:2] if p.strip())
        return "Pinned Location"

    @classmethod
    def _parse_photon_features(
        cls,
        features: list[dict[str, object]],
        fallback_query: str,
    ) -> list[PlaceSearchResult]:
        results: list[PlaceSearchResult] = []
        for feat in features:
            geom = feat.get("geometry")
            props = feat.get("properties")
            if not isinstance(geom, dict) or not isinstance(props, dict):
                continue
            coords = geom.get("coordinates")
            if not isinstance(coords, list) or len(coords) < 2:
                continue
            try:
                lon = float(coords[0])
                lat = float(coords[1])
            except (TypeError, ValueError):
                continue

            # Translate Photon feature into our _format_short_place schema cleanly.
            synthetic_row: dict[str, object] = {
                "name": props.get("name") or "",
                "address": {
                    "road": props.get("street") or "",
                    "neighbourhood": props.get("locality") or props.get("district") or "",
                    "suburb": props.get("district") or "",
                    "city": props.get("city") or props.get("county") or props.get("state") or "",
                    "state": props.get("state") or "",
                    "country": props.get("country") or "",
                },
            }
            short_name = cls._format_short_place(synthetic_row)
            if short_name == "Pinned Location":
                short_name = fallback_query

            display_parts = [
                str(props.get(k) or "").strip()
                for k in ("name", "street", "district", "city", "state", "country")
            ]
            seen_lower: set[str] = set()
            clean_display: list[str] = []
            for p in display_parts:
                if p and cls._is_latin_text(p) and p.lower() not in seen_lower:
                    seen_lower.add(p.lower())
                    clean_display.append(p)
            display_name = ", ".join(clean_display) if clean_display else short_name

            results.append(
                PlaceSearchResult(
                    display_name=display_name,
                    name=short_name,
                    latitude=round(lat, 7),
                    longitude=round(lon, 7),
                    category=str(props.get("osm_value") or props.get("type") or "") or None,
                    country=str(props.get("country") or "") or None,
                )
            )
        return results

    async def _search_nominatim(
        self,
        client: httpx.AsyncClient,
        clean: str,
    ) -> list[PlaceSearchResult]:
        try:
            resp = await client.get(
                self.SEARCH_ENDPOINT,
                params={
                    "format": "jsonv2",
                    "limit": 5,
                    "addressdetails": 1,
                    "namedetails": 1,
                    "accept-language": "en",
                    "q": clean,
                },
                headers={
                    "User-Agent": "TripTale/0.1 (travel-story-app)",
                    "Accept-Language": "en",
                },
            )
            if resp.status_code != 200:
                return []
            rows = resp.json()
        except (httpx.HTTPError, ValueError):
            return []

        results: list[PlaceSearchResult] = []
        for row in rows:
            if not isinstance(row, dict):
                continue
            try:
                lat = float(row["lat"])
                lon = float(row["lon"])
            except (KeyError, TypeError, ValueError):
                continue
            display_name = str(row.get("display_name") or "")
            name = self._format_short_place(row) or str(row.get("name") or clean)
            address = row.get("address") if isinstance(row.get("address"), dict) else {}
            results.append(
                PlaceSearchResult(
                    display_name=display_name,
                    name=name,
                    latitude=round(lat, 7),
                    longitude=round(lon, 7),
                    category=str(row.get("type")) if row.get("type") else None,
                    country=str(address.get("country")) if address.get("country") else None,
                )
            )
        return results

    async def _search_photon(
        self,
        client: httpx.AsyncClient,
        clean: str,
    ) -> list[PlaceSearchResult]:
        try:
            resp = await client.get(
                self.PHOTON_SEARCH_ENDPOINT,
                params={"q": clean, "lang": "en", "limit": 6},
                headers={
                    "User-Agent": "TripTale/0.1 (travel-story-app)",
                    "Accept-Language": "en",
                },
            )
            if resp.status_code != 200:
                return []
            payload = resp.json()
        except (httpx.HTTPError, ValueError):
            return []

        features = payload.get("features") if isinstance(payload, dict) else None
        if not isinstance(features, list):
            return []
        return self._parse_photon_features(
            [f for f in features if isinstance(f, dict)],
            clean,
        )

    async def search(self, query: str) -> list[PlaceSearchResult]:
        clean = " ".join(query.strip().split())
        if len(clean) < 2:
            return []

        async with httpx.AsyncClient(timeout=5.0) as client:
            # Run exact Nominatim and typo-tolerant Photon concurrently for fast fuzzy suggestions.
            nominatim_hits, photon_hits = await asyncio.gather(
                self._search_nominatim(client, clean),
                self._search_photon(client, clean),
            )

            # Retry Photon with collapsed spaces/punctuation if query contains typos/extra tokens.
            if not nominatim_hits and not photon_hits and len(clean) >= 4:
                cleaned_chars = "".join(c if c.isalnum() or c.isspace() else " " for c in clean)
                simplified = " ".join(cleaned_chars.split())
                if simplified and simplified != clean:
                    photon_hits = await self._search_photon(client, simplified)

        merged: list[PlaceSearchResult] = []
        seen_coords: set[tuple[float, float]] = set()
        for item in [*nominatim_hits, *photon_hits]:
            coord_key = (round(item.latitude, 3), round(item.longitude, 3))
            if coord_key in seen_coords:
                continue
            seen_coords.add(coord_key)
            merged.append(item)
            if len(merged) >= 6:
                break
        return merged

    async def reverse(self, latitude: float, longitude: float) -> ReverseGeocodeResponse:
        cache_key = (round(latitude, 3), round(longitude, 3))
        if cache_key in self._reverse_cache:
            cached = self._reverse_cache[cache_key]
            return ReverseGeocodeResponse(
                place_name=cached.place_name,
                display_name=cached.display_name,
                latitude=round(latitude, 7),
                longitude=round(longitude, 7),
            )

        fallback = ReverseGeocodeResponse(
            place_name="Pinned Location",
            display_name=None,
            latitude=round(latitude, 7),
            longitude=round(longitude, 7),
        )
        try:
            async with httpx.AsyncClient(timeout=4.0) as client:
                resp = await client.get(
                    self.REVERSE_ENDPOINT,
                    params={
                        "format": "jsonv2",
                        "lat": f"{latitude:.6f}",
                        "lon": f"{longitude:.6f}",
                        "addressdetails": 1,
                        "namedetails": 1,
                        "accept-language": "en",
                        "zoom": 18,
                    },
                    headers={
                        "User-Agent": "TripTale/0.1 (travel-story-app)",
                        "Accept-Language": "en",
                    },
                )
                if resp.status_code != 200:
                    return fallback
                data = resp.json()
                if not isinstance(data, dict) or data.get("error"):
                    return fallback
                place_name = self._format_short_place(data)
                display_raw = data.get("display_name")
                result = ReverseGeocodeResponse(
                    place_name=place_name,
                    display_name=str(display_raw) if display_raw else None,
                    latitude=round(latitude, 7),
                    longitude=round(longitude, 7),
                )
                self._reverse_cache[cache_key] = result
                return result
        except (httpx.HTTPError, ValueError):
            return fallback


def _resolve_media_kind_and_extension(
    filename: str, content_type: str | None, data: bytes
) -> tuple[str, MediaType]:
    vid_ext = detect_video_extension(filename, content_type, data)
    if vid_ext is not None:
        return vid_ext, "video"

    ext = Path(filename).suffix.lower()
    if ext in ALLOWED_IMAGE_EXTENSIONS:
        return ext, "photo"
    if content_type and content_type.lower() in CONTENT_TYPE_TO_EXT:
        return CONTENT_TYPE_TO_EXT[content_type.lower()], "photo"
    try:
        with Image.open(io.BytesIO(data)) as probe:
            fmt = (probe.format or "").upper()
            if fmt in PIL_FORMAT_TO_EXT:
                return PIL_FORMAT_TO_EXT[fmt], "photo"
    except (UnidentifiedImageError, OSError, ValueError):
        pass
    raise ValidationDomainError(
        f"Unsupported media format for '{filename}'. "
        "Allowed: JPG, PNG, WebP, HEIC photos or MP4, MOV, WebM clips."
    )


async def process_media_item_job(
    media_id: UUID,
    storage: StorageBackend,
    default_timezone: str,
    client_hint: ClientExifHint | None = None,
    keep_duplicates: bool = False,
    session_factory: async_sessionmaker[AsyncSession] = async_session_factory,
    geocoder: PlaceGeocoder | None = None,
    hint_place_name: str | None = None,
    auto_remove_duplicates: bool = False,
) -> None:
    """Background task decoding original photo, extracting EXIF, pHash, and WebP variants."""
    async with session_factory() as db:
        item = await db.scalar(select(MediaItem).where(MediaItem.id == media_id))
        if item is None:
            return

        original_variant = await db.scalar(
            select(MediaVariant).where(
                MediaVariant.media_id == media_id,
                MediaVariant.variant_type == "original",
            )
        )
        if original_variant is None:
            item.processing_status = "failed"
            await db.commit()
            return

        item.processing_status = "processing"
        await db.commit()

        try:
            raw_bytes = await storage.read_bytes(original_variant.storage_key)
            base_prefix = f"trips/{item.trip_id}/media/{item.id}"
            display_key = f"{base_prefix}/display.webp"
            thumb_key = f"{base_prefix}/thumb.webp"

            if item.media_type == "video":
                v_res = await asyncio.to_thread(
                    extract_metadata_and_process_video,
                    raw_bytes,
                    filename=item.original_filename,
                    default_timezone=default_timezone,
                    client_hint=client_hint,
                )
                await storage.save_bytes(
                    display_key, v_res.display_variant.data, content_type="image/webp"
                )
                await storage.save_bytes(
                    thumb_key, v_res.thumb_variant.data, content_type="image/webp"
                )
                poster_key = f"{base_prefix}/poster.webp"
                await storage.save_bytes(
                    poster_key, v_res.poster_variant.data, content_type="image/webp"
                )
                db.add_all(
                    [
                        MediaVariant(
                            media_id=item.id,
                            variant_type="display",
                            storage_key=display_key,
                            mime_type="image/webp",
                            byte_size=len(v_res.display_variant.data),
                            width=v_res.display_variant.width,
                            height=v_res.display_variant.height,
                        ),
                        MediaVariant(
                            media_id=item.id,
                            variant_type="thumb",
                            storage_key=thumb_key,
                            mime_type="image/webp",
                            byte_size=len(v_res.thumb_variant.data),
                            width=v_res.thumb_variant.width,
                            height=v_res.thumb_variant.height,
                        ),
                        MediaVariant(
                            media_id=item.id,
                            variant_type="poster",
                            storage_key=poster_key,
                            mime_type="image/webp",
                            byte_size=len(v_res.poster_variant.data),
                            width=v_res.poster_variant.width,
                            height=v_res.poster_variant.height,
                        ),
                    ]
                )
                if v_res.transcoded_720p_data:
                    vid_key = f"{base_prefix}/transcoded_720p.mp4"
                    await storage.save_bytes(
                        vid_key, v_res.transcoded_720p_data, content_type="video/mp4"
                    )
                    db.add(
                        MediaVariant(
                            media_id=item.id,
                            variant_type="transcoded_720p",
                            storage_key=vid_key,
                            mime_type="video/mp4",
                            byte_size=len(v_res.transcoded_720p_data),
                            width=v_res.transcoded_720p_width,
                            height=v_res.transcoded_720p_height,
                        )
                    )
                item.width = v_res.width
                item.height = v_res.height
                item.duration_seconds = v_res.duration_seconds
                item.perceptual_hash = v_res.perceptual_hash
                item.captured_at_utc = v_res.captured_at_utc
                item.captured_tz_offset_minutes = v_res.captured_tz_offset_minutes
                item.latitude = v_res.latitude
                item.longitude = v_res.longitude
                item.rescue_status = v_res.rescue_status
                exif_payload = dict(v_res.exif_raw)
                p_hash = v_res.perceptual_hash
                p_lat, p_lon = v_res.latitude, v_res.longitude
            else:
                processed = await asyncio.to_thread(
                    extract_exif_and_process_photo,
                    raw_bytes,
                    default_timezone,
                    client_hint,
                )
                await storage.save_bytes(
                    display_key,
                    processed.display_variant.data,
                    content_type="image/webp",
                )
                await storage.save_bytes(
                    thumb_key,
                    processed.thumb_variant.data,
                    content_type="image/webp",
                )
                db.add(
                    MediaVariant(
                        media_id=item.id,
                        variant_type="display",
                        storage_key=display_key,
                        mime_type="image/webp",
                        byte_size=len(processed.display_variant.data),
                        width=processed.display_variant.width,
                        height=processed.display_variant.height,
                    )
                )
                db.add(
                    MediaVariant(
                        media_id=item.id,
                        variant_type="thumb",
                        storage_key=thumb_key,
                        mime_type="image/webp",
                        byte_size=len(processed.thumb_variant.data),
                        width=processed.thumb_variant.width,
                        height=processed.thumb_variant.height,
                    )
                )
                item.width = processed.width
                item.height = processed.height
                item.perceptual_hash = processed.perceptual_hash
                item.captured_at_utc = processed.captured_at_utc
                item.captured_tz_offset_minutes = processed.captured_tz_offset_minutes
                item.latitude = processed.latitude
                item.longitude = processed.longitude
                item.rescue_status = processed.rescue_status
                exif_payload = dict(processed.exif_raw)
                p_hash = processed.perceptual_hash
                p_lat, p_lon = processed.latitude, processed.longitude

            if hint_place_name:
                exif_payload["place_name"] = hint_place_name
            elif p_lat is not None and p_lon is not None and geocoder is not None:
                rev = await geocoder.reverse(p_lat, p_lon)
                if rev.place_name:
                    exif_payload["place_name"] = rev.place_name
            item.exif_raw = exif_payload

            # Near-duplicate pHash check against earlier non-hidden items of same type in this trip.
            if item.duplicate_of_id is None:
                candidates = (
                    await db.scalars(
                        select(MediaItem)
                        .where(
                            MediaItem.trip_id == item.trip_id,
                            MediaItem.id != item.id,
                            MediaItem.media_type == item.media_type,
                            MediaItem.is_hidden.is_(False),
                            MediaItem.perceptual_hash.is_not(None),
                        )
                        .order_by(MediaItem.created_at.asc())
                    )
                ).all()
                for candidate in candidates:
                    if candidate.perceptual_hash and is_near_duplicate_phash(
                        p_hash,
                        candidate.perceptual_hash,
                    ):
                        item.duplicate_of_id = candidate.id
                        if not keep_duplicates:
                            if auto_remove_duplicates:
                                # Auto-delete near-duplicate item and its generated variants
                                var_rows = (
                                    await db.scalars(
                                        select(MediaVariant).where(MediaVariant.media_id == item.id)
                                    )
                                ).all()
                                keys_to_purge = [v.storage_key for v in var_rows]
                                await db.delete(item)
                                await db.commit()
                                for s_key in keys_to_purge:
                                    await storage.delete(s_key)
                                return
                            item.is_hidden = True
                        break

            item.processing_status = "ready"
            await db.commit()
        except Exception:
            logger.exception("Failed processing media item %s", media_id)
            await db.rollback()
            failed_item = await db.scalar(select(MediaItem).where(MediaItem.id == media_id))
            if failed_item is not None:
                failed_item.processing_status = "failed"
                await db.commit()


class _StreamingBuffer(io.RawIOBase):
    """In-memory spool capturing incremental ZIP bytes for chunked async streaming."""

    def __init__(self) -> None:
        self._buf = bytearray()

    def writable(self) -> bool:
        return True

    def write(self, b: bytes | bytearray) -> int:
        self._buf.extend(b)
        return len(b)

    def drain(self) -> bytes:
        if not self._buf:
            return b""
        data = bytes(self._buf)
        self._buf.clear()
        return data


class MediaService:
    """Coordinates photo ingestion, EXIF rescue, deduplication, and variant streaming."""

    def __init__(
        self,
        db: AsyncSession,
        storage: StorageBackend,
        trips_service: TripsService,
        auth_service: AuthService,
        geocoder: PlaceGeocoder | None = None,
        session_factory: async_sessionmaker[AsyncSession] = async_session_factory,
        face_engine: FaceEngine | None = None,
    ) -> None:
        self.db = db
        self.storage = storage
        self.trips_service = trips_service
        self.auth_service = auth_service
        self.geocoder = geocoder or NominatimPlaceGeocoder()
        self.session_factory = session_factory
        self.face_engine = face_engine or OpenCVFaceEngine()

    async def _serialize_items(self, items: Sequence[MediaItem]) -> list[MediaItemResponse]:
        if not items:
            return []

        user_map = await self.auth_service.get_users_by_ids(item.uploader_id for item in items)

        item_ids = [item.id for item in items]
        variants = (
            await self.db.scalars(select(MediaVariant).where(MediaVariant.media_id.in_(item_ids)))
        ).all()
        variant_types_by_media: dict[UUID, set[str]] = {}
        for variant in variants:
            variant_types_by_media.setdefault(variant.media_id, set()).add(variant.variant_type)

        tags_rows = (
            await self.db.scalars(
                select(MediaPersonTag)
                .where(MediaPersonTag.media_id.in_(item_ids))
                .order_by(MediaPersonTag.created_at.asc())
            )
        ).all()
        tags_by_media: dict[UUID, list[PersonTagResponse]] = {}
        for tag in tags_rows:
            tags_by_media.setdefault(tag.media_id, []).append(
                PersonTagResponse(
                    id=tag.id,
                    media_id=tag.media_id,
                    user_id=tag.user_id,
                    display_label=tag.display_label,
                    tagged_by=tag.tagged_by,
                    created_at=tag.created_at,
                )
            )

        faces_rows = (
            await self.db.execute(
                select(MediaFace.media_id, MediaFace.cluster_id).where(
                    MediaFace.media_id.in_(item_ids),
                    MediaFace.cluster_id.is_not(None),
                )
            )
        ).all()
        face_clusters_by_media: dict[UUID, list[UUID]] = {}
        for m_id, c_id in faces_rows:
            if c_id is None:
                continue
            bucket = face_clusters_by_media.setdefault(m_id, [])
            if c_id not in bucket:
                bucket.append(c_id)

        dup_target_ids = [
            item.duplicate_of_id for item in items if item.duplicate_of_id is not None
        ]
        dup_sha_map: dict[UUID, str] = {}
        if dup_target_ids:
            dup_rows = (
                await self.db.execute(
                    select(MediaItem.id, MediaItem.sha256_hash).where(
                        MediaItem.id.in_(dup_target_ids)
                    )
                )
            ).all()
            dup_sha_map = {row_id: sha for row_id, sha in dup_rows}

        responses: list[MediaItemResponse] = []
        for item in items:
            vtypes = variant_types_by_media.get(item.id, set())
            thumb_url = build_signed_media_url(item.id, "thumb") if "thumb" in vtypes else None
            display_url = (
                build_signed_media_url(item.id, "display") if "display" in vtypes else None
            )
            video_url: str | None = None
            if item.media_type == "video":
                if "transcoded_720p" in vtypes:
                    video_url = build_signed_media_url(item.id, "transcoded_720p")
                elif "original" in vtypes:
                    video_url = build_signed_media_url(item.id, "original")
            original_url = build_signed_media_url(item.id, "original")

            dup_kind: DuplicateKind | None = None
            if item.duplicate_of_id is not None:
                target_sha = dup_sha_map.get(item.duplicate_of_id)
                dup_kind = "exact" if target_sha == item.sha256_hash else "near"

            uploader = user_map.get(item.uploader_id)
            responses.append(
                MediaItemResponse(
                    id=item.id,
                    trip_id=item.trip_id,
                    uploader_id=item.uploader_id,
                    uploader_name=uploader.display_name if uploader else "Traveler",
                    media_type=cast(MediaType, item.media_type),
                    processing_status=cast(ProcessingStatus, item.processing_status),
                    rescue_status=cast(RescueStatus, item.rescue_status),
                    original_filename=item.original_filename,
                    mime_type=item.mime_type,
                    byte_size=item.byte_size,
                    width=item.width,
                    height=item.height,
                    duration_seconds=item.duration_seconds,
                    sha256_hash=item.sha256_hash,
                    perceptual_hash=item.perceptual_hash,
                    duplicate_of_id=item.duplicate_of_id,
                    duplicate_kind=dup_kind,
                    captured_at_utc=item.captured_at_utc,
                    captured_tz_offset_minutes=item.captured_tz_offset_minutes,
                    latitude=item.latitude,
                    longitude=item.longitude,
                    place_name=(
                        str(item.exif_raw["place_name"])
                        if isinstance(item.exif_raw, dict) and item.exif_raw.get("place_name")
                        else None
                    ),
                    caption=item.caption,
                    is_hidden=item.is_hidden,
                    exif_raw=item.exif_raw,
                    thumb_url=thumb_url,
                    display_url=display_url,
                    video_url=video_url,
                    original_url=original_url,
                    person_tags=tags_by_media.get(item.id, []),
                    face_cluster_ids=face_clusters_by_media.get(item.id, []),
                    created_at=item.created_at,
                    updated_at=item.updated_at,
                )
            )
        return responses

    async def upload_batch(
        self,
        trip_id: UUID,
        user_id: UUID,
        files_payload: list[tuple[str, str, bytes]],
        job_runner: JobRunner,
        client_metadata: list[ClientUploadMetadata] | None = None,
        keep_duplicates: bool = False,
        auto_remove_duplicates: bool = False,
    ) -> MediaUploadBatchResponse:
        trip, _member = await self.trips_service.assert_trip_member(
            trip_id,
            user_id,
            allowed_roles={"owner", "contributor"},
        )
        if not files_payload:
            raise ValidationDomainError("Select at least one photo to upload")
        if len(files_payload) > MAX_BATCH_FILES:
            raise ValidationDomainError(f"Upload at most {MAX_BATCH_FILES} photos per batch")

        hint_by_name: dict[str, ClientExifHint] = {}
        if client_metadata:
            for entry in client_metadata:
                hint_by_name[entry.filename] = ClientExifHint(
                    captured_at_utc=entry.captured_at_utc,
                    captured_tz_offset_minutes=entry.captured_tz_offset_minutes,
                    latitude=entry.latitude,
                    longitude=entry.longitude,
                )

        existing_sha_rows = (
            await self.db.execute(
                select(MediaItem.sha256_hash, MediaItem.id)
                .where(MediaItem.trip_id == trip_id, MediaItem.is_hidden.is_(False))
                .order_by(MediaItem.created_at.asc())
            )
        ).all()
        sha_to_id: dict[str, UUID] = {}
        for sha_val, existing_id in existing_sha_rows:
            sha_to_id.setdefault(sha_val, existing_id)

        hint_place_by_name: dict[str, str] = {}
        if client_metadata:
            for entry in client_metadata:
                if entry.place_name:
                    hint_place_by_name[entry.filename] = entry.place_name

        created_items: list[MediaItem] = []
        queued_jobs: list[tuple[UUID, ClientExifHint | None, str | None]] = []
        removed_dup_count = 0

        for idx, (filename, content_type, data) in enumerate(files_payload):
            clean_name = Path(filename or f"photo-{idx + 1}.jpg").name[:512]
            if not data:
                raise ValidationDomainError(f"File '{clean_name}' is empty")

            ext, media_kind = _resolve_media_kind_and_extension(clean_name, content_type, data)
            max_limit = VIDEO_MAX_UPLOAD_BYTES if media_kind == "video" else MAX_UPLOAD_BYTES
            if len(data) > max_limit:
                mb = max_limit // (1024 * 1024)
                raise ValidationDomainError(f"File '{clean_name}' exceeds {mb} MB limit")

            sha256_hex = hashlib.sha256(data).hexdigest()

            duplicate_of_id = sha_to_id.get(sha256_hex)
            if duplicate_of_id is not None and not keep_duplicates and auto_remove_duplicates:
                removed_dup_count += 1
                continue

            media_id = uuid4()
            if duplicate_of_id is None:
                sha_to_id[sha256_hex] = media_id

            is_hidden = bool(duplicate_of_id is not None and not keep_duplicates)
            storage_key = f"trips/{trip_id}/media/{media_id}/original{ext}"
            await self.storage.save_bytes(
                storage_key,
                data,
                content_type=content_type or "application/octet-stream",
            )

            item = MediaItem(
                id=media_id,
                trip_id=trip_id,
                uploader_id=user_id,
                media_type=media_kind,
                processing_status="pending",
                rescue_status="needs_both",
                original_filename=clean_name,
                mime_type=content_type or "application/octet-stream",
                byte_size=len(data),
                sha256_hash=sha256_hex,
                duplicate_of_id=duplicate_of_id,
                is_hidden=is_hidden,
            )
            self.db.add(item)
            await self.db.flush()

            self.db.add(
                MediaVariant(
                    media_id=media_id,
                    variant_type="original",
                    storage_key=storage_key,
                    mime_type=content_type or "application/octet-stream",
                    byte_size=len(data),
                )
            )
            created_items.append(item)

            hint = hint_by_name.get(clean_name)
            hint_place = hint_place_by_name.get(clean_name)
            if hint is None and client_metadata and idx < len(client_metadata):
                m = client_metadata[idx]
                hint = ClientExifHint(
                    captured_at_utc=m.captured_at_utc,
                    captured_tz_offset_minutes=m.captured_tz_offset_minutes,
                    latitude=m.latitude,
                    longitude=m.longitude,
                )
                hint_place = hint_place or m.place_name
            queued_jobs.append((media_id, hint, hint_place))

        await self.db.commit()

        for media_id, hint, hint_place in queued_jobs:
            job_runner.enqueue(
                process_media_item_job,
                media_id,
                self.storage,
                trip.default_timezone,
                hint,
                keep_duplicates,
                self.session_factory,
                self.geocoder,
                hint_place,
                auto_remove_duplicates,
            )

        # Refresh items in case any inline/fast metadata is requested.
        refreshed = (
            (
                await self.db.scalars(
                    select(MediaItem)
                    .where(MediaItem.id.in_([item.id for item in created_items]))
                    .order_by(MediaItem.created_at.asc())
                )
            ).all()
            if created_items
            else []
        )
        serialized = await self._serialize_items(refreshed)
        return MediaUploadBatchResponse(
            uploaded=serialized,
            duplicate_count=sum(1 for i in serialized if i.duplicate_of_id is not None),
            removed_duplicate_count=removed_dup_count,
            rescue_needed_count=sum(1 for i in serialized if i.rescue_status != "placed"),
        )

    async def list_trip_media(
        self,
        trip_id: UUID,
        user_id: UUID,
        rescue_only: bool = False,
        include_hidden: bool = True,
        story_user_id: UUID | None = None,
        uploader_id: UUID | None = None,
        face_cluster_id: UUID | None = None,
    ) -> list[MediaItemResponse]:
        await self.trips_service.assert_trip_member(trip_id, user_id)

        stmt = select(MediaItem).where(MediaItem.trip_id == trip_id)
        if rescue_only:
            stmt = stmt.where(MediaItem.rescue_status != "placed", MediaItem.is_hidden.is_(False))
        elif not include_hidden:
            stmt = stmt.where(MediaItem.is_hidden.is_(False))

        if uploader_id is not None:
            stmt = stmt.where(MediaItem.uploader_id == uploader_id)

        if story_user_id is not None:
            tagged_subq = select(MediaPersonTag.media_id).where(
                MediaPersonTag.user_id == story_user_id
            )
            stmt = stmt.where(
                or_(
                    MediaItem.uploader_id == story_user_id,
                    MediaItem.id.in_(tagged_subq),
                )
            )

        if face_cluster_id is not None:
            face_media_subq = select(MediaFace.media_id).where(
                MediaFace.trip_id == trip_id,
                MediaFace.cluster_id == face_cluster_id,
            )
            stmt = stmt.where(MediaItem.id.in_(face_media_subq))

        stmt = stmt.order_by(
            MediaItem.captured_at_utc.asc().nulls_last(),
            MediaItem.created_at.asc(),
        )
        items = (await self.db.scalars(stmt)).all()
        return await self._serialize_items(items)

    async def _get_media_or_404(self, media_id: UUID) -> MediaItem:
        item = await self.db.scalar(select(MediaItem).where(MediaItem.id == media_id))
        if item is None:
            raise NotFoundError("Media item not found")
        return item

    async def update_media(
        self,
        media_id: UUID,
        user_id: UUID,
        payload: MediaUpdateRequest,
    ) -> MediaItemResponse:
        item = await self._get_media_or_404(media_id)
        await self.trips_service.assert_trip_member(
            item.trip_id,
            user_id,
            allowed_roles={"owner", "contributor"},
        )

        fields = payload.model_fields_set
        if "caption" in fields:
            item.caption = payload.caption.strip() if payload.caption else None
        if "is_hidden" in fields and payload.is_hidden is not None:
            item.is_hidden = payload.is_hidden
        if "captured_at_utc" in fields:
            item.captured_at_utc = payload.captured_at_utc
        if "captured_tz_offset_minutes" in fields:
            item.captured_tz_offset_minutes = payload.captured_tz_offset_minutes
        if "latitude" in fields and "longitude" in fields:
            item.latitude = payload.latitude
            item.longitude = payload.longitude
            exif_copy = dict(item.exif_raw or {})
            if payload.latitude is not None and payload.longitude is not None:
                if payload.place_name and payload.place_name.strip():
                    resolved_place = payload.place_name.strip()
                else:
                    rev = await self.geocoder.reverse(payload.latitude, payload.longitude)
                    resolved_place = rev.place_name
                exif_copy["place_name"] = resolved_place
            else:
                exif_copy.pop("place_name", None)
            item.exif_raw = exif_copy
        elif "place_name" in fields:
            exif_copy = dict(item.exif_raw or {})
            if payload.place_name and payload.place_name.strip():
                exif_copy["place_name"] = payload.place_name.strip()
            else:
                exif_copy.pop("place_name", None)
            item.exif_raw = exif_copy

        item.rescue_status = compute_rescue_status(
            item.captured_at_utc,
            item.latitude,
            item.longitude,
        )
        await self.db.commit()
        await self.db.refresh(item)
        return (await self._serialize_items([item]))[0]

    async def batch_rescue(
        self,
        trip_id: UUID,
        user_id: UUID,
        payload: BatchRescueRequest,
    ) -> list[MediaItemResponse]:
        await self.trips_service.assert_trip_member(
            trip_id,
            user_id,
            allowed_roles={"owner", "contributor"},
        )
        items = (
            await self.db.scalars(
                select(MediaItem).where(
                    MediaItem.trip_id == trip_id,
                    MediaItem.id.in_(payload.media_ids),
                )
            )
        ).all()
        if not items:
            raise NotFoundError("No matching media items found in this trip")

        resolved_batch_place: str | None = None
        if payload.latitude is not None and payload.longitude is not None:
            resolved_batch_place = (
                payload.place_name.strip()
                if payload.place_name and payload.place_name.strip()
                else (await self.geocoder.reverse(payload.latitude, payload.longitude)).place_name
            )

        for item in items:
            if payload.captured_at_utc is not None:
                item.captured_at_utc = payload.captured_at_utc
                if payload.captured_tz_offset_minutes is not None:
                    item.captured_tz_offset_minutes = payload.captured_tz_offset_minutes
            if payload.latitude is not None and payload.longitude is not None:
                item.latitude = payload.latitude
                item.longitude = payload.longitude
                if resolved_batch_place:
                    exif_copy = dict(item.exif_raw or {})
                    exif_copy["place_name"] = resolved_batch_place
                    item.exif_raw = exif_copy

            item.rescue_status = compute_rescue_status(
                item.captured_at_utc,
                item.latitude,
                item.longitude,
            )

        await self.db.commit()
        for item in items:
            await self.db.refresh(item)
        return await self._serialize_items(items)

    async def resolve_duplicate(
        self,
        media_id: UUID,
        user_id: UUID,
        payload: DuplicateDecisionRequest,
    ) -> MediaItemResponse | None:
        item = await self._get_media_or_404(media_id)
        await self.trips_service.assert_trip_member(
            item.trip_id,
            user_id,
            allowed_roles={"owner", "contributor"},
        )
        if payload.action == "skip":
            await self._delete_item_and_variants(item)
            return None

        item.is_hidden = False
        item.duplicate_of_id = None
        await self.db.commit()
        await self.db.refresh(item)
        return (await self._serialize_items([item]))[0]

    async def _delete_item_and_variants(self, item: MediaItem) -> None:
        variants = (
            await self.db.scalars(select(MediaVariant).where(MediaVariant.media_id == item.id))
        ).all()
        face_rows = (
            await self.db.scalars(select(MediaFace).where(MediaFace.media_id == item.id))
        ).all()
        keys = [variant.storage_key for variant in variants]
        keys.extend(f.crop_storage_key for f in face_rows if f.crop_storage_key)
        trip_id = item.trip_id
        await self.db.delete(item)
        await self.db.commit()

        await self._refresh_trip_face_clusters(trip_id)
        for key in keys:
            await self.storage.delete(key)

    async def delete_media(self, media_id: UUID, user_id: UUID) -> None:
        item = await self._get_media_or_404(media_id)
        trip, membership = await self.trips_service.assert_trip_member(item.trip_id, user_id)

        if membership.role != "owner" and item.uploader_id != user_id:
            raise ForbiddenError("Only the uploader or trip owner can delete this photo")
        if membership.role == "viewer":
            raise ForbiddenError("Viewers cannot delete photos")

        was_cover = trip.cover_media_id == item.id
        trip_id = item.trip_id
        await self._delete_item_and_variants(item)

        if was_cover and membership.role == "owner":
            await self.trips_service.update_trip(
                trip_id=trip_id,
                user_id=user_id,
                payload=TripUpdateRequest(cover_media_id=None),
            )

    async def set_trip_cover(self, media_id: UUID, user_id: UUID) -> TripDetailResponse:
        item = await self._get_media_or_404(media_id)
        if item.processing_status != "ready":
            raise ValidationDomainError(
                "Wait until photo processing completes before setting cover"
            )
        if item.is_hidden:
            raise ValidationDomainError("Unhide this photo before setting it as trip cover")

        return await self.trips_service.update_trip(
            trip_id=item.trip_id,
            user_id=user_id,
            payload=TripUpdateRequest(cover_media_id=item.id),
        )

    async def read_variant(
        self,
        media_id: UUID,
        variant_type: MediaVariantType,
        *,
        user_id: UUID | None = None,
        exp: int | None = None,
        sig: str | None = None,
    ) -> tuple[bytes, str]:
        if exp is not None and sig is not None:
            if not verify_media_signature(media_id, variant_type, exp, sig):
                raise ForbiddenError("Invalid or expired media signature")
        elif user_id is not None:
            item = await self._get_media_or_404(media_id)
            await self.trips_service.assert_trip_member(item.trip_id, user_id)
        else:
            raise ForbiddenError("Authentication or signed media token required")

        variant = await self.db.scalar(
            select(MediaVariant).where(
                MediaVariant.media_id == media_id,
                MediaVariant.variant_type == variant_type,
            )
        )
        if variant is None:
            raise NotFoundError("Media variant not found")

        data = await self.storage.read_bytes(variant.storage_key)
        return data, variant.mime_type

    async def delete_media_batch(
        self,
        trip_id: UUID,
        user_id: UUID,
        media_ids: list[UUID],
    ) -> BatchDeleteResponse:
        trip, membership = await self.trips_service.assert_trip_member(trip_id, user_id)
        if membership.role == "viewer":
            raise ForbiddenError("Viewers cannot delete photos")

        unique_ids = list(dict.fromkeys(media_ids))
        items = (
            await self.db.scalars(
                select(MediaItem).where(
                    MediaItem.trip_id == trip_id,
                    MediaItem.id.in_(unique_ids),
                )
            )
        ).all()
        if not items:
            raise NotFoundError("No matching photos found in this trip")

        if membership.role != "owner":
            for item in items:
                if item.uploader_id != user_id:
                    raise ForbiddenError("Contributors can only delete their own uploaded photos")

        item_ids = [item.id for item in items]
        variants = (
            await self.db.scalars(select(MediaVariant).where(MediaVariant.media_id.in_(item_ids)))
        ).all()
        face_rows = (
            await self.db.scalars(select(MediaFace).where(MediaFace.media_id.in_(item_ids)))
        ).all()
        storage_keys = [v.storage_key for v in variants]
        storage_keys.extend(f.crop_storage_key for f in face_rows if f.crop_storage_key)

        cover_deleted = trip.cover_media_id in item_ids
        for item in items:
            await self.db.delete(item)
        await self.db.commit()

        await self._refresh_trip_face_clusters(trip_id)
        for key in storage_keys:
            await self.storage.delete(key)

        if cover_deleted and membership.role == "owner":
            await self.trips_service.update_trip(
                trip_id=trip_id,
                user_id=user_id,
                payload=TripUpdateRequest(cover_media_id=None),
            )

        return BatchDeleteResponse(deleted_count=len(item_ids), deleted_ids=item_ids)

    async def prepare_zip_stream(
        self,
        trip_id: UUID,
        user_id: UUID,
        media_ids: list[UUID] | None = None,
        *,
        contributor_id: UUID | None = None,
        include_tagged: bool = True,
        local_date: date | None = None,
        archive_label: str | None = None,
    ) -> tuple[str, AsyncIterator[bytes]]:
        trip, _membership = await self.trips_service.assert_trip_member(trip_id, user_id)
        stmt = select(MediaItem).where(MediaItem.trip_id == trip_id)

        if media_ids is not None:
            unique_ids = list(dict.fromkeys(media_ids))
            if not unique_ids:
                raise NotFoundError("No matching photos found to download")
            stmt = stmt.where(MediaItem.id.in_(unique_ids))
        else:
            stmt = stmt.where(MediaItem.is_hidden.is_(False))

        if contributor_id is not None:
            if include_tagged:
                tagged_subq = select(MediaPersonTag.media_id).where(
                    MediaPersonTag.user_id == contributor_id
                )
                stmt = stmt.where(
                    or_(
                        MediaItem.uploader_id == contributor_id,
                        MediaItem.id.in_(tagged_subq),
                    )
                )
            else:
                stmt = stmt.where(MediaItem.uploader_id == contributor_id)

        items = (
            await self.db.scalars(
                stmt.order_by(
                    MediaItem.captured_at_utc.asc().nulls_last(),
                    MediaItem.created_at.asc(),
                )
            )
        ).all()

        if local_date is not None:
            try:
                tz = ZoneInfo(trip.default_timezone or "UTC")
            except ZoneInfoNotFoundError:
                tz = ZoneInfo("UTC")
            items = [
                item
                for item in items
                if item.captured_at_utc is not None
                and item.captured_at_utc.astimezone(tz).date() == local_date
            ]

        if not items:
            raise NotFoundError("No matching photos found to download")

        variants = (
            await self.db.scalars(
                select(MediaVariant).where(
                    MediaVariant.media_id.in_([i.id for i in items]),
                    MediaVariant.variant_type.in_(["original", "display"]),
                )
            )
        ).all()
        by_media: dict[UUID, dict[str, MediaVariant]] = {}
        for variant in variants:
            by_media.setdefault(variant.media_id, {})[variant.variant_type] = variant

        entries: list[tuple[str, str]] = []
        used_names: dict[str, int] = {}
        for item in items:
            variant_map = by_media.get(item.id, {})
            chosen = variant_map.get("original") or variant_map.get("display")
            if chosen is None:
                continue
            base_name = Path(item.original_filename).name or f"{item.id}.jpg"
            count = used_names.get(base_name, 0)
            used_names[base_name] = count + 1
            if count > 0:
                stem = Path(base_name).stem
                suffix = Path(base_name).suffix
                arc_name = f"{stem}_{count}{suffix}"
            else:
                arc_name = base_name
            entries.append((arc_name, chosen.storage_key))

        if not entries:
            raise NotFoundError("No downloadable photo files found")

        raw_name = archive_label.strip() if archive_label and archive_label.strip() else trip.title
        safe_slug = "".join(c if c.isalnum() or c in "-_" else "_" for c in raw_name).strip("_")
        zip_filename = f"{safe_slug or 'triptale'}_photos.zip"

        chunk_size = 256 * 1024

        async def _stream() -> AsyncIterator[bytes]:
            buffer = _StreamingBuffer()
            with zipfile.ZipFile(buffer, mode="w", compression=zipfile.ZIP_STORED) as zf:
                for arc_name, storage_key in entries:
                    file_bytes = await self.storage.read_bytes(storage_key)
                    zf.writestr(arc_name, file_bytes)
                    drained = buffer.drain()
                    for offset in range(0, len(drained), chunk_size):
                        yield drained[offset : offset + chunk_size]
            tail = buffer.drain()
            for offset in range(0, len(tail), chunk_size):
                yield tail[offset : offset + chunk_size]

        return zip_filename, _stream()

    async def add_person_tag(
        self,
        media_id: UUID,
        actor_id: UUID,
        payload: PersonTagCreateRequest,
    ) -> MediaItemResponse:
        item = await self._get_media_or_404(media_id)
        await self.trips_service.assert_trip_member(
            item.trip_id,
            actor_id,
            allowed_roles={"owner", "contributor"},
        )

        resolved_label = payload.display_label.strip() if payload.display_label else ""
        if payload.user_id is not None:
            try:
                await self.trips_service.assert_trip_member(item.trip_id, payload.user_id)
            except ForbiddenError as exc:
                raise ValidationDomainError("Tagged user must be a member of this trip") from exc

            if not resolved_label:
                user_map = await self.auth_service.get_users_by_ids([payload.user_id])
                tagged_user = user_map.get(payload.user_id)
                resolved_label = tagged_user.display_name if tagged_user else "Traveler"

        if not resolved_label:
            raise ValidationDomainError("Person label cannot be blank")

        existing = (
            await self.db.scalars(select(MediaPersonTag).where(MediaPersonTag.media_id == media_id))
        ).all()
        for row in existing:
            if payload.user_id is not None and row.user_id == payload.user_id:
                raise ValidationDomainError("This member is already tagged on this photo")
            if (
                payload.user_id is None
                and row.user_id is None
                and row.display_label.lower() == resolved_label.lower()
            ):
                raise ValidationDomainError(f"'{resolved_label}' is already tagged on this photo")

        self.db.add(
            MediaPersonTag(
                media_id=media_id,
                user_id=payload.user_id,
                display_label=resolved_label,
                tagged_by=actor_id,
            )
        )
        await self.db.commit()
        return (await self._serialize_items([item]))[0]

    async def remove_person_tag(
        self,
        media_id: UUID,
        tag_id: UUID,
        actor_id: UUID,
    ) -> MediaItemResponse:
        item = await self._get_media_or_404(media_id)
        _trip, membership = await self.trips_service.assert_trip_member(
            item.trip_id,
            actor_id,
            allowed_roles={"owner", "contributor"},
        )
        tag = await self.db.scalar(
            select(MediaPersonTag).where(
                MediaPersonTag.id == tag_id,
                MediaPersonTag.media_id == media_id,
            )
        )
        if tag is None:
            raise NotFoundError("Person tag not found")

        if (
            membership.role != "owner"
            and tag.tagged_by != actor_id
            and item.uploader_id != actor_id
        ):
            raise ForbiddenError("You can only remove tags you added or on your own photos")

        await self.db.delete(tag)
        await self.db.commit()
        return (await self._serialize_items([item]))[0]

    async def search_places(self, query: str) -> list[PlaceSearchResult]:
        return await self.geocoder.search(query)

    async def reverse_geocode(self, latitude: float, longitude: float) -> ReverseGeocodeResponse:
        return await self.geocoder.reverse(latitude, longitude)

    async def _refresh_trip_face_clusters(self, trip_id: UUID) -> None:
        clusters = (
            await self.db.scalars(select(FaceCluster).where(FaceCluster.trip_id == trip_id))
        ).all()
        if not clusters:
            return
        faces = (
            await self.db.scalars(
                select(MediaFace).where(
                    MediaFace.trip_id == trip_id,
                    MediaFace.cluster_id.is_not(None),
                )
            )
        ).all()
        by_cluster: dict[UUID, list[MediaFace]] = {}
        for f in faces:
            if f.cluster_id is not None:
                by_cluster.setdefault(f.cluster_id, []).append(f)

        for cluster in clusters:
            c_faces = by_cluster.get(cluster.id, [])
            if not c_faces:
                await self.db.delete(cluster)
                continue
            cluster.face_count = len(c_faces)
            best_face = max(
                c_faces,
                key=lambda f: f.confidence * max(0.01, (f.bbox_w * f.bbox_h) ** 0.5),
            )
            cluster.representative_face_id = best_face.id
        await self.db.commit()

    async def _serialize_face_clusters(
        self,
        trip_id: UUID,
        *,
        include_dismissed: bool = False,
    ) -> list[FaceClusterResponse]:
        stmt = select(FaceCluster).where(FaceCluster.trip_id == trip_id)
        if not include_dismissed:
            stmt = stmt.where(FaceCluster.is_dismissed.is_(False))
        clusters = (
            await self.db.scalars(
                stmt.order_by(FaceCluster.face_count.desc(), FaceCluster.created_at.asc())
            )
        ).all()
        if not clusters:
            return []

        cluster_ids = [c.id for c in clusters]
        face_rows = (
            await self.db.execute(
                select(MediaFace.id, MediaFace.cluster_id, MediaFace.media_id).where(
                    MediaFace.cluster_id.in_(cluster_ids)
                )
            )
        ).all()
        media_by_cluster: dict[UUID, list[UUID]] = {}
        face_has_crop: set[UUID] = set()
        for f_id, c_id, m_id in face_rows:
            if c_id is None:
                continue
            face_has_crop.add(f_id)
            bucket = media_by_cluster.setdefault(c_id, [])
            if m_id not in bucket:
                bucket.append(m_id)

        out: list[FaceClusterResponse] = []
        for c in clusters:
            media_ids = media_by_cluster.get(c.id, [])
            avatar_url = (
                build_signed_face_crop_url(c.representative_face_id)
                if c.representative_face_id and c.representative_face_id in face_has_crop
                else None
            )
            out.append(
                FaceClusterResponse(
                    id=c.id,
                    trip_id=c.trip_id,
                    user_id=c.user_id,
                    display_label=c.display_label,
                    representative_face_id=c.representative_face_id,
                    avatar_url=avatar_url,
                    face_count=c.face_count,
                    photo_count=len(media_ids),
                    media_ids=media_ids,
                    is_dismissed=c.is_dismissed,
                )
            )
        out.sort(
            key=lambda c: (-c.photo_count, -c.face_count, (c.display_label or "~").lower())
        )
        return out

    async def _sync_cluster_person_tags(
        self,
        cluster: FaceCluster,
        actor_id: UUID,
    ) -> None:
        if not cluster.display_label and cluster.user_id is None:
            return
        label = (cluster.display_label or "").strip()
        if cluster.user_id is not None and not label:
            user_map = await self.auth_service.get_users_by_ids([cluster.user_id])
            user = user_map.get(cluster.user_id)
            label = user.display_name if user else "Traveler"
        if not label:
            return

        media_ids = list(
            dict.fromkeys(
                (
                    await self.db.scalars(
                        select(MediaFace.media_id).where(MediaFace.cluster_id == cluster.id)
                    )
                ).all()
            )
        )
        if not media_ids:
            return

        existing_tags = (
            await self.db.scalars(
                select(MediaPersonTag).where(MediaPersonTag.media_id.in_(media_ids))
            )
        ).all()
        by_media: dict[UUID, list[MediaPersonTag]] = {}
        for t in existing_tags:
            by_media.setdefault(t.media_id, []).append(t)

        for m_id in media_ids:
            tags = by_media.get(m_id, [])
            already = False
            for t in tags:
                if cluster.user_id is not None and t.user_id == cluster.user_id:
                    already = True
                    break
                if (
                    cluster.user_id is None
                    and t.user_id is None
                    and t.display_label.lower() == label.lower()
                ):
                    already = True
                    break
            if not already:
                self.db.add(
                    MediaPersonTag(
                        media_id=m_id,
                        user_id=cluster.user_id,
                        display_label=label,
                        tagged_by=actor_id,
                    )
                )
        await self.db.commit()

    async def list_face_clusters(
        self,
        trip_id: UUID,
        user_id: UUID,
        *,
        include_dismissed: bool = False,
    ) -> list[FaceClusterResponse]:
        await self.trips_service.assert_trip_member(trip_id, user_id)
        return await self._serialize_face_clusters(trip_id, include_dismissed=include_dismissed)

    async def analyze_trip_faces(
        self,
        trip_id: UUID,
        user_id: UUID,
        *,
        force_rescan: bool = False,
    ) -> AnalyzeFacesResponse:
        await self.trips_service.assert_trip_member(
            trip_id,
            user_id,
            allowed_roles={"owner", "contributor"},
        )

        if force_rescan:
            old_faces = (
                await self.db.scalars(select(MediaFace).where(MediaFace.trip_id == trip_id))
            ).all()
            old_keys = [f.crop_storage_key for f in old_faces if f.crop_storage_key]
            for f in old_faces:
                await self.db.delete(f)
            old_clusters = (
                await self.db.scalars(select(FaceCluster).where(FaceCluster.trip_id == trip_id))
            ).all()
            for c in old_clusters:
                await self.db.delete(c)
            all_trip_items = (
                await self.db.scalars(select(MediaItem).where(MediaItem.trip_id == trip_id))
            ).all()
            for item in all_trip_items:
                item.faces_scanned = False
            await self.db.commit()
            for key in old_keys:
                await self.storage.delete(key)

        stmt = select(MediaItem).where(
            MediaItem.trip_id == trip_id,
            MediaItem.is_hidden.is_(False),
            MediaItem.processing_status == "ready",
        )
        if not force_rescan:
            stmt = stmt.where(MediaItem.faces_scanned.is_(False))
        items_to_scan = (await self.db.scalars(stmt.order_by(MediaItem.created_at.asc()))).all()

        variants = (
            await self.db.scalars(
                select(MediaVariant).where(
                    MediaVariant.media_id.in_([i.id for i in items_to_scan]),
                    MediaVariant.variant_type.in_(["display", "original"]),
                )
            )
            if items_to_scan
            else []
        )
        by_media: dict[UUID, dict[str, MediaVariant]] = {}
        for v in variants:
            by_media.setdefault(v.media_id, {})[v.variant_type] = v

        faces_detected = 0
        new_faces: list[MediaFace] = []

        for item in items_to_scan:
            vmap = by_media.get(item.id, {})
            chosen = vmap.get("display") or vmap.get("original")
            item.faces_scanned = True
            if chosen is None:
                continue
            try:
                raw_bytes = await self.storage.read_bytes(chosen.storage_key)
                detected_list = await self.face_engine.detect_and_embed(raw_bytes)
            except Exception:
                logger.exception("Face analysis failed for media item %s", item.id)
                continue

            for det in detected_list:
                face_id = uuid4()
                crop_key = f"trips/{trip_id}/faces/{face_id}.webp"
                await self.storage.save_bytes(crop_key, det.crop_webp, content_type="image/webp")
                face_row = MediaFace(
                    id=face_id,
                    media_id=item.id,
                    trip_id=trip_id,
                    bbox_x=det.bbox_x,
                    bbox_y=det.bbox_y,
                    bbox_w=det.bbox_w,
                    bbox_h=det.bbox_h,
                    confidence=det.confidence,
                    embedding=det.embedding,
                    crop_storage_key=crop_key,
                )
                self.db.add(face_row)
                new_faces.append(face_row)
                faces_detected += 1

        await self.db.flush()

        # Load existing clusters + centroids so named clusters persist & match newly added photos.
        existing_clusters = (
            await self.db.scalars(select(FaceCluster).where(FaceCluster.trip_id == trip_id))
        ).all()
        existing_faces = (
            await self.db.scalars(
                select(MediaFace).where(
                    MediaFace.trip_id == trip_id,
                    MediaFace.cluster_id.is_not(None),
                )
            )
        ).all()
        cluster_embs: dict[UUID, list[list[float]]] = {}
        for f in existing_faces:
            if f.cluster_id is not None:
                cluster_embs.setdefault(f.cluster_id, []).append(f.embedding)

        cluster_centroids: list[tuple[FaceCluster, list[float]]] = [
            (c, compute_centroid(cluster_embs[c.id]))
            for c in existing_clusters
            if cluster_embs.get(c.id)
        ]

        named_clusters_updated: set[UUID] = set()
        for face in new_faces:
            best_cluster: FaceCluster | None = None
            best_idx = -1
            best_sim = FACE_SIMILARITY_THRESHOLD
            for idx, (c, centroid) in enumerate(cluster_centroids):
                sim = cosine_similarity(face.embedding, centroid)
                if sim >= best_sim:
                    best_sim = sim
                    best_cluster = c
                    best_idx = idx

            if best_cluster is None:
                best_cluster = FaceCluster(
                    id=uuid4(),
                    trip_id=trip_id,
                    representative_face_id=face.id,
                    face_count=1,
                )
                self.db.add(best_cluster)
                await self.db.flush()
                cluster_embs[best_cluster.id] = [face.embedding]
                cluster_centroids.append((best_cluster, list(face.embedding)))
            else:
                embs = cluster_embs.setdefault(best_cluster.id, [])
                embs.append(face.embedding)
                cluster_centroids[best_idx] = (best_cluster, compute_centroid(embs))
                if best_cluster.display_label or best_cluster.user_id is not None:
                    named_clusters_updated.add(best_cluster.id)

            face.cluster_id = best_cluster.id

        await self.db.commit()
        await self._refresh_trip_face_clusters(trip_id)

        for c in existing_clusters:
            if c.id in named_clusters_updated:
                await self._sync_cluster_person_tags(c, user_id)

        serialized = await self._serialize_face_clusters(trip_id)
        return AnalyzeFacesResponse(
            scanned_photos=len(items_to_scan),
            faces_detected=faces_detected,
            clusters=serialized,
        )

    async def update_face_cluster(
        self,
        trip_id: UUID,
        cluster_id: UUID,
        actor_id: UUID,
        payload: UpdateFaceClusterRequest,
    ) -> list[FaceClusterResponse]:
        await self.trips_service.assert_trip_member(
            trip_id,
            actor_id,
            allowed_roles={"owner", "contributor"},
        )
        cluster = await self.db.scalar(
            select(FaceCluster).where(
                FaceCluster.id == cluster_id,
                FaceCluster.trip_id == trip_id,
            )
        )
        if cluster is None:
            raise NotFoundError("Face group not found")

        fields = payload.model_fields_set
        if "user_id" in fields:
            if payload.user_id is not None:
                try:
                    await self.trips_service.assert_trip_member(trip_id, payload.user_id)
                except ForbiddenError as exc:
                    raise ValidationDomainError(
                        "Linked user must be a member of this trip"
                    ) from exc
                user_map = await self.auth_service.get_users_by_ids([payload.user_id])
                linked = user_map.get(payload.user_id)
                cluster.user_id = payload.user_id
                if "display_label" not in fields or not payload.display_label:
                    cluster.display_label = linked.display_name if linked else "Traveler"
            else:
                cluster.user_id = None

        if "display_label" in fields:
            clean_label = payload.display_label.strip() if payload.display_label else ""
            cluster.display_label = clean_label or None

        if "is_dismissed" in fields and payload.is_dismissed is not None:
            cluster.is_dismissed = payload.is_dismissed

        await self.db.commit()
        await self._sync_cluster_person_tags(cluster, actor_id)
        return await self._serialize_face_clusters(trip_id)

    async def merge_face_clusters(
        self,
        trip_id: UUID,
        actor_id: UUID,
        payload: MergeFaceClustersRequest,
    ) -> list[FaceClusterResponse]:
        await self.trips_service.assert_trip_member(
            trip_id,
            actor_id,
            allowed_roles={"owner", "contributor"},
        )
        if payload.source_cluster_id == payload.target_cluster_id:
            raise ValidationDomainError("Choose two different face groups to merge")

        src = await self.db.scalar(
            select(FaceCluster).where(
                FaceCluster.id == payload.source_cluster_id,
                FaceCluster.trip_id == trip_id,
            )
        )
        dst = await self.db.scalar(
            select(FaceCluster).where(
                FaceCluster.id == payload.target_cluster_id,
                FaceCluster.trip_id == trip_id,
            )
        )
        if src is None or dst is None:
            raise NotFoundError("Face group not found")

        src_faces = (
            await self.db.scalars(select(MediaFace).where(MediaFace.cluster_id == src.id))
        ).all()
        for f in src_faces:
            f.cluster_id = dst.id

        if dst.user_id is None and src.user_id is not None:
            dst.user_id = src.user_id
        if not dst.display_label and src.display_label:
            dst.display_label = src.display_label

        await self.db.delete(src)
        await self.db.commit()
        await self._refresh_trip_face_clusters(trip_id)
        await self._sync_cluster_person_tags(dst, actor_id)
        return await self._serialize_face_clusters(trip_id)

    async def read_face_crop(
        self,
        face_id: UUID,
        *,
        user_id: UUID | None = None,
        exp: int | None = None,
        sig: str | None = None,
    ) -> tuple[bytes, str]:
        if exp is not None and sig is not None:
            if not verify_media_signature(face_id, "face_crop", exp, sig):
                raise ForbiddenError("Invalid or expired face crop signature")
        elif user_id is not None:
            face = await self.db.scalar(select(MediaFace).where(MediaFace.id == face_id))
            if face is None:
                raise NotFoundError("Face crop not found")
            await self.trips_service.assert_trip_member(face.trip_id, user_id)
        else:
            raise ForbiddenError("Authentication or signed token required")

        face = await self.db.scalar(select(MediaFace).where(MediaFace.id == face_id))
        if face is None or not face.crop_storage_key:
            raise NotFoundError("Face crop not found")
        return await self.storage.read_bytes(face.crop_storage_key), "image/webp"

    async def list_placed_media_for_timeline(self, trip_id: UUID) -> list[MediaItemResponse]:
        """Cross-domain read interface returning placed, ready photos chronologically."""
        items = (
            await self.db.scalars(
                select(MediaItem)
                .where(
                    MediaItem.trip_id == trip_id,
                    MediaItem.is_hidden.is_(False),
                    MediaItem.processing_status == "ready",
                    MediaItem.rescue_status == "placed",
                )
                .order_by(MediaItem.captured_at_utc.asc(), MediaItem.created_at.asc())
            )
        ).all()
        return await self._serialize_items(items)

    async def get_media_map_for_trip(self, trip_id: UUID) -> dict[UUID, MediaItemResponse]:
        """Cross-domain read interface returning visible ready media keyed by ID."""
        items = (
            await self.db.scalars(
                select(MediaItem).where(
                    MediaItem.trip_id == trip_id,
                    MediaItem.is_hidden.is_(False),
                    MediaItem.processing_status == "ready",
                )
            )
        ).all()
        serialized = await self._serialize_items(items)
        return {item.id: item for item in serialized}

    async def read_media_bytes_for_domain(
        self,
        media_id: UUID,
        preferred_variants: tuple[MediaVariantType, ...] = ("display", "original"),
    ) -> bytes | None:
        """Cross-domain read helper returning stored bytes for highlight export rendering."""
        variants = (
            await self.db.scalars(
                select(MediaVariant).where(
                    MediaVariant.media_id == media_id,
                    MediaVariant.variant_type.in_(preferred_variants),
                )
            )
        ).all()
        by_type = {v.variant_type: v for v in variants}
        for vtype in preferred_variants:
            variant = by_type.get(vtype)
            if variant is not None:
                return await self.storage.read_bytes(variant.storage_key)
        return None

    async def read_video_clip_bytes_for_domain(self, media_id: UUID) -> bytes | None:
        """Return transcoded or original MP4/video bytes if this media item is a video clip."""
        item = await self.db.scalar(select(MediaItem).where(MediaItem.id == media_id))
        if item is None or item.media_type != "video":
            return None
        return await self.read_media_bytes_for_domain(
            media_id,
            preferred_variants=("transcoded_720p", "original"),
        )

    async def stream_video_clip_to_path_for_domain(
        self,
        media_id: UUID,
        dest_path: Path,
    ) -> Path | None:
        """Stream transcoded/original video clip straight to disk without buffering in RAM."""
        item = await self.db.scalar(select(MediaItem).where(MediaItem.id == media_id))
        if item is None or item.media_type != "video":
            return None
        preferred = ("transcoded_720p", "original")
        variants = (
            await self.db.scalars(
                select(MediaVariant).where(
                    MediaVariant.media_id == media_id,
                    MediaVariant.variant_type.in_(preferred),
                )
            )
        ).all()
        by_type = {v.variant_type: v for v in variants}
        for vtype in preferred:
            variant = by_type.get(vtype)
            if variant is None:
                continue
            dest_path.parent.mkdir(parents=True, exist_ok=True)
            with dest_path.open("wb") as fh:
                async for chunk in self.storage.open_stream(variant.storage_key):
                    await asyncio.to_thread(fh.write, chunk)
            return dest_path
        return None
