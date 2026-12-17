"""Service layer and background export rendering for the highlights domain."""

from __future__ import annotations

import asyncio
import gc
import logging
import math
import tempfile
from collections.abc import Sequence
from datetime import UTC, datetime, timedelta
from pathlib import Path
from typing import Literal, cast
from uuid import UUID

from sqlalchemy import select, update
from sqlalchemy.ext.asyncio import AsyncSession, async_sessionmaker

from app.core.config import get_settings
from app.core.database import async_session_factory
from app.core.exceptions import ConflictError, NotFoundError, ValidationDomainError
from app.core.jobs import JobRunner
from app.core.security import build_signed_export_url, verify_media_signature
from app.core.storage import StorageBackend
from app.domains.auth.service import AuthService
from app.domains.highlights.ai_director import (
    direct_travel_reel,
    select_and_sequence_best_photos,
)
from app.domains.highlights.audio_engine import finalize_music_sfx_mix, prepare_music_track
from app.domains.highlights.html_renderer import (
    HtmlRenderInput,
    HtmlRenderPhoto,
    render_static_export_playwright,
)
from app.domains.highlights.map_renderer import render_animated_map_frames, render_route_map_png
from app.domains.highlights.models import ExportArtifact, HighlightCollection, HighlightItem
from app.domains.highlights.multi_agent import CreativeFormat, run_collaborative_pipeline
from app.domains.highlights.photo_enhancer import enhance_photo_bytes, maybe_upscale_with_hf
from app.domains.highlights.renderer import RenderPhotoEntry
from app.domains.highlights.schemas import (
    AIProvider,
    AudioMode,
    AutoReelRequest,
    ExportArtifactResponse,
    ExportFormat,
    ExportStatus,
    HighlightCollectionCreateRequest,
    HighlightCollectionResponse,
    HighlightCollectionUpdateRequest,
    HighlightItemInput,
    HighlightItemResponse,
    HighlightTheme,
    MusicMood,
    SocialPlatform,
    StudioThemeId,
)
from app.domains.highlights.themes import STUDIO_THEMES, select_dynamic_theme
from app.domains.highlights.video_renderer import (
    PLATFORM_SPECS,
    build_edit_timeline,
    render_directed_reel_mp4,
)
from app.domains.media.service import MediaService
from app.domains.timeline.service import TimelineService
from app.domains.trips.service import TripsService

logger = logging.getLogger(__name__)

# Serialize heavy Chromium/FFmpeg/Pillow export renders globally so concurrent requests never OOM the worker.
_EXPORT_RENDER_LOCK = asyncio.Lock()
_ACTIVE_EXPORT_STALE_AFTER = timedelta(minutes=10)


def _is_valid_lat_lon(lat: float | None, lon: float | None) -> bool:
    if lat is None or lon is None or not (math.isfinite(lat) and math.isfinite(lon)):
        return False
    if not (-85.0 <= lat <= 85.0 and -180.0 <= lon <= 180.0):
        return False
    if abs(lat) < 1e-6 and abs(lon) < 1e-6:
        return False
    return True


def _collect_route_coords(
    selected_items: list[HighlightItem],
    stop_map: dict[UUID, object],
    media_map: dict[UUID, object],
    playback_stops: Sequence[object],
) -> list[tuple[float, float]]:
    """Build accurate deduplicated (lat, lon) stop points for this collection."""
    pts: list[tuple[float, float]] = []
    seen_stops: set[UUID] = set()
    for item in selected_items:
        lat: float | None = None
        lon: float | None = None
        if item.stop_id and item.stop_id in seen_stops:
            continue
        stop = stop_map.get(item.stop_id) if item.stop_id else None
        if stop is not None and item.stop_id:
            seen_stops.add(item.stop_id)
            lat = getattr(stop, "smoothed_latitude", None)
            lon = getattr(stop, "smoothed_longitude", None)
        if not _is_valid_lat_lon(lat, lon):
            media = media_map.get(item.media_id)
            if media is not None:
                lat = getattr(media, "latitude", None)
                lon = getattr(media, "longitude", None)
        if _is_valid_lat_lon(lat, lon):
            cand = (float(lat), float(lon))  # type: ignore[arg-type]
            # Merge near-identical points within ~120m so numbered pins don't pile on top of each other
            if not any(
                abs(cand[0] - p[0]) < 0.0011 and abs(cand[1] - p[1]) < 0.0011 for p in pts
            ):
                pts.append(cand)
    if pts:
        return pts

    fallback_pts: list[tuple[float, float]] = []
    for s in playback_stops:
        lat = getattr(s, "latitude", None)
        lon = getattr(s, "longitude", None)
        if _is_valid_lat_lon(lat, lon):
            fallback_pts.append((float(lat), float(lon)))  # type: ignore[arg-type]
    return fallback_pts


async def render_export_artifact_job(
    artifact_id: UUID,
    storage: StorageBackend,
    session_factory: async_sessionmaker[AsyncSession] = async_session_factory,
) -> None:
    """Background task rendering a highlight PNG/MP4 artifact into StorageBackend one at a time."""
    async with _EXPORT_RENDER_LOCK:
        await _run_render_export_artifact_job(artifact_id, storage, session_factory)


async def _run_render_export_artifact_job(
    artifact_id: UUID,
    storage: StorageBackend,
    session_factory: async_sessionmaker[AsyncSession] = async_session_factory,
) -> None:
    async with session_factory() as db:
        artifact = await db.scalar(select(ExportArtifact).where(ExportArtifact.id == artifact_id))
        if artifact is None:
            return

        collection = await db.scalar(
            select(HighlightCollection).where(HighlightCollection.id == artifact.collection_id)
        )
        if collection is None:
            artifact.status = "failed"
            artifact.error_message = "Highlight collection no longer exists"
            await db.commit()
            return

        artifact.status = "processing"
        await db.commit()

        try:
            auth_service = AuthService(db)
            trips_service = TripsService(db, auth_service)
            media_service = MediaService(db, storage, trips_service, auth_service)
            timeline_service = TimelineService(db, trips_service, media_service)

            trip_detail = await trips_service.get_trip_detail(
                collection.trip_id, collection.created_by
            )
            media_map = await media_service.get_media_map_for_trip(collection.trip_id)
            stop_map = await timeline_service.get_stop_summary_map(collection.trip_id)
            playback = await timeline_service.get_playback(
                collection.trip_id, collection.created_by
            )

            items = (
                await db.scalars(
                    select(HighlightItem)
                    .where(HighlightItem.collection_id == collection.id)
                    .order_by(HighlightItem.sort_order.asc())
                )
            ).all()

            photo_entries: list[RenderPhotoEntry] = []
            selected_items: list[HighlightItem] = []
            place_labels: list[str] = []
            is_reel = artifact.export_format == "social_reel_mp4"
            target_items = list(items[: (24 if is_reel else 10)])

            with tempfile.TemporaryDirectory(prefix="triptale_export_") as export_tmp_dir:
                export_tmp_path = Path(export_tmp_dir)
                for item in target_items:
                    raw_bytes = await media_service.read_media_bytes_for_domain(item.media_id)
                    if not raw_bytes:
                        continue
                    m = media_map.get(item.media_id)
                    stop = stop_map.get(item.stop_id) if item.stop_id else None
                    place = (
                        (stop.place_name or stop.title) if stop else (m.place_name if m else None)
                    )
                    if place and place not in place_labels:
                        place_labels.append(place)
                    vid_path: Path | None = None
                    if is_reel and m and m.media_type == "video":
                        vid_path = await media_service.stream_video_clip_to_path_for_domain(
                            item.media_id,
                            export_tmp_path / f"clip_{item.media_id}.mp4",
                        )
                    selected_items.append(item)
                    photo_entries.append(
                        RenderPhotoEntry(
                            image_bytes=raw_bytes,
                            caption=item.caption_override or (m.caption if m else None),
                            place_name=place,
                            video_path=vid_path,
                        )
                    )

                if not photo_entries:
                    raise ValueError("No downloadable photos available in this collection")

                for s in playback.stops:
                    label = s.place_name or s.title
                    if label and label not in place_labels:
                        place_labels.append(label)

                route_coords = _collect_route_coords(
                    selected_items,
                    stop_map,
                    media_map,
                    playback.stops,
                )

                trip_info = trip_detail.trip
                if trip_info.start_date and trip_info.end_date:
                    date_range = f"{trip_info.start_date} – {trip_info.end_date}"
                elif trip_info.start_date:
                    date_range = str(trip_info.start_date)
                else:
                    date_range = ""

                opts = artifact.export_options if isinstance(artifact.export_options, dict) else {}
                map_cache_dir = Path(get_settings().storage_local_dir) / "_map_cache"
                if is_reel:
                    settings = get_settings()
                    platform = cast(SocialPlatform, opts.get("platform") or "instagram_reels")
                    if platform not in PLATFORM_SPECS:
                        platform = "instagram_reels"
                    spec = PLATFORM_SPECS[platform]
                    if settings.reel_low_memory_mode:
                        render_w = ((spec.width * 2) // 3) & ~1
                        render_h = ((spec.height * 2) // 3) & ~1
                    else:
                        render_w, render_h = spec.width, spec.height
                    mood = cast(MusicMood, opts.get("music_mood") or spec.default_mood)
                    ai_provider = cast(AIProvider, opts.get("ai_provider") or "auto")
                    audio_mode = cast(AudioMode, opts.get("audio_mode") or "music_and_sfx")
                    req_theme = opts.get("studio_theme_id")
                    req_theme_id = (
                        cast(StudioThemeId, req_theme)
                        if isinstance(req_theme, str) and req_theme in STUDIO_THEMES
                        else None
                    )

                    chosen_photos = photo_entries[:24]
                    studio_theme, _palette = await asyncio.to_thread(
                        select_dynamic_theme,
                        images_bytes=[p.image_bytes for p in chosen_photos[:6]],
                        scene_hint=" ".join([collection.title, *place_labels[:4]]),
                        requested_theme_id=req_theme_id,
                        fallback_highlight_theme=cast(HighlightTheme, collection.theme),
                    )
                    plan = await direct_travel_reel(
                        settings=settings,
                        ai_provider=ai_provider,
                        platform=platform,
                        mood=mood,
                        title=collection.title,
                        subtitle=collection.subtitle,
                        photos=chosen_photos,
                    )

                    # Animated real-tile route map opener when trip stops have coordinates
                    map_frames = None
                    if len(route_coords) >= 2:
                        opener_frames = 21 if settings.app_env == "test" else 54
                        map_frames = await render_animated_map_frames(
                            stops=route_coords,
                            width=render_w,
                            height=render_h,
                            num_frames=opener_frames,
                            style=studio_theme.map_style,
                            bg_hex=studio_theme.bg_hex,
                            surface_hex=studio_theme.surface_hex,
                            ink_hex=studio_theme.ink_hex,
                            accent_hex=studio_theme.accent_hex,
                            tint_hex=studio_theme.tint_hex,
                            is_dark=studio_theme.is_dark,
                            title=plan.hook_title,
                            cache_dir=map_cache_dir,
                            allow_network=settings.app_env != "test",
                        )

                    intro_frames = len(map_frames) if map_frames else 0
                    approx_sec = max(
                        6.0, len(chosen_photos) * 1.9 + (intro_frames / spec.fps) + 2.0
                    )
                    music_pcm, beat_times, music_source = await prepare_music_track(
                        settings=settings,
                        mood=mood,
                        music_query=plan.music_query,
                        duration_sec=approx_sec,
                    )

                    # Snap variable edit cuts directly onto detected musical beats
                    shots, cut_times, total_frames = build_edit_timeline(
                        num_clips=len(chosen_photos),
                        fps=spec.fps,
                        spec=spec,
                        clips_meta=plan.clips,
                        beat_times=beat_times,
                        intro_frames=intro_frames,
                    )
                    exact_sec = max(1.5, total_frames / spec.fps)
                    exact_samples = int(exact_sec * 44100) + 1
                    trimmed_music = (
                        music_pcm[:exact_samples] if len(music_pcm) >= exact_samples else music_pcm
                    )

                    acc_hex = studio_theme.accent_hex.lstrip("#")
                    accent_rgb = (
                        (int(acc_hex[0:2], 16), int(acc_hex[2:4], 16), int(acc_hex[4:6], 16))
                        if len(acc_hex) == 6
                        else (29, 78, 216)
                    )

                    wav_path = export_tmp_path / "master_mix.wav"
                    mixed = await finalize_music_sfx_mix(
                        settings=settings,
                        music=trimmed_music,
                        music_source=music_source,
                        beat_times=beat_times,
                        cut_times=cut_times,
                        audio_mode=audio_mode,
                        duration_sec=exact_sec,
                        out_wav_path=wav_path,
                    )
                    out_bytes = await asyncio.to_thread(
                        render_directed_reel_mp4,
                        platform=platform,
                        theme=cast(HighlightTheme, collection.theme),
                        date_range=date_range,
                        photos=chosen_photos,
                        plan=plan,
                        shots=shots,
                        total_frames=total_frames,
                        audio_wav_path=mixed.wav_path,
                        beat_times=mixed.beat_times,
                        map_frames=map_frames,
                        tint_hex=studio_theme.tint_hex,
                        accent_rgb=accent_rgb,
                        target_width=render_w,
                        target_height=render_h,
                    )
                    chosen_photos.clear()
                    photo_entries.clear()
                    map_frames = None
                    gc.collect()

                    artifact.export_options = {
                        **opts,
                        "director_provider": plan.provider_used,
                        "studio_theme_id": studio_theme.id,
                        "studio_theme_name": studio_theme.name,
                        "music_source": mixed.music_source,
                        "sfx_source": mixed.sfx_source,
                        "hook_title": plan.hook_title,
                        "color_grade": plan.color_grade,
                        "resolution": f"{render_w}x{render_h}@{spec.fps}fps",
                    }
                    mime_type = "video/mp4"
                    ext = "mp4"
                else:
                    settings = get_settings()
                    fmt = cast(ExportFormat, artifact.export_format)
                    ai_provider = cast(AIProvider, opts.get("ai_provider") or "auto")
                    req_theme = opts.get("studio_theme_id")
                    req_theme_id = (
                        cast(StudioThemeId, req_theme)
                        if isinstance(req_theme, str) and req_theme in STUDIO_THEMES
                        else None
                    )
                    fmt_map: dict[str, CreativeFormat] = {
                        "story_9x16_png": "story_9x16_card",
                        "summary_card_png": "summary_card",
                        "photo_frame_png": "photo_frame",
                    }
                    c_fmt = fmt_map.get(fmt, "summary_card")
                    col_records = [
                        (str(it.media_id), entry)
                        for it, entry in zip(selected_items[:10], photo_entries[:10], strict=False)
                    ]
                    ma_res = await run_collaborative_pipeline(
                        settings=settings,
                        ai_provider=ai_provider,
                        creative_format=c_fmt,
                        trip_title=collection.title,
                        place_labels=place_labels,
                        records=col_records,
                        forced_theme_id=req_theme_id,
                        fallback_highlight_theme=cast(HighlightTheme, collection.theme),
                    )
                    studio_theme = ma_res.layout.studio_theme

                    # Match exact container aspect ratios in html_renderer.py so pins near borders never clip
                    if fmt == "summary_card_png":
                        map_w, map_h = (600, 332)
                    elif fmt == "photo_frame_png":
                        map_w, map_h = (440, 340)
                    else:
                        map_w, map_h = (468, 366)
                    map_png_bytes, map_source = await render_route_map_png(
                        stops=route_coords,
                        width=map_w,
                        height=map_h,
                        style=studio_theme.map_style,
                        bg_hex=studio_theme.bg_hex,
                        surface_hex=studio_theme.surface_hex,
                        ink_hex=studio_theme.ink_hex,
                        accent_hex=studio_theme.accent_hex,
                        tint_hex=studio_theme.tint_hex,
                        is_dark=studio_theme.is_dark,
                        cache_dir=map_cache_dir,
                        allow_network=settings.app_env != "test",
                    )

                    html_photos: list[HtmlRenderPhoto] = []
                    for idx, ((_mid, entry), slot) in enumerate(
                        zip(col_records, ma_res.curator.slots, strict=False)
                    ):
                        raw_src = entry.image_bytes
                        if settings.app_env != "test" and settings.hf_token:
                            raw_src = await maybe_upscale_with_hf(raw_src, settings.hf_token)
                        enhanced_bytes = await asyncio.to_thread(
                            enhance_photo_bytes,
                            raw_src,
                            theme_tint_hex=studio_theme.tint_hex,
                            tint_strength=studio_theme.tint_strength,
                        )
                        cap = (
                            ma_res.copy.captions[idx]
                            if idx < len(ma_res.copy.captions)
                            else (entry.caption or entry.place_name or "Travel Frame")
                        )
                        html_photos.append(
                            HtmlRenderPhoto(
                                image_bytes=enhanced_bytes,
                                caption=cap,
                                place_name=slot.place_name,
                                focal_x=slot.focal_x,
                                focal_y=slot.focal_y,
                                is_portrait=slot.is_portrait,
                            )
                        )

                    render_input = HtmlRenderInput(
                        theme=studio_theme,
                        palette_metrics=ma_res.palette_metrics,
                        headline=ma_res.copy.headline,
                        subtitle=ma_res.copy.subtitle,
                        editorial_note=ma_res.copy.editorial_note,
                        date_range=date_range,
                        place_labels=place_labels,
                        route_coords=route_coords,
                        map_png_bytes=map_png_bytes,
                        photos=html_photos,
                        layout_variant=ma_res.layout.layout_variant,
                    )
                    out_bytes = await asyncio.to_thread(
                        render_static_export_playwright,
                        export_format=cast(
                            Literal["story_9x16_png", "summary_card_png", "photo_frame_png"], fmt
                        ),
                        data=render_input,
                        include_fonts=settings.app_env != "test",
                    )
                    mime_type = "image/png"
                    ext = "png"
                    artifact.export_options = {
                        **opts,
                        "ai_provider": ai_provider,
                        "studio_theme_id": studio_theme.id,
                        "studio_theme_name": studio_theme.name,
                        "map_source": map_source,
                        "agents_summary": ma_res.agents_summary,
                        "qa_score": ma_res.critic.qa_score,
                        "revisions_done": ma_res.revisions_done,
                        "layout_variant": ma_res.layout.layout_variant,
                        "atmosphere": ma_res.layout.atmosphere,
                        "headline": ma_res.copy.headline,
                    }

            storage_key = (
                f"trips/{collection.trip_id}/highlights/{collection.id}/{artifact.id}.{ext}"
            )
            await storage.save_bytes(storage_key, out_bytes, content_type=mime_type)
            artifact.storage_key = storage_key
            artifact.mime_type = mime_type
            artifact.status = "ready"
            artifact.error_message = None
            await db.commit()
        except Exception as exc:
            logger.exception("Highlight export generation failed for %s", artifact_id)
            await db.rollback()
            failed = await db.scalar(select(ExportArtifact).where(ExportArtifact.id == artifact_id))
            if failed is not None:
                failed.status = "failed"
                failed.error_message = str(exc)[:400]
                await db.commit()
        finally:
            gc.collect()


class HighlightsService:
    """Manages curated highlight collections and PNG/PDF highlight exports."""

    def __init__(
        self,
        db: AsyncSession,
        storage: StorageBackend,
        trips_service: TripsService,
        media_service: MediaService,
        timeline_service: TimelineService,
        auth_service: AuthService,
        session_factory: async_sessionmaker[AsyncSession] = async_session_factory,
    ) -> None:
        self.db = db
        self.storage = storage
        self.trips_service = trips_service
        self.media_service = media_service
        self.timeline_service = timeline_service
        self.auth_service = auth_service
        self.session_factory = session_factory

    async def _get_collection_or_404(self, collection_id: UUID) -> HighlightCollection:
        col = await self.db.scalar(
            select(HighlightCollection).where(HighlightCollection.id == collection_id)
        )
        if col is None:
            raise NotFoundError("Highlight collection not found")
        return col

    async def _serialize_collections(
        self,
        trip_id: UUID,
        collections: Sequence[HighlightCollection],
    ) -> list[HighlightCollectionResponse]:
        if not collections:
            return []

        col_ids = [c.id for c in collections]
        user_map = await self.auth_service.get_users_by_ids(c.created_by for c in collections)
        media_map = await self.media_service.get_media_map_for_trip(trip_id)
        stop_map = await self.timeline_service.get_stop_summary_map(trip_id)

        item_rows = (
            await self.db.scalars(
                select(HighlightItem)
                .where(HighlightItem.collection_id.in_(col_ids))
                .order_by(HighlightItem.sort_order.asc())
            )
        ).all()
        items_by_col: dict[UUID, list[HighlightItemResponse]] = {}
        for row in item_rows:
            media = media_map.get(row.media_id)
            stop = stop_map.get(row.stop_id) if row.stop_id else None
            stop_label = (stop.place_name or stop.title) if stop else None
            items_by_col.setdefault(row.collection_id, []).append(
                HighlightItemResponse(
                    id=row.id,
                    media_id=row.media_id,
                    stop_id=row.stop_id,
                    stop_title=stop_label,
                    place_name=stop_label or (media.place_name if media else None),
                    caption_override=row.caption_override,
                    sort_order=row.sort_order,
                    thumb_url=media.thumb_url if media else None,
                    display_url=media.display_url if media else None,
                )
            )

        artifact_rows = (
            await self.db.scalars(
                select(ExportArtifact)
                .where(ExportArtifact.collection_id.in_(col_ids))
                .order_by(ExportArtifact.created_at.desc())
            )
        ).all()
        artifacts_by_col: dict[UUID, list[ExportArtifactResponse]] = {}
        valid_formats = {"story_9x16_png", "summary_card_png", "photo_frame_png", "social_reel_mp4"}
        valid_platforms = {"instagram_reels", "tiktok", "square_feed"}
        stale_cutoff = datetime.now(UTC) - timedelta(minutes=4)
        stale_ids: list[UUID] = []

        for art in artifact_rows:
            if art.export_format not in valid_formats:
                continue
            status_val = art.status
            err_msg = art.error_message
            updated_at = art.updated_at
            if updated_at.tzinfo is None:
                updated_at = updated_at.replace(tzinfo=UTC)
            if status_val in ("queued", "processing") and updated_at < stale_cutoff:
                status_val = "failed"
                err_msg = err_msg or "Render interrupted — click to generate again."
                stale_ids.append(art.id)

            opts_val = dict(art.export_options) if isinstance(art.export_options, dict) else None
            if opts_val and isinstance(opts_val.get("platform"), str):
                plat = opts_val["platform"]
                if plat == "youtube_shorts":
                    opts_val["platform"] = "instagram_reels"
                elif plat == "youtube_landscape" or plat not in valid_platforms:
                    opts_val["platform"] = "square_feed"

            artifacts_by_col.setdefault(art.collection_id, []).append(
                ExportArtifactResponse(
                    id=art.id,
                    collection_id=art.collection_id,
                    export_format=cast(ExportFormat, art.export_format),
                    status=cast(ExportStatus, status_val),
                    mime_type=art.mime_type,
                    export_options=opts_val,
                    download_url=(
                        build_signed_export_url(art.id)
                        if status_val == "ready" and art.storage_key
                        else None
                    ),
                    error_message=err_msg,
                    created_at=art.created_at,
                    updated_at=art.updated_at,
                )
            )

        if stale_ids:
            await self.db.execute(
                update(ExportArtifact)
                .where(ExportArtifact.id.in_(stale_ids))
                .values(
                    status="failed",
                    error_message="Render interrupted — click to generate again.",
                )
            )
            await self.db.commit()

        valid_themes = {"nostalgic_film", "clean_editorial", "warm_postcard"}
        out: list[HighlightCollectionResponse] = []
        for col in collections:
            creator = user_map.get(col.created_by)
            safe_theme = col.theme if col.theme in valid_themes else "clean_editorial"
            out.append(
                HighlightCollectionResponse(
                    id=col.id,
                    trip_id=col.trip_id,
                    created_by=col.created_by,
                    creator_name=creator.display_name if creator else "Traveler",
                    title=col.title,
                    subtitle=col.subtitle,
                    theme=cast(HighlightTheme, safe_theme),
                    items=items_by_col.get(col.id, []),
                    artifacts=artifacts_by_col.get(col.id, []),
                    created_at=col.created_at,
                    updated_at=col.updated_at,
                )
            )
        return out

    async def _validate_and_replace_items(
        self,
        trip_id: UUID,
        collection_id: UUID,
        inputs: Sequence[HighlightItemInput],
    ) -> None:
        media_map = await self.media_service.get_media_map_for_trip(trip_id)
        stop_map = await self.timeline_service.get_stop_summary_map(trip_id)

        old_rows = (
            await self.db.scalars(
                select(HighlightItem).where(HighlightItem.collection_id == collection_id)
            )
        ).all()
        for row in old_rows:
            await self.db.delete(row)

        seen_media: set[UUID] = set()
        order = 0
        for item_in in inputs:
            if item_in.media_id in seen_media:
                continue
            if item_in.media_id not in media_map:
                raise ValidationDomainError("Selected photo is not available in this trip")
            if item_in.stop_id is not None and item_in.stop_id not in stop_map:
                raise ValidationDomainError("Selected stop does not belong to this trip")
            seen_media.add(item_in.media_id)
            self.db.add(
                HighlightItem(
                    collection_id=collection_id,
                    media_id=item_in.media_id,
                    stop_id=item_in.stop_id,
                    caption_override=(
                        item_in.caption_override.strip() if item_in.caption_override else None
                    ),
                    sort_order=order,
                )
            )
            order += 1

        if order == 0:
            raise ValidationDomainError("Select at least one photo for highlights")

    async def list_collections(
        self,
        trip_id: UUID,
        user_id: UUID,
    ) -> list[HighlightCollectionResponse]:
        await self.trips_service.assert_trip_member(trip_id, user_id)
        rows = (
            await self.db.scalars(
                select(HighlightCollection)
                .where(HighlightCollection.trip_id == trip_id)
                .order_by(HighlightCollection.created_at.desc())
            )
        ).all()
        return await self._serialize_collections(trip_id, rows)

    async def create_collection(
        self,
        trip_id: UUID,
        actor_id: UUID,
        payload: HighlightCollectionCreateRequest,
    ) -> HighlightCollectionResponse:
        await self.trips_service.assert_trip_member(
            trip_id,
            actor_id,
            allowed_roles={"owner", "contributor"},
        )
        await self._ensure_no_active_export(trip_id)
        col = HighlightCollection(
            trip_id=trip_id,
            created_by=actor_id,
            title=payload.title.strip(),
            subtitle=payload.subtitle.strip() if payload.subtitle else None,
            theme=payload.theme,
        )
        self.db.add(col)
        await self.db.flush()
        await self._validate_and_replace_items(trip_id, col.id, payload.items)
        await self.db.commit()
        await self.db.refresh(col)
        return (await self._serialize_collections(trip_id, [col]))[0]

    async def update_collection(
        self,
        collection_id: UUID,
        actor_id: UUID,
        payload: HighlightCollectionUpdateRequest,
    ) -> HighlightCollectionResponse:
        col = await self._get_collection_or_404(collection_id)
        await self.trips_service.assert_trip_member(
            col.trip_id,
            actor_id,
            allowed_roles={"owner", "contributor"},
        )
        fields = payload.model_fields_set
        if "title" in fields and payload.title:
            col.title = payload.title.strip()
        if "subtitle" in fields:
            col.subtitle = payload.subtitle.strip() if payload.subtitle else None
        if "theme" in fields and payload.theme:
            col.theme = payload.theme
        if "items" in fields and payload.items is not None:
            await self._validate_and_replace_items(col.trip_id, col.id, payload.items)

        await self.db.commit()
        await self.db.refresh(col)
        return (await self._serialize_collections(col.trip_id, [col]))[0]

    async def delete_collection(self, collection_id: UUID, actor_id: UUID) -> None:
        col = await self._get_collection_or_404(collection_id)
        await self.trips_service.assert_trip_member(
            col.trip_id,
            actor_id,
            allowed_roles={"owner", "contributor"},
        )
        artifacts = (
            await self.db.scalars(
                select(ExportArtifact).where(ExportArtifact.collection_id == col.id)
            )
        ).all()
        keys = [a.storage_key for a in artifacts if a.storage_key]
        await self.db.delete(col)
        await self.db.commit()
        for key in keys:
            await self.storage.delete(key)

    async def _ensure_no_active_export(self, trip_id: UUID) -> None:
        cutoff = datetime.now(UTC) - _ACTIVE_EXPORT_STALE_AFTER
        # Auto-expire orphaned jobs older than 10 minutes (e.g., container restart mid-render)
        await self.db.execute(
            update(ExportArtifact)
            .where(
                ExportArtifact.collection_id.in_(
                    select(HighlightCollection.id).where(HighlightCollection.trip_id == trip_id)
                ),
                ExportArtifact.status.in_(("queued", "processing")),
                ExportArtifact.updated_at < cutoff,
            )
            .values(
                status="failed",
                error_message="Previous render timed out cleanly so you can retry.",
            )
        )
        active = await self.db.scalar(
            select(ExportArtifact)
            .join(HighlightCollection, HighlightCollection.id == ExportArtifact.collection_id)
            .where(
                HighlightCollection.trip_id == trip_id,
                ExportArtifact.status.in_(("queued", "processing")),
            )
        )
        if active is not None:
            raise ConflictError(
                "Another reel or print export is already generating for this trip. Please wait until it finishes."
            )

    async def generate_export(
        self,
        collection_id: UUID,
        actor_id: UUID,
        export_format: ExportFormat,
        job_runner: JobRunner,
        *,
        platform: SocialPlatform | None = None,
        music_mood: MusicMood | None = None,
        audio_mode: AudioMode = "music_and_sfx",
        ai_provider: AIProvider = "auto",
        studio_theme_id: StudioThemeId | None = None,
    ) -> ExportArtifactResponse:
        col = await self._get_collection_or_404(collection_id)
        await self.trips_service.assert_trip_member(
            col.trip_id,
            actor_id,
            allowed_roles={"owner", "contributor"},
        )
        await self._ensure_no_active_export(col.trip_id)
        export_options: dict[str, object] = {"ai_provider": ai_provider}
        if studio_theme_id:
            export_options["studio_theme_id"] = studio_theme_id
        if export_format == "social_reel_mp4":
            resolved_platform: SocialPlatform = platform or "instagram_reels"
            export_options.update(
                {
                    "platform": resolved_platform,
                    "music_mood": music_mood or PLATFORM_SPECS[resolved_platform].default_mood,
                    "audio_mode": audio_mode,
                }
            )
        artifact = ExportArtifact(
            collection_id=col.id,
            export_format=export_format,
            status="queued",
            export_options=export_options,
        )
        self.db.add(artifact)
        await self.db.commit()
        await self.db.refresh(artifact)

        job_runner.enqueue(
            render_export_artifact_job,
            artifact.id,
            self.storage,
            self.session_factory,
        )
        return ExportArtifactResponse(
            id=artifact.id,
            collection_id=artifact.collection_id,
            export_format=cast(ExportFormat, artifact.export_format),
            status=cast(ExportStatus, artifact.status),
            mime_type=artifact.mime_type,
            export_options=artifact.export_options,
            download_url=None,
            error_message=None,
            created_at=artifact.created_at,
            updated_at=artifact.updated_at,
        )

    async def read_artifact_bytes(
        self,
        artifact_id: UUID,
        *,
        user_id: UUID | None = None,
        exp: int | None = None,
        sig: str | None = None,
    ) -> tuple[bytes, str, str]:
        artifact = await self.db.scalar(
            select(ExportArtifact).where(ExportArtifact.id == artifact_id)
        )
        if artifact is None or artifact.status != "ready" or not artifact.storage_key:
            raise NotFoundError("Export artifact is not ready")

        col = await self._get_collection_or_404(artifact.collection_id)
        if exp is not None and sig is not None:
            if not verify_media_signature(artifact_id, "highlight_export", exp, sig):
                raise NotFoundError("Invalid or expired download link")
        elif user_id is not None:
            await self.trips_service.assert_trip_member(col.trip_id, user_id)
        else:
            raise NotFoundError("Authentication or signed token required")

        data = await self.storage.read_bytes(artifact.storage_key)
        ext = "mp4" if artifact.export_format == "social_reel_mp4" else "png"
        slug = "".join(c if c.isalnum() or c in "-_" else "_" for c in col.title).strip("_")
        filename = f"{slug or 'triptale'}_{artifact.export_format}.{ext}"
        return data, artifact.mime_type or "application/octet-stream", filename

    async def delete_artifact(self, artifact_id: UUID, actor_id: UUID) -> None:
        """Delete a single generated Video Reel, Card, Story Poster, or Wall Frame."""
        artifact = await self.db.scalar(
            select(ExportArtifact).where(ExportArtifact.id == artifact_id)
        )
        if artifact is None:
            raise NotFoundError("Export artifact not found")
        col = await self._get_collection_or_404(artifact.collection_id)
        await self.trips_service.assert_trip_member(
            col.trip_id,
            actor_id,
            allowed_roles={"owner", "contributor"},
        )
        storage_key = artifact.storage_key
        await self.db.delete(artifact)
        await self.db.commit()
        if storage_key:
            await self.storage.delete(storage_key)

    async def auto_create_and_render_reel(
        self,
        trip_id: UUID,
        actor_id: UUID,
        payload: AutoReelRequest,
        job_runner: JobRunner,
    ) -> HighlightCollectionResponse:
        """AI picks best photos, orders them into an arc, saves collection, and queues 1080p MP4."""
        await self.trips_service.assert_trip_member(
            trip_id,
            actor_id,
            allowed_roles={"owner", "contributor"},
        )
        await self._ensure_no_active_export(trip_id)
        trip_detail = await self.trips_service.get_trip_detail(trip_id, actor_id)
        media_list = await self.media_service.list_trip_media(
            trip_id, actor_id, include_hidden=False
        )
        ready_media = [m for m in media_list if m.processing_status == "ready"]
        if not ready_media:
            raise ValidationDomainError("Upload photos to the trip before running AI Auto-Edit")

        candidates: list[tuple[str, RenderPhotoEntry]] = []
        stop_lookup: dict[UUID, UUID | None] = {}
        timeline = await self.timeline_service.get_timeline(trip_id, actor_id)
        for stop in timeline.stops:
            for sm in stop.media:
                stop_lookup[sm.id] = stop.id

        for m in ready_media[:24]:
            raw = await self.media_service.read_media_bytes_for_domain(m.id)
            if not raw:
                continue
            candidates.append(
                (
                    str(m.id),
                    RenderPhotoEntry(
                        image_bytes=raw,
                        caption=m.caption,
                        place_name=m.place_name,
                    ),
                )
            )
        if not candidates:
            raise ValidationDomainError("No readable trip photos found for AI Auto-Edit")

        curated = await select_and_sequence_best_photos(
            settings=get_settings(),
            ai_provider=payload.ai_provider,
            trip_title=trip_detail.trip.title,
            candidates=candidates,
            max_clips=payload.max_clips,
        )
        chosen_inputs = [
            HighlightItemInput(
                media_id=UUID(mid),
                stop_id=stop_lookup.get(UUID(mid)),
            )
            for mid in curated.media_ids
        ]

        auto_sub = f"AI Selected ({curated.provider_used}) · {curated.suggested_subtitle}"
        created = await self.create_collection(
            trip_id=trip_id,
            actor_id=actor_id,
            payload=HighlightCollectionCreateRequest(
                title=(payload.title or curated.suggested_title).strip()[:160],
                subtitle=auto_sub[:400],
                theme=payload.theme,
                items=chosen_inputs,
            ),
        )
        await self.generate_export(
            collection_id=created.id,
            actor_id=actor_id,
            export_format="social_reel_mp4",
            job_runner=job_runner,
            platform=payload.platform,
            music_mood=payload.music_mood,
            audio_mode=payload.audio_mode,
            ai_provider=payload.ai_provider,
            studio_theme_id=payload.studio_theme_id,
        )
        refreshed = await self.list_collections(trip_id=trip_id, user_id=actor_id)
        for item in refreshed:
            if item.id == created.id:
                return item
        return created
