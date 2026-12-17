import uuid
from datetime import datetime, timezone

from sqlalchemy import DateTime, String, Text, func, select
from sqlalchemy.dialects.postgresql import ARRAY, UUID
from sqlalchemy.orm import Mapped, mapped_column

from app.db.base import Base


class BrandSubmission(Base):
    """A brand asking to be listed. Holds contact details: never expose through the API."""
    __tablename__ = "brand_submissions"

    id: Mapped[uuid.UUID] = mapped_column(UUID(as_uuid=True), primary_key=True, default=uuid.uuid4)
    brand_name: Mapped[str] = mapped_column(String(255))
    website: Mapped[str] = mapped_column(Text)
    contact_email: Mapped[str] = mapped_column(String(320))
    sells: Mapped[str] = mapped_column(String(10))            # men | women | unisex
    aesthetics: Mapped[list] = mapped_column(ARRAY(String), default=list)
    feed_url: Mapped[str | None] = mapped_column(Text, nullable=True)
    about: Mapped[str | None] = mapped_column(Text, nullable=True)
    permission_text: Mapped[str] = mapped_column(Text)        # exactly what they agreed to
    status: Mapped[str] = mapped_column(String(20), default="pending")
    created_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True), default=lambda: datetime.now(timezone.utc)
    )


class Report(Base):
    """A request to remove photos, or a wrong label. May hold an email: never expose through the API."""
    __tablename__ = "reports"

    id: Mapped[uuid.UUID] = mapped_column(UUID(as_uuid=True), primary_key=True, default=uuid.uuid4)
    kind: Mapped[str] = mapped_column(String(20))             # remove_photos | wrong_label | other
    brand: Mapped[str | None] = mapped_column(String(255), nullable=True)
    message: Mapped[str] = mapped_column(Text)
    contact_email: Mapped[str | None] = mapped_column(String(320), nullable=True)
    status: Mapped[str] = mapped_column(String(20), default="pending")
    created_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True), default=lambda: datetime.now(timezone.utc)
    )


class HiddenBrand(Base):
    """A brand that asked not to be shown. Imports skip it."""
    __tablename__ = "hidden_brands"

    name: Mapped[str] = mapped_column(String(255), primary_key=True)
    created_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True), default=lambda: datetime.now(timezone.utc)
    )


def not_hidden(brand):
    """Condition for queries that may return sold-out items, which `available` can't filter."""
    return func.lower(func.coalesce(brand, "")).notin_(select(func.lower(HiddenBrand.name)))
