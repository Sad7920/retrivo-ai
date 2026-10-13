"""add answer status to messages

Revision ID: c8e1a4b27d50
Revises: d4f7a2c81e09
Create Date: 2026-10-13 12:15:00.000000

"""

from collections.abc import Sequence

import sqlalchemy as sa
from alembic import op

revision: str = "c8e1a4b27d50"
down_revision: str | Sequence[str] | None = "d4f7a2c81e09"
branch_labels: str | Sequence[str] | None = None
depends_on: str | Sequence[str] | None = None


def upgrade() -> None:
    op.add_column("messages", sa.Column("status", sa.String(length=16), nullable=True))
    op.add_column("messages", sa.Column("refusal_reason", sa.String(length=32), nullable=True))


def downgrade() -> None:
    op.drop_column("messages", "refusal_reason")
    op.drop_column("messages", "status")
