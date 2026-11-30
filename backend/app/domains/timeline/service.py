"""Service layer for the timeline domain: clustering, route smoothing, stops, and chapters."""

from collections.abc import AsyncIterator
from datetime import datetime
from typing import cast
from uuid import UUID
from zoneinfo import ZoneInfo, ZoneInfoNotFoundError

from sqlalchemy import select
from sqlalchemy.ext.asyncio import AsyncSession

from app.core.exceptions import NotFoundError, ValidationDomainError
from app.domains.media.schemas import MediaItemResponse
from app.domains.media.service import MediaService
from app.domains.timeline.clustering import (
    PlacedPoint,
    cluster_placed_points,
    smooth_route_coordinates,
)
from app.domains.timeline.models import Chapter, Stop, StopMedia
from app.domains.timeline.schemas import (
    ChapterCreateRequest,
    ChapterResponse,
    ChapterType,
    ChapterUpdateRequest,
    ContributorSummary,
    GeoJsonLineStringGeometry,
    GeoJsonPointGeometry,
    MergeStopsRequest,
    PlaybackBounds,
    PlaybackMediaMarker,
    PlaybackRouteFeature,
    PlaybackRouteFeatureCollection,
    PlaybackRouteFeatureProperties,
    PlaybackStopFeature,
    PlaybackStopFeatureProperties,
    PlaybackStopMarker,
    ReorderIdsRequest,
    SplitStopRequest,
    StopDetailResponse,
    StopSummaryDTO,
    StopUpdateRequest,
    TimelineBuildRequest,
    TimelineDownloadZipRequest,
    TripPlaybackResponse,
    TripTimelineResponse,
)
from app.domains.trips.service import TripsService


class TimelineService:
    """Builds and curates unified group timelines, clustered stops, and chapters."""

    def __init__(
        self,
        db: AsyncSession,
        trips_service: TripsService,
        media_service: MediaService,
    ) -> None:
        self.db = db
        self.trips_service = trips_service
        self.media_service = media_service

    async def _recompute_smoothed_route(self, trip_id: UUID) -> None:
        await self.db.flush()
        stops = (
            await self.db.scalars(
                select(Stop)
                .where(Stop.trip_id == trip_id)
                .order_by(Stop.sort_order.asc(), Stop.arrived_at.asc().nulls_last())
            )
        ).all()
        if not stops:
            return
        smoothed = smooth_route_coordinates([(s.latitude, s.longitude) for s in stops])
        for idx, (stop, (s_lat, s_lon)) in enumerate(zip(stops, smoothed, strict=True)):
            stop.sort_order = idx
            stop.smoothed_latitude = s_lat
            stop.smoothed_longitude = s_lon

    async def _recalculate_stop_geometry(
        self,
        stop: Stop,
        media_items: list[MediaItemResponse],
    ) -> None:
        placed = [
            m
            for m in media_items
            if m.latitude is not None and m.longitude is not None and m.captured_at_utc is not None
        ]
        if not placed:
            return
        placed.sort(key=lambda m: cast(datetime, m.captured_at_utc))
        stop.latitude = round(sum(cast(float, m.latitude) for m in placed) / len(placed), 7)
        stop.longitude = round(sum(cast(float, m.longitude) for m in placed) / len(placed), 7)
        stop.arrived_at = placed[0].captured_at_utc
        stop.departed_at = placed[-1].captured_at_utc

    async def _auto_assign_day_chapters(
        self,
        trip_id: UUID,
        default_timezone: str,
        *,
        overwrite_existing_day_chapters: bool = True,
    ) -> None:
        try:
            tz = ZoneInfo(default_timezone)
        except ZoneInfoNotFoundError:
            tz = ZoneInfo("UTC")

        stops = (
            await self.db.scalars(
                select(Stop)
                .where(Stop.trip_id == trip_id)
                .order_by(Stop.sort_order.asc(), Stop.arrived_at.asc().nulls_last())
            )
        ).all()

        existing_chapters = (
            await self.db.scalars(
                select(Chapter).where(Chapter.trip_id == trip_id).order_by(Chapter.sort_order.asc())
            )
        ).all()
        custom_chapter_ids = {
            c.id for c in existing_chapters if c.chapter_type in ("activity", "custom")
        }

        if overwrite_existing_day_chapters:
            for stop in stops:
                if stop.chapter_id not in custom_chapter_ids:
                    stop.chapter_id = None
            await self.db.flush()
            for ch in existing_chapters:
                if ch.chapter_type == "day":
                    await self.db.delete(ch)
            await self.db.flush()

        day_buckets: dict[str, list[Stop]] = {}
        for stop in stops:
            if stop.chapter_id in custom_chapter_ids:
                continue
            if stop.arrived_at is None:
                continue
            local_dt = stop.arrived_at.astimezone(tz)
            day_key = local_dt.strftime("%Y-%m-%d")
            day_buckets.setdefault(day_key, []).append(stop)

        non_day_count = sum(1 for c in existing_chapters if c.chapter_type != "day")
        for day_idx, (day_key, bucket_stops) in enumerate(sorted(day_buckets.items()), start=1):
            first_local = cast(datetime, bucket_stops[0].arrived_at).astimezone(tz)
            label = f"Day {day_idx} · {first_local.strftime('%b %d')}"
            if day_key == "":
                continue
            start_at = min(
                cast(datetime, s.arrived_at) for s in bucket_stops if s.arrived_at is not None
            )
            end_at = max(
                cast(datetime, s.departed_at or s.arrived_at)
                for s in bucket_stops
                if (s.departed_at or s.arrived_at) is not None
            )
            chapter = Chapter(
                trip_id=trip_id,
                title=label,
                chapter_type="day",
                sort_order=day_idx - 1,
                start_at=start_at,
                end_at=end_at,
            )
            self.db.add(chapter)
            await self.db.flush()
            for stop in bucket_stops:
                stop.chapter_id = chapter.id

        # Keep custom/activity chapters ordered cleanly after day chapters.
        remaining_custom = [c for c in existing_chapters if c.chapter_type != "day"]
        offset = len(day_buckets)
        for idx, ch in enumerate(remaining_custom):
            ch.sort_order = offset + idx
        del non_day_count

    async def get_timeline(
        self,
        trip_id: UUID,
        user_id: UUID,
        *,
        story_user_id: UUID | None = None,
    ) -> TripTimelineResponse:
        trip, _membership = await self.trips_service.assert_trip_member(trip_id, user_id)

        placed_media = await self.media_service.list_placed_media_for_timeline(trip_id)
        media_map = await self.media_service.get_media_map_for_trip(trip_id)

        if story_user_id is not None:
            allowed_story_ids = {
                m.id
                for m in media_map.values()
                if m.uploader_id == story_user_id
                or any(tag.user_id == story_user_id for tag in m.person_tags)
            }
        else:
            allowed_story_ids = None

        chapters = (
            await self.db.scalars(
                select(Chapter)
                .where(Chapter.trip_id == trip_id)
                .order_by(Chapter.sort_order.asc(), Chapter.created_at.asc())
            )
        ).all()

        stops = (
            await self.db.scalars(
                select(Stop)
                .where(Stop.trip_id == trip_id)
                .order_by(Stop.sort_order.asc(), Stop.arrived_at.asc().nulls_last())
            )
        ).all()

        stop_ids = [s.id for s in stops]
        stop_media_rows = (
            (
                await self.db.scalars(
                    select(StopMedia)
                    .where(StopMedia.stop_id.in_(stop_ids))
                    .order_by(StopMedia.sort_order.asc())
                )
            ).all()
            if stop_ids
            else []
        )

        media_ids_by_stop: dict[UUID, list[UUID]] = {}
        assigned_media_ids: set[UUID] = set()
        for sm in stop_media_rows:
            if sm.media_id in media_map:
                media_ids_by_stop.setdefault(sm.stop_id, []).append(sm.media_id)
                assigned_media_ids.add(sm.media_id)

        stop_responses: list[StopDetailResponse] = []
        for stop in stops:
            m_ids = media_ids_by_stop.get(stop.id, [])
            if allowed_story_ids is not None:
                m_ids = [mid for mid in m_ids if mid in allowed_story_ids]
            if not m_ids:
                continue
            stop_media = [media_map[mid] for mid in m_ids if mid in media_map]
            stop_media.sort(
                key=lambda m: (
                    m.captured_at_utc.timestamp() if m.captured_at_utc else 0.0,
                    m.created_at.timestamp(),
                )
            )
            resolved_place = stop.place_name or next(
                (m.place_name for m in stop_media if m.place_name),
                None,
            )
            stop_responses.append(
                StopDetailResponse(
                    id=stop.id,
                    trip_id=stop.trip_id,
                    chapter_id=stop.chapter_id,
                    title=stop.title,
                    place_name=resolved_place,
                    latitude=stop.latitude,
                    longitude=stop.longitude,
                    smoothed_latitude=stop.smoothed_latitude,
                    smoothed_longitude=stop.smoothed_longitude,
                    arrived_at=stop.arrived_at,
                    departed_at=stop.departed_at,
                    sort_order=stop.sort_order,
                    is_manual_override=stop.is_manual_override,
                    media=stop_media,
                    created_at=stop.created_at,
                    updated_at=stop.updated_at,
                )
            )

        if allowed_story_ids is not None and len(stop_responses) >= 2:
            smoothed_story_coords = smooth_route_coordinates(
                [(s.latitude, s.longitude) for s in stop_responses]
            )
            for idx, (s_lat, s_lon) in enumerate(smoothed_story_coords):
                stop_responses[idx].smoothed_latitude = s_lat
                stop_responses[idx].smoothed_longitude = s_lon

        contributor_counts: dict[UUID, tuple[str, int]] = {}
        for m in placed_media:
            prev_name, prev_count = contributor_counts.get(m.uploader_id, (m.uploader_name, 0))
            contributor_counts[m.uploader_id] = (prev_name, prev_count + 1)

        contributors = [
            ContributorSummary(user_id=uid, display_name=name, photo_count=count)
            for uid, (name, count) in sorted(
                contributor_counts.items(), key=lambda entry: entry[1][1], reverse=True
            )
        ]

        unassigned_count = sum(1 for m in placed_media if m.id not in assigned_media_ids)

        return TripTimelineResponse(
            trip_id=trip.id,
            default_timezone=trip.default_timezone,
            chapters=[
                ChapterResponse(
                    id=c.id,
                    trip_id=c.trip_id,
                    title=c.title,
                    chapter_type=cast(ChapterType, c.chapter_type),
                    activity_tag=c.activity_tag,
                    sort_order=c.sort_order,
                    start_at=c.start_at,
                    end_at=c.end_at,
                    created_at=c.created_at,
                    updated_at=c.updated_at,
                )
                for c in chapters
            ],
            stops=stop_responses,
            unassigned_placed_count=unassigned_count,
            placed_media_count=len(placed_media),
            contributors=contributors,
        )

    async def build_timeline(
        self,
        trip_id: UUID,
        user_id: UUID,
        payload: TimelineBuildRequest,
    ) -> TripTimelineResponse:
        trip, _membership = await self.trips_service.assert_trip_member(
            trip_id,
            user_id,
            allowed_roles={"owner", "contributor"},
        )

        placed_media = await self.media_service.list_placed_media_for_timeline(trip_id)
        existing_stops = (await self.db.scalars(select(Stop).where(Stop.trip_id == trip_id))).all()

        preserved_media_ids: set[UUID] = set()
        preserved_stop_count = 0

        if payload.rebuild_mode == "reset_all":
            for s in existing_stops:
                await self.db.delete(s)
            await self.db.flush()
        else:
            manual_ids = [s.id for s in existing_stops if s.is_manual_override]
            preserved_stop_count = len(manual_ids)
            if manual_ids:
                sm_rows = (
                    await self.db.scalars(
                        select(StopMedia).where(StopMedia.stop_id.in_(manual_ids))
                    )
                ).all()
                preserved_media_ids = {sm.media_id for sm in sm_rows}

            for s in existing_stops:
                if not s.is_manual_override:
                    await self.db.delete(s)
            await self.db.flush()

        points_to_cluster = [
            PlacedPoint(
                media_id=m.id,
                captured_at_utc=cast(datetime, m.captured_at_utc),
                latitude=cast(float, m.latitude),
                longitude=cast(float, m.longitude),
            )
            for m in placed_media
            if m.id not in preserved_media_ids
            and m.captured_at_utc is not None
            and m.latitude is not None
            and m.longitude is not None
        ]

        clusters = cluster_placed_points(
            points_to_cluster,
            max_distance_meters=payload.max_distance_meters,
            max_time_gap_minutes=payload.max_time_gap_minutes,
            starting_index=preserved_stop_count + 1,
        )

        placed_by_id = {m.id: m for m in placed_media}
        for idx, cluster in enumerate(clusters):
            member_places = [
                placed_by_id[mid].place_name
                for mid in cluster.media_ids
                if mid in placed_by_id and placed_by_id[mid].place_name
            ]
            if member_places:
                place_name = member_places[0]
            else:
                place_name = (
                    await self.media_service.reverse_geocode(cluster.latitude, cluster.longitude)
                ).place_name

            stop_title = (
                place_name[:160]
                if place_name and place_name != "Pinned Location"
                else cluster.title
            )
            stop = Stop(
                trip_id=trip_id,
                title=stop_title,
                place_name=place_name[:255] if place_name else None,
                latitude=cluster.latitude,
                longitude=cluster.longitude,
                smoothed_latitude=cluster.smoothed_latitude,
                smoothed_longitude=cluster.smoothed_longitude,
                arrived_at=cluster.arrived_at,
                departed_at=cluster.departed_at,
                sort_order=preserved_stop_count + idx,
                is_manual_override=False,
            )
            self.db.add(stop)
            await self.db.flush()
            for m_idx, media_id in enumerate(cluster.media_ids):
                self.db.add(StopMedia(stop_id=stop.id, media_id=media_id, sort_order=m_idx))

        await self.db.flush()

        # Chronologically order all stops before smoothing unless user explicitly reordered all.
        all_stops = (
            await self.db.scalars(
                select(Stop)
                .where(Stop.trip_id == trip_id)
                .order_by(Stop.arrived_at.asc().nulls_last(), Stop.sort_order.asc())
            )
        ).all()
        for idx, stop in enumerate(all_stops):
            stop.sort_order = idx

        await self._recompute_smoothed_route(trip_id)

        if payload.auto_group_days:
            await self._auto_assign_day_chapters(
                trip_id,
                trip.default_timezone,
                overwrite_existing_day_chapters=True,
            )

        await self.db.commit()
        return await self.get_timeline(trip_id, user_id)

    async def _get_stop_or_404(self, stop_id: UUID) -> Stop:
        stop = await self.db.scalar(select(Stop).where(Stop.id == stop_id))
        if stop is None:
            raise NotFoundError("Timeline stop not found")
        return stop

    async def update_stop(
        self,
        stop_id: UUID,
        user_id: UUID,
        payload: StopUpdateRequest,
    ) -> TripTimelineResponse:
        stop = await self._get_stop_or_404(stop_id)
        await self.trips_service.assert_trip_member(
            stop.trip_id,
            user_id,
            allowed_roles={"owner", "contributor"},
        )

        fields = payload.model_fields_set
        if "title" in fields and payload.title is not None:
            clean = payload.title.strip()
            if not clean:
                raise ValidationDomainError("Stop title cannot be blank")
            stop.title = clean
        if "place_name" in fields:
            stop.place_name = payload.place_name.strip() if payload.place_name else None
        if "chapter_id" in fields:
            if payload.chapter_id is not None:
                ch = await self.db.scalar(
                    select(Chapter).where(
                        Chapter.id == payload.chapter_id,
                        Chapter.trip_id == stop.trip_id,
                    )
                )
                if ch is None:
                    raise NotFoundError("Chapter not found in this trip")
            stop.chapter_id = payload.chapter_id
        if "latitude" in fields and "longitude" in fields:
            if payload.latitude is not None and payload.longitude is not None:
                stop.latitude = round(payload.latitude, 7)
                stop.longitude = round(payload.longitude, 7)
                if "place_name" not in fields:
                    rev = await self.media_service.reverse_geocode(stop.latitude, stop.longitude)
                    stop.place_name = rev.place_name[:255]

        stop.is_manual_override = True
        await self._recompute_smoothed_route(stop.trip_id)
        await self.db.commit()
        return await self.get_timeline(stop.trip_id, user_id)

    async def merge_stops(
        self,
        trip_id: UUID,
        user_id: UUID,
        payload: MergeStopsRequest,
    ) -> TripTimelineResponse:
        await self.trips_service.assert_trip_member(
            trip_id,
            user_id,
            allowed_roles={"owner", "contributor"},
        )

        unique_ids = list(dict.fromkeys(payload.stop_ids))
        if len(unique_ids) < 2:
            raise ValidationDomainError("Select at least 2 distinct stops to merge")

        stops = (
            await self.db.scalars(
                select(Stop)
                .where(Stop.trip_id == trip_id, Stop.id.in_(unique_ids))
                .order_by(Stop.sort_order.asc())
            )
        ).all()
        if len(stops) < 2:
            raise NotFoundError("Selected stops were not found in this trip")

        anchor = stops[0]
        others = stops[1:]

        sm_rows = (
            await self.db.scalars(
                select(StopMedia).where(StopMedia.stop_id.in_([s.id for s in stops]))
            )
        ).all()
        combined_media_ids = list(dict.fromkeys(sm.media_id for sm in sm_rows))

        media_map = await self.media_service.get_media_map_for_trip(trip_id)
        combined_media = [media_map[mid] for mid in combined_media_ids if mid in media_map]
        combined_media.sort(
            key=lambda m: (
                m.captured_at_utc.timestamp() if m.captured_at_utc else 0.0,
                m.created_at.timestamp(),
            )
        )

        for sm in sm_rows:
            await self.db.delete(sm)
        await self.db.flush()

        for other in others:
            await self.db.delete(other)
        await self.db.flush()

        for idx, m in enumerate(combined_media):
            self.db.add(StopMedia(stop_id=anchor.id, media_id=m.id, sort_order=idx))

        if payload.title and payload.title.strip():
            anchor.title = payload.title.strip()
        anchor.is_manual_override = True
        await self._recalculate_stop_geometry(anchor, combined_media)
        await self._recompute_smoothed_route(trip_id)
        await self.db.commit()
        return await self.get_timeline(trip_id, user_id)

    async def split_stop(
        self,
        stop_id: UUID,
        user_id: UUID,
        payload: SplitStopRequest,
    ) -> TripTimelineResponse:
        stop = await self._get_stop_or_404(stop_id)
        await self.trips_service.assert_trip_member(
            stop.trip_id,
            user_id,
            allowed_roles={"owner", "contributor"},
        )

        sm_rows = (
            await self.db.scalars(
                select(StopMedia)
                .where(StopMedia.stop_id == stop.id)
                .order_by(StopMedia.sort_order.asc())
            )
        ).all()
        split_set = set(payload.media_ids)
        staying_rows = [sm for sm in sm_rows if sm.media_id not in split_set]
        moving_rows = [sm for sm in sm_rows if sm.media_id in split_set]

        if not moving_rows:
            raise ValidationDomainError("Selected photos do not belong to this stop")
        if not staying_rows:
            raise ValidationDomainError(
                "Leave at least one photo in the original stop when splitting"
            )

        # Shift subsequent stops down by 1 sort slot.
        later_stops = (
            await self.db.scalars(
                select(Stop).where(
                    Stop.trip_id == stop.trip_id,
                    Stop.sort_order > stop.sort_order,
                )
            )
        ).all()
        for later in later_stops:
            later.sort_order += 1

        media_map = await self.media_service.get_media_map_for_trip(stop.trip_id)
        staying_media = [media_map[sm.media_id] for sm in staying_rows if sm.media_id in media_map]
        moving_media = [media_map[sm.media_id] for sm in moving_rows if sm.media_id in media_map]

        new_stop = Stop(
            trip_id=stop.trip_id,
            chapter_id=stop.chapter_id,
            title=payload.new_title.strip() if payload.new_title else f"{stop.title} (Part 2)",
            place_name=stop.place_name,
            latitude=stop.latitude,
            longitude=stop.longitude,
            smoothed_latitude=stop.smoothed_latitude,
            smoothed_longitude=stop.smoothed_longitude,
            sort_order=stop.sort_order + 1,
            is_manual_override=True,
        )
        self.db.add(new_stop)
        await self.db.flush()

        for sm in moving_rows:
            await self.db.delete(sm)
        await self.db.flush()

        for idx, m in enumerate(moving_media):
            self.db.add(StopMedia(stop_id=new_stop.id, media_id=m.id, sort_order=idx))

        stop.is_manual_override = True
        await self._recalculate_stop_geometry(stop, staying_media)
        await self._recalculate_stop_geometry(new_stop, moving_media)
        await self._recompute_smoothed_route(stop.trip_id)
        await self.db.commit()
        return await self.get_timeline(stop.trip_id, user_id)

    async def reorder_stops(
        self,
        trip_id: UUID,
        user_id: UUID,
        payload: ReorderIdsRequest,
    ) -> TripTimelineResponse:
        await self.trips_service.assert_trip_member(
            trip_id,
            user_id,
            allowed_roles={"owner", "contributor"},
        )
        stops = (
            await self.db.scalars(
                select(Stop).where(Stop.trip_id == trip_id).order_by(Stop.sort_order.asc())
            )
        ).all()
        stop_by_id = {s.id: s for s in stops}
        order_pos = {sid: idx for idx, sid in enumerate(payload.ordered_ids)}

        for sid in payload.ordered_ids:
            if sid not in stop_by_id:
                raise NotFoundError("One or more stop IDs do not belong to this trip")

        remaining = [s for s in stops if s.id not in order_pos]
        ordered = [stop_by_id[sid] for sid in payload.ordered_ids] + remaining
        for idx, stop in enumerate(ordered):
            stop.sort_order = idx
            stop.is_manual_override = True

        await self._recompute_smoothed_route(trip_id)
        await self.db.commit()
        return await self.get_timeline(trip_id, user_id)

    async def create_chapter(
        self,
        trip_id: UUID,
        user_id: UUID,
        payload: ChapterCreateRequest,
    ) -> TripTimelineResponse:
        await self.trips_service.assert_trip_member(
            trip_id,
            user_id,
            allowed_roles={"owner", "contributor"},
        )
        clean_title = payload.title.strip()
        if not clean_title:
            raise ValidationDomainError("Chapter title cannot be blank")

        existing = (await self.db.scalars(select(Chapter).where(Chapter.trip_id == trip_id))).all()
        chapter = Chapter(
            trip_id=trip_id,
            title=clean_title,
            chapter_type=payload.chapter_type,
            activity_tag=payload.activity_tag.strip() if payload.activity_tag else None,
            sort_order=len(existing),
        )
        self.db.add(chapter)
        await self.db.flush()

        if payload.stop_ids:
            stops = (
                await self.db.scalars(
                    select(Stop).where(Stop.trip_id == trip_id, Stop.id.in_(payload.stop_ids))
                )
            ).all()
            for s in stops:
                s.chapter_id = chapter.id

        await self.db.commit()
        return await self.get_timeline(trip_id, user_id)

    async def update_chapter(
        self,
        chapter_id: UUID,
        user_id: UUID,
        payload: ChapterUpdateRequest,
    ) -> TripTimelineResponse:
        chapter = await self.db.scalar(select(Chapter).where(Chapter.id == chapter_id))
        if chapter is None:
            raise NotFoundError("Chapter not found")
        await self.trips_service.assert_trip_member(
            chapter.trip_id,
            user_id,
            allowed_roles={"owner", "contributor"},
        )

        fields = payload.model_fields_set
        if "title" in fields and payload.title is not None:
            clean = payload.title.strip()
            if not clean:
                raise ValidationDomainError("Chapter title cannot be blank")
            chapter.title = clean
        if "chapter_type" in fields and payload.chapter_type is not None:
            chapter.chapter_type = payload.chapter_type
        if "activity_tag" in fields:
            chapter.activity_tag = payload.activity_tag.strip() if payload.activity_tag else None

        await self.db.commit()
        return await self.get_timeline(chapter.trip_id, user_id)

    async def reorder_chapters(
        self,
        trip_id: UUID,
        user_id: UUID,
        payload: ReorderIdsRequest,
    ) -> TripTimelineResponse:
        await self.trips_service.assert_trip_member(
            trip_id,
            user_id,
            allowed_roles={"owner", "contributor"},
        )
        chapters = (
            await self.db.scalars(
                select(Chapter).where(Chapter.trip_id == trip_id).order_by(Chapter.sort_order.asc())
            )
        ).all()
        by_id = {c.id: c for c in chapters}
        for cid in payload.ordered_ids:
            if cid not in by_id:
                raise NotFoundError("One or more chapter IDs do not belong to this trip")
        seen = set(payload.ordered_ids)
        ordered = [by_id[cid] for cid in payload.ordered_ids] + [
            c for c in chapters if c.id not in seen
        ]
        for idx, ch in enumerate(ordered):
            ch.sort_order = idx
        await self.db.commit()
        return await self.get_timeline(trip_id, user_id)

    async def delete_chapter(self, chapter_id: UUID, user_id: UUID) -> TripTimelineResponse:
        chapter = await self.db.scalar(select(Chapter).where(Chapter.id == chapter_id))
        if chapter is None:
            raise NotFoundError("Chapter not found")
        trip_id = chapter.trip_id
        await self.trips_service.assert_trip_member(
            trip_id,
            user_id,
            allowed_roles={"owner", "contributor"},
        )
        await self.db.delete(chapter)
        await self.db.commit()
        return await self.get_timeline(trip_id, user_id)

    async def auto_group_days(self, trip_id: UUID, user_id: UUID) -> TripTimelineResponse:
        trip, _membership = await self.trips_service.assert_trip_member(
            trip_id,
            user_id,
            allowed_roles={"owner", "contributor"},
        )
        await self._auto_assign_day_chapters(
            trip_id,
            trip.default_timezone,
            overwrite_existing_day_chapters=True,
        )
        await self.db.commit()
        return await self.get_timeline(trip_id, user_id)

    async def get_playback(
        self,
        trip_id: UUID,
        user_id: UUID,
        *,
        story_user_id: UUID | None = None,
    ) -> TripPlaybackResponse:
        """Build smoothed GeoJSON route, stops, and photo markers for map playback."""
        timeline = await self.get_timeline(trip_id, user_id, story_user_id=story_user_id)
        chapters_by_id = {ch.id: ch.title for ch in timeline.chapters}

        playback_stops: list[PlaybackStopMarker] = []
        features: list[PlaybackRouteFeature | PlaybackStopFeature] = []
        route_coords: list[list[float]] = []

        for idx, stop in enumerate(timeline.stops):
            lat = stop.smoothed_latitude
            lon = stop.smoothed_longitude
            route_coords.append([lon, lat])

            markers = [
                PlaybackMediaMarker(
                    media_id=m.id,
                    media_type=m.media_type,
                    duration_seconds=m.duration_seconds,
                    thumb_url=m.thumb_url,
                    display_url=m.display_url,
                    video_url=m.video_url,
                    caption=m.caption,
                    place_name=m.place_name or stop.place_name,
                    uploader_name=m.uploader_name,
                    captured_at_utc=m.captured_at_utc,
                    latitude=m.latitude if m.latitude is not None else lat,
                    longitude=m.longitude if m.longitude is not None else lon,
                )
                for m in stop.media
            ]
            cover_thumb_url = next((mk.thumb_url for mk in markers if mk.thumb_url), None)

            playback_stops.append(
                PlaybackStopMarker(
                    id=stop.id,
                    stop_index=idx,
                    chapter_id=stop.chapter_id,
                    chapter_title=chapters_by_id.get(stop.chapter_id) if stop.chapter_id else None,
                    title=stop.title,
                    place_name=stop.place_name,
                    latitude=lat,
                    longitude=lon,
                    arrived_at=stop.arrived_at,
                    departed_at=stop.departed_at,
                    photo_count=len(markers),
                    cover_thumb_url=cover_thumb_url,
                    markers=markers,
                )
            )

            features.append(
                PlaybackStopFeature(
                    geometry=GeoJsonPointGeometry(coordinates=[lon, lat]),
                    properties=PlaybackStopFeatureProperties(
                        stop_id=stop.id,
                        stop_index=idx,
                        title=stop.title,
                        place_name=stop.place_name,
                        chapter_id=stop.chapter_id,
                        arrived_at=stop.arrived_at,
                        departed_at=stop.departed_at,
                        photo_count=len(markers),
                        cover_thumb_url=cover_thumb_url,
                    ),
                )
            )

        if len(route_coords) >= 2:
            features.insert(
                0,
                PlaybackRouteFeature(
                    geometry=GeoJsonLineStringGeometry(coordinates=route_coords),
                    properties=PlaybackRouteFeatureProperties(stop_count=len(playback_stops)),
                ),
            )

        bounds: PlaybackBounds | None = None
        if playback_stops:
            lats = [s.latitude for s in playback_stops]
            lons = [s.longitude for s in playback_stops]
            bounds = PlaybackBounds(
                min_longitude=min(lons),
                min_latitude=min(lats),
                max_longitude=max(lons),
                max_latitude=max(lats),
            )

        return TripPlaybackResponse(
            trip_id=timeline.trip_id,
            default_timezone=timeline.default_timezone,
            chapters=timeline.chapters,
            stops=playback_stops,
            route_geojson=PlaybackRouteFeatureCollection(features=features),
            bounds=bounds,
            total_stops=len(playback_stops),
        )

    async def prepare_timeline_zip(
        self,
        trip_id: UUID,
        user_id: UUID,
        payload: TimelineDownloadZipRequest,
    ) -> tuple[str, AsyncIterator[bytes]]:
        """Resolve media IDs by timeline filter and stream ZIP via MediaService."""
        timeline = await self.get_timeline(
            trip_id,
            user_id,
            story_user_id=payload.story_user_id,
        )
        candidate_stops = timeline.stops
        archive_label: str | None = None

        if payload.stop_id is not None:
            matched_stop = next((s for s in candidate_stops if s.id == payload.stop_id), None)
            if matched_stop is None:
                # Verify whether the stop exists on the trip when filtered out vs invalid ID
                stop_exists = await self.db.scalar(
                    select(Stop.id).where(Stop.id == payload.stop_id, Stop.trip_id == trip_id)
                )
                if stop_exists is None:
                    raise NotFoundError("Timeline stop not found")
                candidate_stops = []
            else:
                candidate_stops = [matched_stop]
                archive_label = matched_stop.place_name or matched_stop.title

        if payload.chapter_id is not None:
            matched_chapter = next(
                (ch for ch in timeline.chapters if ch.id == payload.chapter_id),
                None,
            )
            if matched_chapter is None:
                raise NotFoundError("Chapter not found")
            candidate_stops = [s for s in candidate_stops if s.chapter_id == payload.chapter_id]
            archive_label = archive_label or matched_chapter.title

        resolved_ids = [m.id for s in candidate_stops for m in s.media]
        if payload.media_ids:
            allowed_manual = set(payload.media_ids)
            resolved_ids = [mid for mid in resolved_ids if mid in allowed_manual]

        return await self.media_service.prepare_zip_stream(
            trip_id=trip_id,
            user_id=user_id,
            media_ids=resolved_ids,
            archive_label=archive_label,
        )

    async def get_stop_summary_map(self, trip_id: UUID) -> dict[UUID, StopSummaryDTO]:
        """Cross-domain read interface exposing lightweight stop descriptors."""
        rows = (
            await self.db.scalars(
                select(Stop).where(Stop.trip_id == trip_id).order_by(Stop.sort_order.asc())
            )
        ).all()
        return {
            s.id: StopSummaryDTO(
                id=s.id,
                trip_id=s.trip_id,
                title=s.title,
                place_name=s.place_name,
                latitude=s.smoothed_latitude,
                longitude=s.smoothed_longitude,
                arrived_at=s.arrived_at,
            )
            for s in rows
        }

    async def assert_stop_in_trip(self, stop_id: UUID, trip_id: UUID) -> StopSummaryDTO:
        """Verify stop belongs to the target trip and return its summary DTO."""
        row = await self.db.scalar(select(Stop).where(Stop.id == stop_id, Stop.trip_id == trip_id))
        if row is None:
            raise NotFoundError("Linked timeline stop not found in this trip")
        return StopSummaryDTO(
            id=row.id,
            trip_id=row.trip_id,
            title=row.title,
            place_name=row.place_name,
            latitude=row.smoothed_latitude,
            longitude=row.smoothed_longitude,
            arrived_at=row.arrived_at,
        )
