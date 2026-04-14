"""add clip_embedding to listings

Revision ID: 002
Revises: 001
Create Date: 2026-04-13
"""
from alembic import op
import sqlalchemy as sa
import pgvector.sqlalchemy


revision = "002"
down_revision = "001"
branch_labels = None
depends_on = None


def upgrade() -> None:
    op.add_column(
        "listings",
        sa.Column("clip_embedding", pgvector.sqlalchemy.Vector(512), nullable=True),
    )
    # HNSW index for fast ANN cosine search on listing images
    op.execute(
        "CREATE INDEX ix_listings_clip_hnsw ON listings "
        "USING hnsw (clip_embedding vector_cosine_ops) "
        "WITH (m = 16, ef_construction = 200)"
    )


def downgrade() -> None:
    op.execute("DROP INDEX IF EXISTS ix_listings_clip_hnsw")
    op.drop_column("listings", "clip_embedding")
