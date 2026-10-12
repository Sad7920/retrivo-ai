"""add retrieval trace to messages

Revision ID: d4f7a2c81e09
Revises: b3e91a7c2d40
Create Date: 2026-10-12 12:20:00.000000

"""

from collections.abc import Sequence

import sqlalchemy as sa
from alembic import op
from sqlalchemy.dialects import postgresql

revision: str = "d4f7a2c81e09"
down_revision: str | Sequence[str] | None = "b3e91a7c2d40"
branch_labels: str | Sequence[str] | None = None
depends_on: str | Sequence[str] | None = None


def upgrade() -> None:
    op.add_column(
        "messages",
        sa.Column(
            "retrieval_trace",
            sa.JSON().with_variant(postgresql.JSONB(), "postgresql"),
            nullable=True,
        ),
    )


def downgrade() -> None:
    op.drop_column("messages", "retrieval_trace")
