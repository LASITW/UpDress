"""initial schema

Revision ID: 001
Revises:
Create Date: 2026-04-06
"""
from alembic import op
import sqlalchemy as sa
from sqlalchemy.dialects.postgresql import UUID, JSONB, ARRAY
import pgvector


revision = "001"
down_revision = None
branch_labels = None
depends_on = None


def upgrade() -> None:
    # Enable extensions
    op.execute("CREATE EXTENSION IF NOT EXISTS vector")
    op.execute("CREATE EXTENSION IF NOT EXISTS pgcrypto")

    # users (stub — for future account migration)
    op.create_table(
        "users",
        sa.Column("id", UUID(as_uuid=True), primary_key=True, server_default=sa.text("gen_random_uuid()")),
        sa.Column("email", sa.String(255), unique=True, nullable=True),
        sa.Column("created_at", sa.DateTime(timezone=True), server_default=sa.func.now()),
    )

    # sessions
    op.create_table(
        "sessions",
        sa.Column("session_id", UUID(as_uuid=True), primary_key=True, server_default=sa.text("gen_random_uuid()")),
        sa.Column("created_at", sa.DateTime(timezone=True), server_default=sa.func.now()),
        sa.Column("user_id", UUID(as_uuid=True), sa.ForeignKey("users.id", ondelete="SET NULL"), nullable=True),
        sa.Column("preference_vector", JSONB, server_default="{}"),
        sa.Column("total_swipes", sa.Integer, server_default="0"),
        sa.Column("last_active", sa.DateTime(timezone=True), server_default=sa.func.now()),
    )

    # listings
    op.create_table(
        "listings",
        sa.Column("id", UUID(as_uuid=True), primary_key=True, server_default=sa.text("gen_random_uuid()")),
        sa.Column("source", sa.String(50), nullable=False),
        sa.Column("source_id", sa.String(255), nullable=False),
        sa.Column("url", sa.Text, nullable=False),
        sa.Column("title", sa.Text, nullable=False),
        sa.Column("description", sa.Text, nullable=True),
        sa.Column("price", sa.Float, nullable=True),
        sa.Column("currency", sa.String(10), server_default="USD"),
        sa.Column("brand", sa.String(255), nullable=True),
        sa.Column("category", sa.String(255), nullable=True),
        sa.Column("condition", sa.String(50), nullable=True),
        sa.Column("images", ARRAY(sa.Text), server_default="{}"),
        sa.Column("seller_id", sa.String(255), nullable=True),
        sa.Column("tags", JSONB, server_default="{}"),
        sa.Column("available", sa.Boolean, server_default="true"),
        sa.Column("listed_at", sa.DateTime(timezone=True), nullable=True),
        sa.Column("scraped_at", sa.DateTime(timezone=True), server_default=sa.func.now()),
    )
    op.create_index("ix_listings_source_source_id", "listings", ["source", "source_id"], unique=True)
    op.create_index("ix_listings_tags_gin", "listings", ["tags"], postgresql_using="gin")
    op.create_index("ix_listings_brand", "listings", ["brand"])
    op.create_index("ix_listings_available", "listings", ["available"])

    # outfits
    op.create_table(
        "outfits",
        sa.Column("id", UUID(as_uuid=True), primary_key=True, server_default=sa.text("gen_random_uuid()")),
        sa.Column("image_url", sa.Text, nullable=False),
        sa.Column("source_url", sa.Text, nullable=True),
        sa.Column("source_type", sa.String(50), nullable=True),
        sa.Column("tags", JSONB, server_default="{}"),
        sa.Column("clip_embedding", pgvector.sqlalchemy.Vector(512), nullable=True),
        sa.Column("completeness_score", sa.Float, server_default="0.0"),
        sa.Column("trending_score", sa.Float, server_default="0.0"),
        sa.Column("available", sa.Boolean, server_default="true"),
        sa.Column("created_at", sa.DateTime(timezone=True), server_default=sa.func.now()),
    )
    op.create_index("ix_outfits_tags_gin", "outfits", ["tags"], postgresql_using="gin")
    op.create_index("ix_outfits_available", "outfits", ["available"])
    op.create_index("ix_outfits_completeness", "outfits", ["completeness_score"])
    # HNSW index for fast ANN search on 512-dim CLIP embeddings
    op.execute(
        "CREATE INDEX ix_outfits_clip_hnsw ON outfits "
        "USING hnsw (clip_embedding vector_cosine_ops) "
        "WITH (m = 16, ef_construction = 200)"
    )

    # outfit_items
    op.create_table(
        "outfit_items",
        sa.Column("id", UUID(as_uuid=True), primary_key=True, server_default=sa.text("gen_random_uuid()")),
        sa.Column("outfit_id", UUID(as_uuid=True), sa.ForeignKey("outfits.id", ondelete="CASCADE"), nullable=False),
        sa.Column("listing_id", UUID(as_uuid=True), sa.ForeignKey("listings.id", ondelete="CASCADE"), nullable=False),
        sa.Column("confidence", sa.Float, server_default="1.0"),
        sa.Column("item_role", sa.String(50), server_default="primary"),
    )

    # swipes
    op.create_table(
        "swipes",
        sa.Column("id", UUID(as_uuid=True), primary_key=True, server_default=sa.text("gen_random_uuid()")),
        sa.Column("session_id", UUID(as_uuid=True), sa.ForeignKey("sessions.session_id", ondelete="CASCADE"), nullable=False),
        sa.Column("outfit_id", UUID(as_uuid=True), sa.ForeignKey("outfits.id", ondelete="CASCADE"), nullable=False),
        sa.Column("direction", sa.String(10), nullable=False),
        sa.Column("event_type", sa.String(50), nullable=False),
        sa.Column("timestamp", sa.DateTime(timezone=True), server_default=sa.func.now()),
    )
    op.create_index("ix_swipes_session_id", "swipes", ["session_id"])
    op.create_index("ix_swipes_outfit_id", "swipes", ["outfit_id"])
    op.create_index("ix_swipes_timestamp", "swipes", ["timestamp"])

    # bookmarks
    op.create_table(
        "bookmarks",
        sa.Column("id", UUID(as_uuid=True), primary_key=True, server_default=sa.text("gen_random_uuid()")),
        sa.Column("session_id", UUID(as_uuid=True), sa.ForeignKey("sessions.session_id", ondelete="CASCADE"), nullable=False),
        sa.Column("listing_id", UUID(as_uuid=True), sa.ForeignKey("listings.id", ondelete="CASCADE"), nullable=False),
        sa.Column("created_at", sa.DateTime(timezone=True), server_default=sa.func.now()),
    )
    op.create_index("ix_bookmarks_session_id", "bookmarks", ["session_id"])

    # brands
    op.create_table(
        "brands",
        sa.Column("id", UUID(as_uuid=True), primary_key=True, server_default=sa.text("gen_random_uuid()")),
        sa.Column("name", sa.String(255), unique=True, nullable=False),
        sa.Column("tier", sa.String(50), nullable=True),
        sa.Column("aesthetic_tags", ARRAY(sa.String), server_default="{}"),
        sa.Column("price_range", sa.String(20), nullable=True),
        sa.Column("logo_url", sa.Text, nullable=True),
        sa.Column("vector", pgvector.sqlalchemy.Vector(512), nullable=True),
        sa.Column("updated_at", sa.DateTime(timezone=True), server_default=sa.func.now()),
    )
    op.create_index("ix_brands_name", "brands", ["name"])

    # brand_follows
    op.create_table(
        "brand_follows",
        sa.Column("id", UUID(as_uuid=True), primary_key=True, server_default=sa.text("gen_random_uuid()")),
        sa.Column("session_id", UUID(as_uuid=True), sa.ForeignKey("sessions.session_id", ondelete="CASCADE"), nullable=False),
        sa.Column("brand_name", sa.String(255), nullable=False),
        sa.Column("created_at", sa.DateTime(timezone=True), server_default=sa.func.now()),
    )
    op.create_index("ix_brand_follows_session_id", "brand_follows", ["session_id"])

    # scrape_jobs
    op.create_table(
        "scrape_jobs",
        sa.Column("id", UUID(as_uuid=True), primary_key=True, server_default=sa.text("gen_random_uuid()")),
        sa.Column("source", sa.String(50), nullable=False),
        sa.Column("status", sa.String(20), server_default="pending"),
        sa.Column("started_at", sa.DateTime(timezone=True), nullable=True),
        sa.Column("completed_at", sa.DateTime(timezone=True), nullable=True),
        sa.Column("listings_found", sa.Integer, server_default="0"),
        sa.Column("errors", JSONB, server_default="{}"),
    )


def downgrade() -> None:
    op.drop_table("scrape_jobs")
    op.drop_table("brand_follows")
    op.drop_table("brands")
    op.drop_table("bookmarks")
    op.drop_table("swipes")
    op.drop_table("outfit_items")
    op.drop_table("outfits")
    op.drop_table("listings")
    op.drop_table("sessions")
    op.drop_table("users")
    op.execute("DROP EXTENSION IF EXISTS vector")
    op.execute("DROP EXTENSION IF EXISTS pgcrypto")
