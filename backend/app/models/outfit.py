import uuid
from datetime import datetime, timezone

from sqlalchemy import String, Float, Boolean, DateTime, Text, Index, ForeignKey
from sqlalchemy.dialects.postgresql import UUID, JSONB
from sqlalchemy.orm import Mapped, mapped_column, relationship
from pgvector.sqlalchemy import Vector

from app.db.base import Base


class Outfit(Base):
    __tablename__ = "outfits"

    id: Mapped[uuid.UUID] = mapped_column(
        UUID(as_uuid=True), primary_key=True, default=uuid.uuid4
    )
    image_url: Mapped[str] = mapped_column(Text, nullable=False)
    source_url: Mapped[str | None] = mapped_column(Text, nullable=True)
    source_type: Mapped[str | None] = mapped_column(String(50), nullable=True)
    tags: Mapped[dict] = mapped_column(JSONB, default=dict)
    gender: Mapped[str | None] = mapped_column(String(10), nullable=True)  # men | women
    clip_embedding: Mapped[list | None] = mapped_column(Vector(512), nullable=True)
    completeness_score: Mapped[float] = mapped_column(Float, default=0.0)
    trending_score: Mapped[float] = mapped_column(Float, default=0.0)
    available: Mapped[bool] = mapped_column(Boolean, default=True)
    created_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True), default=lambda: datetime.now(timezone.utc)
    )

    items: Mapped[list["OutfitItem"]] = relationship("OutfitItem", back_populates="outfit")

    __table_args__ = (
        Index("ix_outfits_tags_gin", "tags", postgresql_using="gin"),
        Index("ix_outfits_available", "available"),
        Index("ix_outfits_completeness", "completeness_score"),
    )


class OutfitItem(Base):
    __tablename__ = "outfit_items"

    id: Mapped[uuid.UUID] = mapped_column(
        UUID(as_uuid=True), primary_key=True, default=uuid.uuid4
    )
    outfit_id: Mapped[uuid.UUID] = mapped_column(
        UUID(as_uuid=True), ForeignKey("outfits.id", ondelete="CASCADE")
    )
    listing_id: Mapped[uuid.UUID] = mapped_column(
        UUID(as_uuid=True), ForeignKey("listings.id", ondelete="CASCADE")
    )
    confidence: Mapped[float] = mapped_column(Float, default=1.0)
    item_role: Mapped[str] = mapped_column(String(50), default="primary")  # primary | secondary

    outfit: Mapped["Outfit"] = relationship("Outfit", back_populates="items")
