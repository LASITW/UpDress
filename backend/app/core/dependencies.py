import uuid
from datetime import datetime, timedelta, timezone
from typing import AsyncGenerator

from fastapi import Header, HTTPException, Depends
from sqlalchemy.ext.asyncio import AsyncSession
from sqlalchemy import select
from sqlalchemy.dialects.postgresql import insert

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
    Read X-Session-ID header. The frontend generates this ID and keeps it in
    localStorage; an ID we haven't seen gets a session row under that same ID.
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
            now = datetime.now(timezone.utc)
            if now - existing.last_active > timedelta(days=1):   # a write a day, not per request
                existing.last_active = now
                await db.commit()
            return session_uuid

        # First visit: keep the ID the browser generated, or it would get a fresh
        # session (and lose its taste) on every request. Several requests arrive
        # at once on first load, hence the conflict clause.
        await db.execute(
            insert(Session)
            .values(session_id=session_uuid, preference_vector={}, vibes=[])
            .on_conflict_do_nothing()
        )
        await db.commit()
        return session_uuid

    new_session = Session()
    db.add(new_session)
    await db.commit()
    await db.refresh(new_session)
    return new_session.session_id
