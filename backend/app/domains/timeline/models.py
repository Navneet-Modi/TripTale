"""SQLAlchemy models owned by the timeline domain (chapters, stops, stop_media)."""

from datetime import datetime
from uuid import UUID

from sqlalchemy import (
    Boolean,
    DateTime,
    Double,
    ForeignKey,
    Integer,
    String,
    UniqueConstraint,
)
from sqlalchemy.orm import Mapped, mapped_column

from app.core.database import Base, TimestampMixin, UUIDPrimaryKeyMixin


class Chapter(UUIDPrimaryKeyMixin, TimestampMixin, Base):
    """Flexible trip chapter grouping stops by day, activity, or custom theme."""

    __tablename__ = "chapters"

    trip_id: Mapped[UUID] = mapped_column(
        ForeignKey("trips.id", ondelete="CASCADE"),
        index=True,
        nullable=False,
    )
    title: Mapped[str] = mapped_column(String(160), nullable=False)
    chapter_type: Mapped[str] = mapped_column(
        String(24),
        default="day",
        server_default="day",
        nullable=False,
    )
    activity_tag: Mapped[str | None] = mapped_column(String(64), nullable=True)
    sort_order: Mapped[int] = mapped_column(Integer, default=0, server_default="0", nullable=False)
    start_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True), nullable=True)
    end_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True), nullable=True)


class Stop(UUIDPrimaryKeyMixin, TimestampMixin, Base):
    """Clustered or manually curated stop/moment along a trip timeline."""

    __tablename__ = "stops"

    trip_id: Mapped[UUID] = mapped_column(
        ForeignKey("trips.id", ondelete="CASCADE"),
        index=True,
        nullable=False,
    )
    chapter_id: Mapped[UUID | None] = mapped_column(
        ForeignKey("chapters.id", ondelete="SET NULL"),
        index=True,
        nullable=True,
    )
    title: Mapped[str] = mapped_column(String(160), nullable=False)
    place_name: Mapped[str | None] = mapped_column(String(255), nullable=True)
    latitude: Mapped[float] = mapped_column(Double(precision=53), nullable=False)
    longitude: Mapped[float] = mapped_column(Double(precision=53), nullable=False)
    smoothed_latitude: Mapped[float] = mapped_column(Double(precision=53), nullable=False)
    smoothed_longitude: Mapped[float] = mapped_column(Double(precision=53), nullable=False)
    arrived_at: Mapped[datetime | None] = mapped_column(
        DateTime(timezone=True),
        index=True,
        nullable=True,
    )
    departed_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True), nullable=True)
    sort_order: Mapped[int] = mapped_column(Integer, default=0, server_default="0", nullable=False)
    is_manual_override: Mapped[bool] = mapped_column(
        Boolean,
        default=False,
        server_default="false",
        nullable=False,
    )


class StopMedia(UUIDPrimaryKeyMixin, Base):
    """Ordered association between a timeline stop and a media item."""

    __tablename__ = "stop_media"
    __table_args__ = (UniqueConstraint("stop_id", "media_id", name="uq_stop_media_stop_media"),)

    stop_id: Mapped[UUID] = mapped_column(
        ForeignKey("stops.id", ondelete="CASCADE"),
        index=True,
        nullable=False,
    )
    media_id: Mapped[UUID] = mapped_column(
        ForeignKey("media_items.id", ondelete="CASCADE"),
        index=True,
        nullable=False,
    )
    sort_order: Mapped[int] = mapped_column(Integer, default=0, server_default="0", nullable=False)
