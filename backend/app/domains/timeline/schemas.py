"""Pydantic schemas for the timeline domain."""

from datetime import datetime
from typing import Literal
from uuid import UUID

from pydantic import BaseModel, ConfigDict, Field

from app.domains.media.schemas import MediaItemResponse, MediaType

ChapterType = Literal["day", "activity", "custom"]
RebuildMode = Literal["preserve_manual", "reset_all"]


class ContributorSummary(BaseModel):
    """Trip contributor attribution summary for unified group timelines."""

    user_id: UUID
    display_name: str
    photo_count: int


class ChapterResponse(BaseModel):
    """Timeline chapter grouping stops by day, activity, or custom theme."""

    model_config = ConfigDict(from_attributes=True)

    id: UUID
    trip_id: UUID
    title: str
    chapter_type: ChapterType
    activity_tag: str | None = None
    sort_order: int
    start_at: datetime | None = None
    end_at: datetime | None = None
    created_at: datetime
    updated_at: datetime


class StopDetailResponse(BaseModel):
    """Stop card with coordinates, smoothed route anchor, and ordered media."""

    id: UUID
    trip_id: UUID
    chapter_id: UUID | None = None
    title: str
    place_name: str | None = None
    latitude: float
    longitude: float
    smoothed_latitude: float
    smoothed_longitude: float
    arrived_at: datetime | None = None
    departed_at: datetime | None = None
    sort_order: int
    is_manual_override: bool
    media: list[MediaItemResponse]
    created_at: datetime
    updated_at: datetime


class TripTimelineResponse(BaseModel):
    """Complete unified timeline payload for a trip."""

    trip_id: UUID
    default_timezone: str
    chapters: list[ChapterResponse]
    stops: list[StopDetailResponse]
    unassigned_placed_count: int
    placed_media_count: int
    contributors: list[ContributorSummary]


class TimelineBuildRequest(BaseModel):
    """Parameters for clustering placed media into timeline stops and day chapters."""

    max_distance_meters: float = Field(default=350.0, ge=25.0, le=50000.0)
    max_time_gap_minutes: int = Field(default=120, ge=5, le=1440)
    rebuild_mode: RebuildMode = "preserve_manual"
    auto_group_days: bool = True


class StopUpdateRequest(BaseModel):
    """Update stop metadata, chapter assignment, or manual coordinates."""

    title: str | None = Field(default=None, min_length=1, max_length=160)
    place_name: str | None = Field(default=None, max_length=255)
    chapter_id: UUID | None = None
    latitude: float | None = Field(default=None, ge=-90.0, le=90.0)
    longitude: float | None = Field(default=None, ge=-180.0, le=180.0)


class MergeStopsRequest(BaseModel):
    """Merge 2 or more stops into a single stop."""

    stop_ids: list[UUID] = Field(min_length=2, max_length=50)
    title: str | None = Field(default=None, min_length=1, max_length=160)


class SplitStopRequest(BaseModel):
    """Split selected media items out of a stop into a new subsequent stop."""

    media_ids: list[UUID] = Field(min_length=1, max_length=200)
    new_title: str | None = Field(default=None, min_length=1, max_length=160)


class ReorderIdsRequest(BaseModel):
    """Explicitly reorder stops or chapters."""

    ordered_ids: list[UUID] = Field(min_length=1, max_length=500)


class ChapterCreateRequest(BaseModel):
    """Create a day, activity, or custom chapter and optionally assign stops."""

    title: str = Field(min_length=1, max_length=160)
    chapter_type: ChapterType = "custom"
    activity_tag: str | None = Field(default=None, max_length=64)
    stop_ids: list[UUID] = Field(default_factory=list)


class ChapterUpdateRequest(BaseModel):
    """Update a chapter title, type, or activity tag."""

    title: str | None = Field(default=None, min_length=1, max_length=160)
    chapter_type: ChapterType | None = None
    activity_tag: str | None = Field(default=None, max_length=64)


class GeoJsonLineStringGeometry(BaseModel):
    """RFC 7946 LineString geometry for smoothed journey routes."""

    type: Literal["LineString"] = "LineString"
    coordinates: list[list[float]]


class GeoJsonPointGeometry(BaseModel):
    """RFC 7946 Point geometry for ordered journey stops."""

    type: Literal["Point"] = "Point"
    coordinates: list[float]


class PlaybackRouteFeatureProperties(BaseModel):
    """Metadata attached to the journey route LineString feature."""

    kind: Literal["route"] = "route"
    stop_count: int


class PlaybackStopFeatureProperties(BaseModel):
    """Metadata attached to each stop Point feature in GeoJSON."""

    kind: Literal["stop"] = "stop"
    stop_id: UUID
    stop_index: int
    title: str
    place_name: str | None = None
    chapter_id: UUID | None = None
    arrived_at: datetime | None = None
    departed_at: datetime | None = None
    photo_count: int
    cover_thumb_url: str | None = None


class PlaybackRouteFeature(BaseModel):
    """GeoJSON Feature wrapping the smoothed journey LineString."""

    type: Literal["Feature"] = "Feature"
    geometry: GeoJsonLineStringGeometry
    properties: PlaybackRouteFeatureProperties


class PlaybackStopFeature(BaseModel):
    """GeoJSON Feature wrapping an ordered stop anchor."""

    type: Literal["Feature"] = "Feature"
    geometry: GeoJsonPointGeometry
    properties: PlaybackStopFeatureProperties


class PlaybackRouteFeatureCollection(BaseModel):
    """GeoJSON FeatureCollection combining the route line and stop anchors."""

    type: Literal["FeatureCollection"] = "FeatureCollection"
    features: list[PlaybackRouteFeature | PlaybackStopFeature]


class PlaybackBounds(BaseModel):
    """Bounding box enclosing all journey stops for initial map framing."""

    min_longitude: float
    min_latitude: float
    max_longitude: float
    max_latitude: float


class PlaybackMediaMarker(BaseModel):
    """Lightweight photo or video moment marker belonging to a playback stop."""

    media_id: UUID
    media_type: MediaType = "photo"
    duration_seconds: float | None = None
    thumb_url: str | None = None
    display_url: str | None = None
    video_url: str | None = None
    caption: str | None = None
    place_name: str | None = None
    uploader_name: str
    captured_at_utc: datetime | None = None
    latitude: float
    longitude: float


class PlaybackStopMarker(BaseModel):
    """Ordered stop waypoint with smoothed coordinates and photo moments."""

    id: UUID
    stop_index: int
    chapter_id: UUID | None = None
    chapter_title: str | None = None
    title: str
    place_name: str | None = None
    latitude: float
    longitude: float
    arrived_at: datetime | None = None
    departed_at: datetime | None = None
    photo_count: int
    cover_thumb_url: str | None = None
    markers: list[PlaybackMediaMarker]


class TripPlaybackResponse(BaseModel):
    """Complete animated map playback payload: smoothed route GeoJSON, stops, and photo markers."""

    trip_id: UUID
    default_timezone: str
    chapters: list[ChapterResponse]
    stops: list[PlaybackStopMarker]
    route_geojson: PlaybackRouteFeatureCollection
    bounds: PlaybackBounds | None = None
    total_stops: int


class TimelineDownloadZipRequest(BaseModel):
    """Selective ZIP download scoped by timeline stop, chapter, Personal Story, or IDs."""

    stop_id: UUID | None = None
    chapter_id: UUID | None = None
    story_user_id: UUID | None = None
    media_ids: list[UUID] | None = Field(default=None, max_length=500)


class StopSummaryDTO(BaseModel):
    """Lightweight read-only stop descriptor exposed cleanly across domains."""

    id: UUID
    trip_id: UUID
    title: str
    place_name: str | None = None
    latitude: float
    longitude: float
    arrived_at: datetime | None = None
