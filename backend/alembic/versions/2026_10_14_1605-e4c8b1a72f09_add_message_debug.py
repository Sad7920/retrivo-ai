"""add debug payload to messages

Revision ID: e4c8b1a72f09
Revises: a91e4c7b2d18
Create Date: 2026-10-14 16:05:00.000000

"""

from collections.abc import Sequence

import sqlalchemy as sa
from alembic import op
from sqlalchemy.dialects import postgresql

revision: str = "e4c8b1a72f09"
down_revision: str | Sequence[str] | None = "a91e4c7b2d18"
branch_labels: str | Sequence[str] | None = None
depends_on: str | Sequence[str] | None = None


def upgrade() -> None:
    op.add_column(
        "messages",
        sa.Column(
            "debug",
            sa.JSON().with_variant(postgresql.JSONB(), "postgresql"),
            nullable=True,
        ),
    )


def downgrade() -> None:
    op.drop_column("messages", "debug")
