"""Pydantic schemas for the media domain."""

from datetime import date, datetime
from typing import Any, Literal
from uuid import UUID

from pydantic import BaseModel, ConfigDict, Field, model_validator

MediaType = Literal["photo", "video"]
ProcessingStatus = Literal["pending", "processing", "ready", "failed"]
RescueStatus = Literal["placed", "needs_location", "needs_timestamp", "needs_both"]
DuplicateKind = Literal["exact", "near"]
MediaVariantType = Literal["original", "display", "thumb", "poster", "transcoded_720p"]


class ClientUploadMetadata(BaseModel):
    """Optional client-extracted EXIF fallback per uploaded file (for Data Saver mode)."""

    filename: str
    captured_at_utc: datetime | None = None
    captured_tz_offset_minutes: int | None = None
    latitude: float | None = Field(default=None, ge=-90.0, le=90.0)
    longitude: float | None = Field(default=None, ge=-180.0, le=180.0)
    place_name: str | None = Field(default=None, max_length=255)


class PersonTagResponse(BaseModel):
    """Tagged person on a photo (registered trip member and/or custom display label)."""

    model_config = ConfigDict(from_attributes=True)

    id: UUID
    media_id: UUID
    user_id: UUID | None = None
    display_label: str
    tagged_by: UUID
    created_at: datetime


class PersonTagCreateRequest(BaseModel):
    """Tag a trip member and/or custom display label on a photo."""

    user_id: UUID | None = None
    display_label: str | None = Field(default=None, max_length=120)

    @model_validator(mode="after")
    def validate_person_target(self) -> "PersonTagCreateRequest":
        clean = self.display_label.strip() if self.display_label else ""
        if self.user_id is None and not clean:
            raise ValueError("Provide a trip member or a person name")
        self.display_label = clean or None
        return self


class MediaItemResponse(BaseModel):
    """Media item representation returned to TripTale clients."""

    model_config = ConfigDict(from_attributes=True)

    id: UUID
    trip_id: UUID
    uploader_id: UUID
    uploader_name: str
    media_type: MediaType
    processing_status: ProcessingStatus
    rescue_status: RescueStatus
    original_filename: str
    mime_type: str
    byte_size: int
    width: int | None = None
    height: int | None = None
    duration_seconds: float | None = None
    sha256_hash: str
    perceptual_hash: str | None = None
    duplicate_of_id: UUID | None = None
    duplicate_kind: DuplicateKind | None = None
    captured_at_utc: datetime | None = None
    captured_tz_offset_minutes: int | None = None
    latitude: float | None = None
    longitude: float | None = None
    place_name: str | None = None
    caption: str | None = None
    is_hidden: bool
    exif_raw: dict[str, Any] | None = None
    thumb_url: str | None = None
    display_url: str | None = None
    video_url: str | None = None
    original_url: str
    person_tags: list[PersonTagResponse] = Field(default_factory=list)
    face_cluster_ids: list[UUID] = Field(default_factory=list)
    created_at: datetime
    updated_at: datetime


class MediaUploadBatchResponse(BaseModel):
    """Summary returned after uploading a batch of photos."""

    uploaded: list[MediaItemResponse]
    duplicate_count: int
    removed_duplicate_count: int = 0
    rescue_needed_count: int


class MediaUpdateRequest(BaseModel):
    """Update caption, visibility, timestamp, or coordinates on a media item."""

    caption: str | None = Field(default=None, max_length=2000)
    is_hidden: bool | None = None
    captured_at_utc: datetime | None = None
    captured_tz_offset_minutes: int | None = Field(default=None, ge=-840, le=840)
    latitude: float | None = Field(default=None, ge=-90.0, le=90.0)
    longitude: float | None = Field(default=None, ge=-180.0, le=180.0)
    place_name: str | None = Field(default=None, max_length=255)

    @model_validator(mode="after")
    def check_lat_lon_pair(self) -> "MediaUpdateRequest":
        fields = self.model_fields_set
        if ("latitude" in fields) != ("longitude" in fields):
            raise ValueError("latitude and longitude must be provided together")
        if (self.latitude is None) != (self.longitude is None):
            raise ValueError("latitude and longitude must both be non-null or both null")
        return self


class BatchRescueRequest(BaseModel):
    """Batch-assign missing timestamps and/or coordinates in the Rescue Tray."""

    media_ids: list[UUID] = Field(min_length=1, max_length=200)
    captured_at_utc: datetime | None = None
    captured_tz_offset_minutes: int | None = Field(default=None, ge=-840, le=840)
    latitude: float | None = Field(default=None, ge=-90.0, le=90.0)
    longitude: float | None = Field(default=None, ge=-180.0, le=180.0)
    place_name: str | None = Field(default=None, max_length=255)

    @model_validator(mode="after")
    def check_payload(self) -> "BatchRescueRequest":
        if (self.latitude is None) != (self.longitude is None):
            raise ValueError("latitude and longitude must be provided together")
        if self.captured_at_utc is None and self.latitude is None:
            raise ValueError("Provide a timestamp, coordinates, or both")
        return self


class DuplicateDecisionRequest(BaseModel):
    """User choice for a flagged duplicate/near-duplicate media item."""

    action: Literal["keep", "skip"]


class BatchMediaIdsRequest(BaseModel):
    """Selection of media IDs for bulk deletion."""

    media_ids: list[UUID] = Field(min_length=1, max_length=200)


class SelectiveZipRequest(BaseModel):
    """Selective streaming ZIP export filtered by manual IDs, contributor, or day."""

    media_ids: list[UUID] | None = Field(default=None, max_length=500)
    contributor_id: UUID | None = None
    include_tagged: bool = True
    local_date: date | None = None
    archive_label: str | None = Field(default=None, max_length=64)

    @model_validator(mode="after")
    def validate_selection_or_filter(self) -> "SelectiveZipRequest":
        if (not self.media_ids) and self.contributor_id is None and self.local_date is None:
            raise ValueError("Provide media_ids or a contributor/date filter for ZIP download")
        return self


class BatchDeleteResponse(BaseModel):
    """Result summary for bulk photo deletion."""

    deleted_count: int
    deleted_ids: list[UUID]


class PlaceSearchResult(BaseModel):
    """Geocoded place suggestion returned for map location picking."""

    display_name: str
    name: str
    latitude: float
    longitude: float
    category: str | None = None
    country: str | None = None


class ReverseGeocodeResponse(BaseModel):
    """Human-readable place name resolved for coordinates."""

    place_name: str
    display_name: str | None = None
    latitude: float
    longitude: float


class FaceClusterResponse(BaseModel):
    """Automatically clustered person group across trip photos."""

    id: UUID
    trip_id: UUID
    user_id: UUID | None = None
    display_label: str | None = None
    representative_face_id: UUID | None = None
    avatar_url: str | None = None
    face_count: int
    photo_count: int
    media_ids: list[UUID] = Field(default_factory=list)
    is_dismissed: bool = False


class AnalyzeFacesRequest(BaseModel):
    """Trigger face detection & similarity clustering across a trip's photos."""

    force_rescan: bool = False


class AnalyzeFacesResponse(BaseModel):
    """Summary after running local OpenCV YuNet + SFace clustering."""

    scanned_photos: int
    faces_detected: int
    clusters: list[FaceClusterResponse]


class UpdateFaceClusterRequest(BaseModel):
    """Name, link to a trip member, or dismiss/restore a detected face cluster."""

    user_id: UUID | None = None
    display_label: str | None = Field(default=None, max_length=120)
    is_dismissed: bool | None = None


class MergeFaceClustersRequest(BaseModel):
    """Merge two face clusters representing the same person."""

    source_cluster_id: UUID
    target_cluster_id: UUID
