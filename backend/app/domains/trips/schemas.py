"""Pydantic schemas for the trips domain."""

from datetime import date, datetime
from typing import Literal
from uuid import UUID
from zoneinfo import ZoneInfo, ZoneInfoNotFoundError

from pydantic import BaseModel, ConfigDict, Field, field_validator, model_validator

TripRole = Literal["owner", "contributor", "viewer"]
InviteRole = Literal["contributor", "viewer"]
TripStatus = Literal["active", "archived"]
TripStatusFilter = Literal["active", "archived", "all"]


def _validate_iana_timezone(value: str) -> str:
    clean = value.strip()
    try:
        ZoneInfo(clean)
    except ZoneInfoNotFoundError as exc:
        raise ValueError(f"Unknown IANA timezone: {value}") from exc
    return clean


class TripCreateRequest(BaseModel):
    """Create a new trip."""

    title: str = Field(min_length=1, max_length=160)
    description: str | None = Field(default=None, max_length=4000)
    start_date: date | None = None
    end_date: date | None = None
    default_timezone: str = Field(default="UTC", max_length=64)

    @field_validator("default_timezone")
    @classmethod
    def check_timezone(cls, value: str) -> str:
        return _validate_iana_timezone(value)

    @model_validator(mode="after")
    def check_date_order(self) -> "TripCreateRequest":
        if self.start_date and self.end_date and self.end_date < self.start_date:
            raise ValueError("end_date cannot be earlier than start_date")
        return self


class TripUpdateRequest(BaseModel):
    """Update trip metadata, status, or cover media."""

    title: str | None = Field(default=None, min_length=1, max_length=160)
    description: str | None = Field(default=None, max_length=4000)
    start_date: date | None = None
    end_date: date | None = None
    default_timezone: str | None = Field(default=None, max_length=64)
    cover_media_id: UUID | None = None
    status: TripStatus | None = None

    @field_validator("default_timezone")
    @classmethod
    def check_timezone(cls, value: str | None) -> str | None:
        if value is None:
            return None
        return _validate_iana_timezone(value)


class TripSummaryResponse(BaseModel):
    """Summary of a trip from the caller's perspective."""

    model_config = ConfigDict(from_attributes=True)

    id: UUID
    owner_id: UUID
    title: str
    description: str | None = None
    start_date: date | None = None
    end_date: date | None = None
    default_timezone: str
    cover_media_id: UUID | None = None
    cover_thumb_url: str | None = None
    cover_display_url: str | None = None
    status: TripStatus
    my_role: TripRole
    member_count: int
    created_at: datetime
    updated_at: datetime


class TripMemberResponse(BaseModel):
    """Trip member entry hydrated with user summary metadata."""

    id: UUID
    trip_id: UUID
    user_id: UUID
    email: str
    display_name: str
    avatar_url: str | None = None
    role: TripRole
    joined_at: datetime


class TripDetailResponse(BaseModel):
    """Full trip details including its member roster."""

    trip: TripSummaryResponse
    members: list[TripMemberResponse]


class TripMemberRoleUpdateRequest(BaseModel):
    """Request to update a trip member's role."""

    role: TripRole


class TripInviteCreateRequest(BaseModel):
    """Create an invite code for a trip."""

    role: InviteRole = "contributor"
    expires_in_hours: int = Field(default=168, ge=1, le=720)
    max_uses: int | None = Field(default=None, ge=1, le=100)


class TripInviteResponse(BaseModel):
    """Trip invite metadata."""

    model_config = ConfigDict(from_attributes=True)

    id: UUID
    trip_id: UUID
    created_by: UUID
    code: str
    role: InviteRole
    expires_at: datetime
    max_uses: int | None = None
    use_count: int
    revoked_at: datetime | None = None
    created_at: datetime


class TripInvitePreviewResponse(BaseModel):
    """Preview information for an invite code before accepting."""

    code: str
    trip_id: UUID
    trip_title: str
    trip_description: str | None = None
    role: InviteRole
    expires_at: datetime
    is_valid: bool
    invalid_reason: str | None = None
