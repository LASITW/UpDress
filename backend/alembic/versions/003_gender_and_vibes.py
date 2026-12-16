"""add gender to listings/outfits, shop_for and vibes to sessions

Revision ID: 003
Revises: 002
Create Date: 2026-12-15
"""
from alembic import op
import sqlalchemy as sa
from sqlalchemy.dialects import postgresql


revision = "003"
down_revision = "002"
branch_labels = None
depends_on = None


def upgrade() -> None:
    op.add_column("listings", sa.Column("gender", sa.String(10), nullable=True))
    op.add_column("outfits", sa.Column("gender", sa.String(10), nullable=True))
    op.add_column("sessions", sa.Column("shop_for", sa.String(10), nullable=True))
    op.add_column(
        "sessions",
        sa.Column("vibes", postgresql.JSONB, nullable=False, server_default="[]"),
    )


def downgrade() -> None:
    op.drop_column("sessions", "vibes")
    op.drop_column("sessions", "shop_for")
    op.drop_column("outfits", "gender")
    op.drop_column("listings", "gender")
