"""add prompt ref and hash to messages

Revision ID: a91e4c7b2d18
Revises: c8e1a4b27d50
Create Date: 2026-10-13 16:10:00.000000

"""

from collections.abc import Sequence

import sqlalchemy as sa
from alembic import op

revision: str = "a91e4c7b2d18"
down_revision: str | Sequence[str] | None = "c8e1a4b27d50"
branch_labels: str | Sequence[str] | None = None
depends_on: str | Sequence[str] | None = None


def upgrade() -> None:
    op.add_column("messages", sa.Column("prompt_ref", sa.String(length=128), nullable=True))
    op.add_column("messages", sa.Column("prompt_hash", sa.String(length=64), nullable=True))


def downgrade() -> None:
    op.drop_column("messages", "prompt_hash")
    op.drop_column("messages", "prompt_ref")
