"""SQLAlchemy models owned by the sharing domain."""

from datetime import datetime
from uuid import UUID

from sqlalchemy import JSON, Boolean, DateTime, ForeignKey, String, Text
from sqlalchemy.dialects.postgresql import JSONB
from sqlalchemy.orm import Mapped, mapped_column

from app.core.database import Base, TimestampMixin, UUIDPrimaryKeyMixin


class TripShareSettings(UUIDPrimaryKeyMixin, TimestampMixin, Base):
    """Per-trip visibility policy, public share slug, and OpenGraph settings."""

    __tablename__ = "trip_share_settings"

    trip_id: Mapped[UUID] = mapped_column(
        ForeignKey("trips.id", ondelete="CASCADE"),
        unique=True,
        index=True,
        nullable=False,
    )
    visibility: Mapped[str] = mapped_column(
        String(16),
        default="group",
        server_default="group",
        index=True,
        nullable=False,
    )
    share_slug: Mapped[str | None] = mapped_column(
        String(120),
        unique=True,
        index=True,
        nullable=True,
    )
    allow_downloads: Mapped[bool] = mapped_column(
        Boolean,
        default=True,
        server_default="true",
        nullable=False,
    )
    og_title: Mapped[str | None] = mapped_column(String(160), nullable=True)
    og_description: Mapped[str | None] = mapped_column(Text, nullable=True)
    shared_media_ids: Mapped[list[str] | None] = mapped_column(
        JSON().with_variant(JSONB(), "postgresql"),
        nullable=True,
    )
    published_at: Mapped[datetime | None] = mapped_column(
        DateTime(timezone=True),
        nullable=True,
    )
