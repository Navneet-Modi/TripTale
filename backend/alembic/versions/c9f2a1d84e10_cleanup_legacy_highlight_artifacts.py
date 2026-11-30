"""Clean up removed PDF export artifacts and normalize legacy social platform options.

Revision ID: c9f2a1d84e10
Revises: b68e1365f78c
Create Date: 2026-11-30 19:08:00.000000

"""

from collections.abc import Sequence

from alembic import op

revision: str = "c9f2a1d84e10"
down_revision: str | None = "b68e1365f78c"
branch_labels: str | Sequence[str] | None = None
depends_on: str | Sequence[str] | None = None


def upgrade() -> None:
    """Remove obsolete PDF export records, remap retired platforms, and unstick stale jobs."""
    op.execute(
        "DELETE FROM export_artifacts WHERE export_format IN ('photobook_pdf', 'photo_frame_pdf')"
    )
    op.execute(
        """
        UPDATE export_artifacts
        SET export_options = jsonb_set(export_options::jsonb, '{platform}', '"instagram_reels"')
        WHERE export_options IS NOT NULL
          AND export_options::jsonb ->> 'platform' = 'youtube_shorts'
        """
    )
    op.execute(
        """
        UPDATE export_artifacts
        SET export_options = jsonb_set(export_options::jsonb, '{platform}', '"square_feed"')
        WHERE export_options IS NOT NULL
          AND export_options::jsonb ->> 'platform' = 'youtube_landscape'
        """
    )
    op.execute(
        """
        UPDATE export_artifacts
        SET status = 'failed',
            error_message = 'Previous render was interrupted — click Generate to create a fresh 1080p edit.'
        WHERE status IN ('queued', 'processing')
          AND updated_at < NOW() - INTERVAL '3 minutes'
        """
    )


def downgrade() -> None:
    """No-op downgrade for legacy data normalization."""
