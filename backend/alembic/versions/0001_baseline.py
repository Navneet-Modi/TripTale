"""Phase 0 baseline revision

Revision ID: 0001_baseline
Revises:
Create Date: 2026-11-29 19:05:00.000000

"""

from collections.abc import Sequence

# revision identifiers, used by Alembic.
revision: str = "0001_baseline"
down_revision: str | Sequence[str] | None = None
branch_labels: str | Sequence[str] | None = None
depends_on: str | Sequence[str] | None = None


def upgrade() -> None:
    """Initialize Alembic migration tracking baseline."""
    pass


def downgrade() -> None:
    """Revert Alembic migration tracking baseline."""
    pass
