"""Initialize migration baseline."""

from collections.abc import Sequence


revision: str = "0001_baseline"
down_revision: str | Sequence[str] | None = None
branch_labels: str | Sequence[str] | None = None
depends_on: str | Sequence[str] | None = None


def upgrade() -> None:
    """Establish the empty migration baseline without domain DDL."""
    pass


def downgrade() -> None:
    """Remove the empty migration baseline without domain DDL."""
    pass
