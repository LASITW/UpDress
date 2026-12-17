"""Ready for a public database: locked tables, hidden brands, reports, no double swipes or saves

Revision ID: 005
Revises: 004
"""
import sqlalchemy as sa
from alembic import op
from sqlalchemy.dialects.postgresql import UUID

revision = "005"
down_revision = "004"
branch_labels = None
depends_on = None

SWIPES = "event_type IN ('swipe', 'swipe_after_detail')"


def upgrade() -> None:
    op.create_table(
        "hidden_brands",
        sa.Column("name", sa.String(255), primary_key=True),
        sa.Column("created_at", sa.DateTime(timezone=True), nullable=False),
    )
    op.create_table(
        "reports",
        sa.Column("id", UUID(as_uuid=True), primary_key=True),
        sa.Column("kind", sa.String(20), nullable=False),
        sa.Column("brand", sa.String(255)),
        sa.Column("message", sa.Text, nullable=False),
        sa.Column("contact_email", sa.String(320)),
        sa.Column("status", sa.String(20), nullable=False),
        sa.Column("created_at", sa.DateTime(timezone=True), nullable=False),
    )
    op.create_index("ix_scrape_jobs_source_started", "scrape_jobs", ["source", "started_at"])

    # Keep the newest of any repeats
    op.execute(f"""
        DELETE FROM swipes a USING swipes b
        WHERE a.{SWIPES} AND b.{SWIPES} AND a.session_id = b.session_id AND a.outfit_id = b.outfit_id
          AND (a.timestamp, a.id) < (b.timestamp, b.id)
    """)
    op.create_index("swipes_once", "swipes", ["session_id", "outfit_id"], unique=True, postgresql_where=sa.text(SWIPES))
    op.execute("""
        DELETE FROM bookmarks a USING bookmarks b
        WHERE a.session_id = b.session_id AND a.listing_id = b.listing_id AND (a.created_at, a.id) < (b.created_at, b.id)
    """)
    op.create_unique_constraint("bookmarks_once", "bookmarks", ["session_id", "listing_id"])

    # Supabase can publish tables over the internet. With row security on and no
    # policies it returns nothing; the API connects as the owner, who is exempt.
    op.execute("""
        DO $$ DECLARE t text; BEGIN
          FOR t IN SELECT tablename FROM pg_tables WHERE schemaname = 'public' LOOP
            EXECUTE format('ALTER TABLE public.%I ENABLE ROW LEVEL SECURITY', t);
          END LOOP;
        END $$
    """)


def downgrade() -> None:
    op.execute("""
        DO $$ DECLARE t text; BEGIN
          FOR t IN SELECT tablename FROM pg_tables WHERE schemaname = 'public' LOOP
            EXECUTE format('ALTER TABLE public.%I DISABLE ROW LEVEL SECURITY', t);
          END LOOP;
        END $$
    """)
    op.drop_constraint("bookmarks_once", "bookmarks")
    op.drop_index("swipes_once", "swipes")
    op.drop_index("ix_scrape_jobs_source_started", "scrape_jobs")
    op.drop_table("reports")
    op.drop_table("hidden_brands")
