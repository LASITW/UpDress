import uuid
from datetime import datetime, timezone
from typing import AsyncGenerator

from fastapi import Header, HTTPException, Depends
from sqlalchemy.ext.asyncio import AsyncSession
from sqlalchemy import select

from app.db.base import AsyncSessionLocal
from app.models.session import Session


async def get_db() -> AsyncGenerator[AsyncSession, None]:
    async with AsyncSessionLocal() as session:
        yield session


async def get_session_id(
    x_session_id: str | None = Header(default=None),
    db: AsyncSession = Depends(get_db),
) -> uuid.UUID:
    """
    Read X-Session-ID header. If missing or unknown, create a new session row
    and return the new session_id. Frontend stores this in localStorage.
    """
    if x_session_id:
        try:
            session_uuid = uuid.UUID(x_session_id)
        except ValueError:
            raise HTTPException(status_code=400, detail="Invalid session ID format")

        result = await db.execute(
            select(Session).where(Session.session_id == session_uuid)
        )
        existing = result.scalar_one_or_none()
        if existing:
            existing.last_active = datetime.now(timezone.utc)
            await db.commit()
            return session_uuid

    # Create new session
    new_session = Session()
    db.add(new_session)
    await db.commit()
    await db.refresh(new_session)
    return new_session.session_id
