"""Pydantic schemas for the highlights domain."""

from datetime import datetime
from typing import Any, Literal
from uuid import UUID

from pydantic import BaseModel, ConfigDict, Field

HighlightTheme = Literal["nostalgic_film", "clean_editorial", "warm_postcard"]
ExportFormat = Literal[
    "story_9x16_png",
    "summary_card_png",
    "photo_frame_png",
    "social_reel_mp4",
]
SocialPlatform = Literal[
    "instagram_reels",
    "tiktok",
    "square_feed",
]
MusicMood = Literal[
    "warm_acoustic",
    "upbeat_wanderlust",
    "lofi_chill",
    "cinematic_ambient",
    "none",
]
AudioMode = Literal["music_and_sfx", "music_only", "sfx_only"]
AIProvider = Literal["auto", "gemini", "openrouter", "groq"]
StudioThemeId = Literal[
    "cobalt_morning",
    "warm_heritage",
    "coastal_breeze",
    "forest_mist",
    "nocturne_neon",
    "vintage_film",
    "minimalist_gallery",
    "scrapbook_postcard",
]
PhotobookAtmosphere = Literal[
    "midnight_gallery",
    "terracotta_atelier",
    "sage_expedition",
    "velvet_editorial",
]
ExportStatus = Literal["queued", "processing", "ready", "failed"]


class HighlightItemInput(BaseModel):
    """Photo item configuration when creating or updating a highlight collection."""

    media_id: UUID
    stop_id: UUID | None = None
    caption_override: str | None = Field(default=None, max_length=300)


class HighlightCollectionCreateRequest(BaseModel):
    """Create a curated highlight collection from selected trip photos."""

    title: str = Field(min_length=1, max_length=160)
    subtitle: str | None = Field(default=None, max_length=400)
    theme: HighlightTheme = "clean_editorial"
    items: list[HighlightItemInput] = Field(min_length=1, max_length=24)


class HighlightCollectionUpdateRequest(BaseModel):
    """Update title, subtitle, theme, or curated photo list of a highlight collection."""

    title: str | None = Field(default=None, min_length=1, max_length=160)
    subtitle: str | None = Field(default=None, max_length=400)
    theme: HighlightTheme | None = None
    items: list[HighlightItemInput] | None = Field(default=None, min_length=1, max_length=24)


class HighlightItemResponse(BaseModel):
    """Serialized photo item inside a highlight collection."""

    model_config = ConfigDict(from_attributes=True)

    id: UUID
    media_id: UUID
    stop_id: UUID | None = None
    stop_title: str | None = None
    place_name: str | None = None
    caption_override: str | None = None
    sort_order: int
    thumb_url: str | None = None
    display_url: str | None = None


class ExportArtifactResponse(BaseModel):
    """Generated or in-progress export artifact (9:16 PNG, summary PNG, or photo frame)."""

    model_config = ConfigDict(from_attributes=True)

    id: UUID
    collection_id: UUID
    export_format: ExportFormat
    status: ExportStatus
    mime_type: str | None = None
    export_options: dict[str, Any] | None = None
    download_url: str | None = None
    error_message: str | None = None
    created_at: datetime
    updated_at: datetime


class HighlightCollectionResponse(BaseModel):
    """Complete highlight collection including ordered items and generated exports."""

    model_config = ConfigDict(from_attributes=True)

    id: UUID
    trip_id: UUID
    created_by: UUID
    creator_name: str
    title: str
    subtitle: str | None = None
    theme: HighlightTheme
    items: list[HighlightItemResponse]
    artifacts: list[ExportArtifactResponse]
    created_at: datetime
    updated_at: datetime


class GenerateExportRequest(BaseModel):
    """Request generation of a highlight PNG or AI MP4 reel."""

    export_format: ExportFormat
    platform: SocialPlatform | None = None
    music_mood: MusicMood | None = None
    audio_mode: AudioMode = "music_and_sfx"
    ai_provider: AIProvider = "auto"
    studio_theme_id: StudioThemeId | None = None


class AutoReelRequest(BaseModel):
    """One-click AI mode: selects best photos, sequences story arc, and renders an edit."""

    title: str | None = Field(default=None, max_length=160)
    theme: HighlightTheme = "clean_editorial"
    studio_theme_id: StudioThemeId | None = None
    platform: SocialPlatform = "instagram_reels"
    music_mood: MusicMood | None = None
    audio_mode: AudioMode = "music_and_sfx"
    ai_provider: AIProvider = "auto"
    max_clips: int | None = Field(default=None, ge=3, le=24)
