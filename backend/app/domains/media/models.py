"""SQLAlchemy models owned by the media domain (photo-only v1, video-ready schema)."""

from datetime import datetime
from typing import Any
from uuid import UUID

from sqlalchemy import (
    JSON,
    BigInteger,
    Boolean,
    DateTime,
    Double,
    Float,
    ForeignKey,
    Integer,
    String,
    Text,
    UniqueConstraint,
    func,
)
from sqlalchemy.dialects.postgresql import JSONB
from sqlalchemy.orm import Mapped, mapped_column

from app.core.database import Base, TimestampMixin, UUIDPrimaryKeyMixin


class MediaItem(UUIDPrimaryKeyMixin, TimestampMixin, Base):
    """Uploaded media asset belonging to a trip (photos in v1, video-ready for later)."""

    __tablename__ = "media_items"

    trip_id: Mapped[UUID] = mapped_column(
        ForeignKey("trips.id", ondelete="CASCADE"),
        index=True,
        nullable=False,
    )
    uploader_id: Mapped[UUID] = mapped_column(
        ForeignKey("users.id", ondelete="CASCADE"),
        index=True,
        nullable=False,
    )
    media_type: Mapped[str] = mapped_column(
        String(16),
        default="photo",
        server_default="photo",
        nullable=False,
    )
    processing_status: Mapped[str] = mapped_column(
        String(24),
        default="pending",
        server_default="pending",
        index=True,
        nullable=False,
    )
    rescue_status: Mapped[str] = mapped_column(
        String(24),
        default="needs_both",
        server_default="needs_both",
        index=True,
        nullable=False,
    )
    original_filename: Mapped[str] = mapped_column(String(512), nullable=False)
    mime_type: Mapped[str] = mapped_column(String(120), nullable=False)
    byte_size: Mapped[int] = mapped_column(BigInteger, nullable=False)
    width: Mapped[int | None] = mapped_column(Integer, nullable=True)
    height: Mapped[int | None] = mapped_column(Integer, nullable=True)
    duration_seconds: Mapped[float | None] = mapped_column(Float, nullable=True)
    sha256_hash: Mapped[str] = mapped_column(String(64), index=True, nullable=False)
    perceptual_hash: Mapped[str | None] = mapped_column(String(32), index=True, nullable=True)
    duplicate_of_id: Mapped[UUID | None] = mapped_column(
        ForeignKey("media_items.id", ondelete="SET NULL"),
        nullable=True,
    )
    captured_at_utc: Mapped[datetime | None] = mapped_column(
        DateTime(timezone=True),
        index=True,
        nullable=True,
    )
    captured_tz_offset_minutes: Mapped[int | None] = mapped_column(Integer, nullable=True)
    exif_raw: Mapped[dict[str, Any] | None] = mapped_column(
        JSON().with_variant(JSONB(), "postgresql"),
        nullable=True,
    )
    latitude: Mapped[float | None] = mapped_column(Double(precision=53), nullable=True)
    longitude: Mapped[float | None] = mapped_column(Double(precision=53), nullable=True)
    caption: Mapped[str | None] = mapped_column(Text, nullable=True)
    is_hidden: Mapped[bool] = mapped_column(
        Boolean,
        default=False,
        server_default="false",
        nullable=False,
    )
    faces_scanned: Mapped[bool] = mapped_column(
        Boolean,
        default=False,
        server_default="false",
        nullable=False,
    )


class MediaVariant(UUIDPrimaryKeyMixin, Base):
    """Stored binary variant for a media item (original, display, thumb, future video)."""

    __tablename__ = "media_variants"
    __table_args__ = (
        UniqueConstraint("media_id", "variant_type", name="uq_media_variants_media_type"),
    )

    media_id: Mapped[UUID] = mapped_column(
        ForeignKey("media_items.id", ondelete="CASCADE"),
        index=True,
        nullable=False,
    )
    variant_type: Mapped[str] = mapped_column(String(32), nullable=False)
    storage_key: Mapped[str] = mapped_column(Text, nullable=False)
    mime_type: Mapped[str] = mapped_column(String(120), nullable=False)
    byte_size: Mapped[int] = mapped_column(BigInteger, nullable=False)
    width: Mapped[int | None] = mapped_column(Integer, nullable=True)
    height: Mapped[int | None] = mapped_column(Integer, nullable=True)
    created_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True),
        server_default=func.now(),
        nullable=False,
    )


class MediaPersonTag(UUIDPrimaryKeyMixin, Base):
    """Lightweight person tag associating a trip member or display label with a photo."""

    __tablename__ = "media_person_tags"

    media_id: Mapped[UUID] = mapped_column(
        ForeignKey("media_items.id", ondelete="CASCADE"),
        index=True,
        nullable=False,
    )
    user_id: Mapped[UUID | None] = mapped_column(
        ForeignKey("users.id", ondelete="SET NULL"),
        index=True,
        nullable=True,
    )
    display_label: Mapped[str] = mapped_column(String(120), nullable=False)
    tagged_by: Mapped[UUID] = mapped_column(
        ForeignKey("users.id", ondelete="CASCADE"),
        nullable=False,
    )
    created_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True),
        server_default=func.now(),
        nullable=False,
    )


class FaceCluster(UUIDPrimaryKeyMixin, TimestampMixin, Base):
    """Automatically clustered person identity across a trip's photos."""

    __tablename__ = "face_clusters"

    trip_id: Mapped[UUID] = mapped_column(
        ForeignKey("trips.id", ondelete="CASCADE"),
        index=True,
        nullable=False,
    )
    user_id: Mapped[UUID | None] = mapped_column(
        ForeignKey("users.id", ondelete="SET NULL"),
        index=True,
        nullable=True,
    )
    display_label: Mapped[str | None] = mapped_column(String(120), nullable=True)
    representative_face_id: Mapped[UUID | None] = mapped_column(nullable=True)
    face_count: Mapped[int] = mapped_column(
        Integer,
        default=0,
        server_default="0",
        nullable=False,
    )
    is_dismissed: Mapped[bool] = mapped_column(
        Boolean,
        default=False,
        server_default="false",
        nullable=False,
    )


class MediaFace(UUIDPrimaryKeyMixin, Base):
    """Individual detected face inside a trip photo with 128-D SFace embedding."""

    __tablename__ = "media_faces"

    media_id: Mapped[UUID] = mapped_column(
        ForeignKey("media_items.id", ondelete="CASCADE"),
        index=True,
        nullable=False,
    )
    trip_id: Mapped[UUID] = mapped_column(
        ForeignKey("trips.id", ondelete="CASCADE"),
        index=True,
        nullable=False,
    )
    cluster_id: Mapped[UUID | None] = mapped_column(
        ForeignKey("face_clusters.id", ondelete="SET NULL"),
        index=True,
        nullable=True,
    )
    bbox_x: Mapped[float] = mapped_column(Float, nullable=False)
    bbox_y: Mapped[float] = mapped_column(Float, nullable=False)
    bbox_w: Mapped[float] = mapped_column(Float, nullable=False)
    bbox_h: Mapped[float] = mapped_column(Float, nullable=False)
    confidence: Mapped[float] = mapped_column(Float, nullable=False)
    embedding: Mapped[list[float]] = mapped_column(
        JSON().with_variant(JSONB(), "postgresql"),
        nullable=False,
    )
    crop_storage_key: Mapped[str | None] = mapped_column(Text, nullable=True)
    created_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True),
        server_default=func.now(),
        nullable=False,
    )
