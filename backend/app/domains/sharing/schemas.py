"""Pydantic schemas for the sharing & public Explore domain."""

from datetime import date, datetime
from typing import Literal
from uuid import UUID

from pydantic import BaseModel, ConfigDict, Field, field_validator

from app.domains.highlights.schemas import HighlightCollectionResponse
from app.domains.media.schemas import MediaItemResponse
from app.domains.timeline.schemas import TripPlaybackResponse, TripTimelineResponse
from app.domains.trips.schemas import TripSummaryResponse

TripVisibility = Literal["private", "group", "public"]


class TripShareSettingsResponse(BaseModel):
    """Trip visibility settings, public URL slug, and OpenGraph preview metadata."""

    model_config = ConfigDict(from_attributes=True)

    id: UUID
    trip_id: UUID
    visibility: TripVisibility
    share_slug: str | None = None
    allow_downloads: bool
    og_title: str | None = None
    og_description: str | None = None
    shared_media_ids: list[UUID] | None = None
    published_at: datetime | None = None
    created_at: datetime
    updated_at: datetime


class TripShareSettingsUpdateRequest(BaseModel):
    """Owner update request for trip visibility, selective photos, slug, downloads, or OG copy."""

    visibility: TripVisibility | None = None
    share_slug: str | None = Field(default=None, max_length=120)
    allow_downloads: bool | None = None
    og_title: str | None = Field(default=None, max_length=160)
    og_description: str | None = Field(default=None, max_length=500)
    shared_media_ids: list[UUID] | None = Field(default=None, max_length=500)

    @field_validator("share_slug")
    @classmethod
    def normalize_slug(cls, value: str | None) -> str | None:
        if value is None:
            return None
        clean = value.strip().lower()
        if not clean:
            return None
        return clean


class PublicExploreTripCard(BaseModel):
    """Public directory card shown on TripTale Explore (`/explore`)."""

    trip_id: UUID
    share_slug: str
    title: str
    description: str | None = None
    og_title: str | None = None
    og_description: str | None = None
    creator_name: str
    start_date: date | None = None
    end_date: date | None = None
    cover_thumb_url: str | None = None
    cover_display_url: str | None = None
    stop_count: int = 0
    photo_count: int = 0
    published_at: datetime | None = None


class PublicTripBundleResponse(BaseModel):
    """Read-only public trip payload served for `/t/[slug]` and Next.js OpenGraph."""

    trip: TripSummaryResponse
    share: TripShareSettingsResponse
    owner_name: str
    timeline: TripTimelineResponse
    playback: TripPlaybackResponse
    media: list[MediaItemResponse]
    highlights: list[HighlightCollectionResponse]
