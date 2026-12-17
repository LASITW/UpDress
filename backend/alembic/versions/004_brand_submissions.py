"""Brands asking to be listed

Revision ID: 004
Revises: 003
"""
import sqlalchemy as sa
from alembic import op
from sqlalchemy.dialects.postgresql import ARRAY, UUID

revision = "004"
down_revision = "003"
branch_labels = None
depends_on = None


def upgrade() -> None:
    op.create_table(
        "brand_submissions",
        sa.Column("id", UUID(as_uuid=True), primary_key=True),
        sa.Column("brand_name", sa.String(255), nullable=False),
        sa.Column("website", sa.Text, nullable=False),
        sa.Column("contact_email", sa.String(320), nullable=False),
        sa.Column("sells", sa.String(10), nullable=False),
        sa.Column("aesthetics", ARRAY(sa.String), nullable=False),
        sa.Column("feed_url", sa.Text),
        sa.Column("about", sa.Text),
        sa.Column("permission_text", sa.Text, nullable=False),
        sa.Column("status", sa.String(20), nullable=False),
        sa.Column("created_at", sa.DateTime(timezone=True), nullable=False),
    )


def downgrade() -> None:
    op.drop_table("brand_submissions")
