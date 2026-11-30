"""SQLAlchemy models owned by the highlights domain."""

from datetime import datetime
from typing import Any
from uuid import UUID

from sqlalchemy import JSON, DateTime, ForeignKey, Integer, String, Text, func
from sqlalchemy.dialects.postgresql import JSONB
from sqlalchemy.orm import Mapped, mapped_column

from app.core.database import Base, TimestampMixin, UUIDPrimaryKeyMixin


class HighlightCollection(UUIDPrimaryKeyMixin, TimestampMixin, Base):
    """Curated collection of favorite trip photos with editorial theme & exports."""

    __tablename__ = "highlight_collections"

    trip_id: Mapped[UUID] = mapped_column(
        ForeignKey("trips.id", ondelete="CASCADE"),
        index=True,
        nullable=False,
    )
    created_by: Mapped[UUID] = mapped_column(
        ForeignKey("users.id", ondelete="CASCADE"),
        index=True,
        nullable=False,
    )
    title: Mapped[str] = mapped_column(String(160), nullable=False)
    subtitle: Mapped[str | None] = mapped_column(Text, nullable=True)
    theme: Mapped[str] = mapped_column(
        String(32),
        default="clean_editorial",
        server_default="clean_editorial",
        nullable=False,
    )


class HighlightItem(UUIDPrimaryKeyMixin, Base):
    """Ordered photo item inside a highlight collection."""

    __tablename__ = "highlight_items"

    collection_id: Mapped[UUID] = mapped_column(
        ForeignKey("highlight_collections.id", ondelete="CASCADE"),
        index=True,
        nullable=False,
    )
    media_id: Mapped[UUID] = mapped_column(
        ForeignKey("media_items.id", ondelete="CASCADE"),
        index=True,
        nullable=False,
    )
    stop_id: Mapped[UUID | None] = mapped_column(
        ForeignKey("stops.id", ondelete="SET NULL"),
        nullable=True,
    )
    caption_override: Mapped[str | None] = mapped_column(Text, nullable=True)
    sort_order: Mapped[int] = mapped_column(Integer, default=0, nullable=False)
    created_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True),
        server_default=func.now(),
        nullable=False,
    )


class ExportArtifact(UUIDPrimaryKeyMixin, TimestampMixin, Base):
    """Generated PNG or PDF highlight export artifact stored via StorageBackend."""

    __tablename__ = "export_artifacts"

    collection_id: Mapped[UUID] = mapped_column(
        ForeignKey("highlight_collections.id", ondelete="CASCADE"),
        index=True,
        nullable=False,
    )
    export_format: Mapped[str] = mapped_column(String(32), nullable=False)
    status: Mapped[str] = mapped_column(
        String(24),
        default="queued",
        server_default="queued",
        index=True,
        nullable=False,
    )
    storage_key: Mapped[str | None] = mapped_column(Text, nullable=True)
    mime_type: Mapped[str | None] = mapped_column(String(120), nullable=True)
    export_options: Mapped[dict[str, Any] | None] = mapped_column(
        JSON().with_variant(JSONB(), "postgresql"),
        nullable=True,
    )
    error_message: Mapped[str | None] = mapped_column(Text, nullable=True)
