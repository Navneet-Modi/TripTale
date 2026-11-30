"""Service layer for the sharing & public Explore domain."""

from __future__ import annotations

import re
import secrets
from collections.abc import AsyncIterator
from datetime import UTC, datetime
from typing import cast
from uuid import UUID

from sqlalchemy import select
from sqlalchemy.ext.asyncio import AsyncSession

from app.core.exceptions import ConflictError, ForbiddenError, NotFoundError, ValidationDomainError
from app.domains.auth.service import AuthService
from app.domains.highlights.service import HighlightsService
from app.domains.media.schemas import SelectiveZipRequest
from app.domains.media.service import MediaService
from app.domains.sharing.models import TripShareSettings
from app.domains.sharing.schemas import (
    PublicExploreTripCard,
    PublicTripBundleResponse,
    TripShareSettingsResponse,
    TripShareSettingsUpdateRequest,
    TripVisibility,
)
from app.domains.timeline.service import TimelineService
from app.domains.trips.service import TripsService

_SLUG_PATTERN = re.compile(r"^[a-z0-9]+(?:-[a-z0-9]+)*$")


def _slugify_title(title: str) -> str:
    base = re.sub(r"[^a-z0-9]+", "-", title.lower()).strip("-")
    base = base[:48].strip("-") or "trip"
    return f"{base}-{secrets.token_hex(3)}"


class SharingService:
    """Coordinates trip visibility ACLs, share slugs, public story feeds, and OG metadata."""

    def __init__(
        self,
        db: AsyncSession,
        trips_service: TripsService,
        auth_service: AuthService,
        media_service: MediaService,
        timeline_service: TimelineService,
        highlights_service: HighlightsService,
    ) -> None:
        self.db = db
        self.trips_service = trips_service
        self.auth_service = auth_service
        self.media_service = media_service
        self.timeline_service = timeline_service
        self.highlights_service = highlights_service

    async def _get_or_init_settings(self, trip_id: UUID) -> TripShareSettings:
        row = await self.db.scalar(
            select(TripShareSettings).where(TripShareSettings.trip_id == trip_id)
        )
        if row is not None:
            return row
        row = TripShareSettings(
            trip_id=trip_id,
            visibility="group",
            allow_downloads=True,
        )
        self.db.add(row)
        await self.db.commit()
        await self.db.refresh(row)
        return row

    @staticmethod
    def _serialize(row: TripShareSettings) -> TripShareSettingsResponse:
        return TripShareSettingsResponse(
            id=row.id,
            trip_id=row.trip_id,
            visibility=cast(TripVisibility, row.visibility),
            share_slug=row.share_slug,
            allow_downloads=row.allow_downloads,
            og_title=row.og_title,
            og_description=row.og_description,
            shared_media_ids=(
                [UUID(x) for x in row.shared_media_ids]
                if row.shared_media_ids is not None
                else None
            ),
            published_at=row.published_at,
            created_at=row.created_at,
            updated_at=row.updated_at,
        )

    async def get_settings(self, trip_id: UUID, user_id: UUID) -> TripShareSettingsResponse:
        await self.trips_service.assert_trip_member(trip_id, user_id)
        row = await self._get_or_init_settings(trip_id)
        return self._serialize(row)

    async def update_settings(
        self,
        trip_id: UUID,
        actor_id: UUID,
        payload: TripShareSettingsUpdateRequest,
    ) -> TripShareSettingsResponse:
        trip, _membership = await self.trips_service.assert_trip_member(
            trip_id,
            actor_id,
            allowed_roles={"owner"},
        )
        row = await self._get_or_init_settings(trip_id)
        fields = payload.model_fields_set

        if "visibility" in fields and payload.visibility is not None:
            row.visibility = payload.visibility

        if "share_slug" in fields:
            if payload.share_slug is None:
                row.share_slug = None
            else:
                if len(payload.share_slug) < 3 or not _SLUG_PATTERN.match(payload.share_slug):
                    raise ValidationDomainError(
                        "Share slug must be at least 3 lowercase letters, numbers, or hyphens"
                    )
                conflict = await self.db.scalar(
                    select(TripShareSettings).where(
                        TripShareSettings.share_slug == payload.share_slug,
                        TripShareSettings.trip_id != trip_id,
                    )
                )
                if conflict is not None:
                    raise ConflictError(
                        "This share slug is already in use",
                        error_code="slug_in_use",
                    )
                row.share_slug = payload.share_slug

        if row.visibility == "public":
            if not row.share_slug:
                for _ in range(5):
                    candidate = _slugify_title(trip.title)
                    exists = await self.db.scalar(
                        select(TripShareSettings).where(TripShareSettings.share_slug == candidate)
                    )
                    if exists is None:
                        row.share_slug = candidate
                        break
            if row.published_at is None:
                row.published_at = datetime.now(UTC)

        if "allow_downloads" in fields and payload.allow_downloads is not None:
            row.allow_downloads = payload.allow_downloads
        if "og_title" in fields:
            row.og_title = payload.og_title.strip() if payload.og_title else None
        if "og_description" in fields:
            row.og_description = payload.og_description.strip() if payload.og_description else None
        if "shared_media_ids" in fields:
            if payload.shared_media_ids is None:
                row.shared_media_ids = None
            else:
                media_map = await self.media_service.get_media_map_for_trip(trip_id)
                valid_ids = [
                    str(mid) for mid in dict.fromkeys(payload.shared_media_ids) if mid in media_map
                ]
                row.shared_media_ids = valid_ids

        await self.db.commit()
        await self.db.refresh(row)
        return self._serialize(row)

    async def list_explore_trips(self, limit: int = 24) -> list[PublicExploreTripCard]:
        rows = (
            await self.db.scalars(
                select(TripShareSettings)
                .where(
                    TripShareSettings.visibility == "public",
                    TripShareSettings.share_slug.is_not(None),
                )
                .order_by(
                    TripShareSettings.published_at.desc().nulls_last(),
                    TripShareSettings.updated_at.desc(),
                )
                .limit(max(1, min(60, limit)))
            )
        ).all()
        if not rows:
            return []

        trip_summaries = await self.trips_service.get_trip_summaries_by_ids(
            [r.trip_id for r in rows],
            active_only=True,
        )
        owner_map = await self.auth_service.get_users_by_ids(
            summary.owner_id for summary in trip_summaries.values()
        )

        cards: list[PublicExploreTripCard] = []
        for share in rows:
            trip = trip_summaries.get(share.trip_id)
            if trip is None or not share.share_slug:
                continue
            playback = await self.timeline_service.get_playback(trip.id, trip.owner_id)
            owner = owner_map.get(trip.owner_id)
            if share.shared_media_ids is not None:
                allowed = {UUID(x) for x in share.shared_media_ids}
                filtered_stops = [
                    s for s in playback.stops if any(m.media_id in allowed for m in s.markers)
                ]
                stop_count = len(filtered_stops)
                photo_count = len(allowed)
            else:
                stop_count = len(playback.stops)
                photo_count = sum(stop.photo_count for stop in playback.stops)
            cards.append(
                PublicExploreTripCard(
                    trip_id=trip.id,
                    share_slug=share.share_slug,
                    title=trip.title,
                    description=trip.description,
                    og_title=share.og_title,
                    og_description=share.og_description,
                    creator_name=owner.display_name if owner else "Traveler",
                    start_date=trip.start_date,
                    end_date=trip.end_date,
                    cover_thumb_url=trip.cover_thumb_url,
                    cover_display_url=trip.cover_display_url,
                    stop_count=stop_count,
                    photo_count=photo_count,
                    published_at=share.published_at,
                )
            )
        return cards

    async def _resolve_public_trip(self, slug: str) -> tuple[TripShareSettings, UUID, UUID]:
        clean = slug.strip().lower()
        share = await self.db.scalar(
            select(TripShareSettings).where(TripShareSettings.share_slug == clean)
        )
        if share is None or share.visibility != "public":
            raise NotFoundError("Public trip not found")
        trip_map = await self.trips_service.get_trip_summaries_by_ids(
            [share.trip_id],
            active_only=True,
        )
        trip = trip_map.get(share.trip_id)
        if trip is None:
            raise NotFoundError("Public trip not found")
        return share, trip.id, trip.owner_id

    async def get_public_trip_bundle(self, slug: str) -> PublicTripBundleResponse:
        share, trip_id, owner_id = await self._resolve_public_trip(slug)
        trip_summary = (
            await self.trips_service.get_trip_summaries_by_ids([trip_id], active_only=True)
        )[trip_id]
        owner_map = await self.auth_service.get_users_by_ids([owner_id])
        owner = owner_map.get(owner_id)

        timeline = await self.timeline_service.get_timeline(trip_id, owner_id)
        playback = await self.timeline_service.get_playback(trip_id, owner_id)
        media = await self.media_service.list_trip_media(
            trip_id,
            owner_id,
            include_hidden=False,
        )
        highlights = await self.highlights_service.list_collections(trip_id, owner_id)

        if share.shared_media_ids is not None:
            allowed = {UUID(x) for x in share.shared_media_ids}
            media = [m for m in media if m.id in allowed]

            kept_stops = []
            for stop in timeline.stops:
                filtered_media = [m for m in stop.media if m.id in allowed]
                if not filtered_media:
                    continue
                kept_stops.append(stop.model_copy(update={"media": filtered_media}))
            timeline = timeline.model_copy(update={"stops": kept_stops})

            kept_pb_stops = []
            for p_stop in playback.stops:
                filtered_markers = [m for m in p_stop.markers if m.media_id in allowed]
                if not filtered_markers:
                    continue
                kept_pb_stops.append(
                    p_stop.model_copy(
                        update={
                            "markers": filtered_markers,
                            "photo_count": len(filtered_markers),
                            "cover_thumb_url": filtered_markers[0].thumb_url,
                        }
                    )
                )
            playback = playback.model_copy(update={"stops": kept_pb_stops})

            kept_highlights = []
            for col in highlights:
                filtered_items = [it for it in col.items if it.media_id in allowed]
                if not filtered_items:
                    continue
                kept_highlights.append(col.model_copy(update={"items": filtered_items}))
            highlights = kept_highlights

        if not share.allow_downloads:
            media = [m.model_copy(update={"original_url": ""}) for m in media]

        return PublicTripBundleResponse(
            trip=trip_summary,
            share=self._serialize(share),
            owner_name=owner.display_name if owner else "Traveler",
            timeline=timeline,
            playback=playback,
            media=media,
            highlights=highlights,
        )

    async def prepare_public_zip_stream(
        self,
        slug: str,
        payload: SelectiveZipRequest,
    ) -> tuple[str, AsyncIterator[bytes]]:
        share, trip_id, owner_id = await self._resolve_public_trip(slug)
        if not share.allow_downloads:
            raise ForbiddenError("Downloads are disabled for this shared trip")
        media_ids = payload.media_ids
        if share.shared_media_ids is not None:
            allowed = {UUID(x) for x in share.shared_media_ids}
            if media_ids is not None:
                media_ids = [mid for mid in media_ids if mid in allowed]
            else:
                media_ids = list(allowed)
            if not media_ids:
                raise ForbiddenError("None of the requested photos are shared publicly")
        return await self.media_service.prepare_zip_stream(
            trip_id=trip_id,
            user_id=owner_id,
            media_ids=media_ids,
            contributor_id=payload.contributor_id,
            include_tagged=payload.include_tagged,
            local_date=payload.local_date,
            archive_label=payload.archive_label,
        )
