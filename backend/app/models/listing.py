import uuid
from datetime import datetime, timezone

from sqlalchemy import String, Float, Boolean, DateTime, Text, Index
from sqlalchemy.dialects.postgresql import UUID, JSONB, ARRAY
from sqlalchemy.orm import Mapped, mapped_column
from pgvector.sqlalchemy import Vector

from app.db.base import Base


class Listing(Base):
    __tablename__ = "listings"

    id: Mapped[uuid.UUID] = mapped_column(
        UUID(as_uuid=True), primary_key=True, default=uuid.uuid4
    )
    source: Mapped[str] = mapped_column(String(50))          # grailed | depop | vinted | nike | ...
    source_id: Mapped[str] = mapped_column(String(255))      # ID on source platform
    url: Mapped[str] = mapped_column(Text)
    title: Mapped[str] = mapped_column(Text)
    description: Mapped[str | None] = mapped_column(Text, nullable=True)
    price: Mapped[float | None] = mapped_column(Float, nullable=True)
    currency: Mapped[str] = mapped_column(String(10), default="USD")
    brand: Mapped[str | None] = mapped_column(String(255), nullable=True)
    category: Mapped[str | None] = mapped_column(String(255), nullable=True)
    condition: Mapped[str | None] = mapped_column(String(50), nullable=True)
    images: Mapped[list] = mapped_column(ARRAY(Text), default=list)
    seller_id: Mapped[str | None] = mapped_column(String(255), nullable=True)
    tags: Mapped[dict] = mapped_column(JSONB, default=dict)
    gender: Mapped[str | None] = mapped_column(String(10), nullable=True)  # men | women | unisex
    clip_embedding: Mapped[list | None] = mapped_column(Vector(512), nullable=True)
    available: Mapped[bool] = mapped_column(Boolean, default=True)
    listed_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True), nullable=True)
    scraped_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True), default=lambda: datetime.now(timezone.utc)
    )

    __table_args__ = (
        Index("ix_listings_source_source_id", "source", "source_id", unique=True),
        Index("ix_listings_tags_gin", "tags", postgresql_using="gin"),
        Index("ix_listings_brand", "brand"),
        Index("ix_listings_available", "available"),
    )
