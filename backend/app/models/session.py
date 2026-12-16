import uuid
from datetime import datetime, timezone

from sqlalchemy import Integer, DateTime, String
from sqlalchemy.dialects.postgresql import UUID, JSONB
from sqlalchemy.orm import Mapped, mapped_column

from app.db.base import Base


class Session(Base):
    __tablename__ = "sessions"

    session_id: Mapped[uuid.UUID] = mapped_column(
        UUID(as_uuid=True), primary_key=True, default=uuid.uuid4
    )
    created_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True), default=lambda: datetime.now(timezone.utc)
    )
    preference_vector: Mapped[dict] = mapped_column(JSONB, default=dict)
    shop_for: Mapped[str | None] = mapped_column(String(10), nullable=True)  # men | women | all
    vibes: Mapped[list] = mapped_column(JSONB, default=list)                 # chosen aesthetics
    total_swipes: Mapped[int] = mapped_column(Integer, default=0)
    last_active: Mapped[datetime] = mapped_column(
        DateTime(timezone=True), default=lambda: datetime.now(timezone.utc)
    )
