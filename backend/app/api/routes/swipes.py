import uuid
import logging
from fastapi import APIRouter, Depends, HTTPException, Request
from sqlalchemy.exc import IntegrityError
from sqlalchemy.ext.asyncio import AsyncSession
from sqlalchemy import select

from app.core.dependencies import get_db, get_session_id
from app.core.rate_limit import limiter
from app.models.swipe import Swipe
from app.models.outfit import Outfit
from app.models.session import Session
from app.schemas.swipe import SwipeIn, SwipeOut
from app.services.preference_engine import PreferenceEngine

router = APIRouter(prefix="/swipes", tags=["swipes"])
logger = logging.getLogger(__name__)


@router.post("", response_model=SwipeOut)
@limiter.limit("120/minute")
async def record_swipe(
    request: Request,
    payload: SwipeIn,
    session_id: uuid.UUID = Depends(get_session_id),
    db: AsyncSession = Depends(get_db),
):
    """
    Record a swipe event and update the session preference vector.
    Returns the swipe record.

    Rate limit: 120 swipes/minute per session.
    """
    # Validate outfit exists
    outfit_result = await db.execute(
        select(Outfit).where(Outfit.id == payload.outfit_id, Outfit.available == True)
    )
    outfit = outfit_result.scalar_one_or_none()
    if not outfit:
        raise HTTPException(status_code=404, detail="Outfit not found")

    # Guard: session must exist (get_session_id always creates one, but be safe)
    session_result = await db.execute(
        select(Session).where(Session.session_id == session_id)
    )
    session = session_result.scalar_one_or_none()
    if not session:
        raise HTTPException(status_code=404, detail="Session not found")

    # Persist swipe event
    swipe = Swipe(
        session_id=session_id,
        outfit_id=payload.outfit_id,
        direction=payload.direction,
        event_type=payload.event_type,
    )
    db.add(swipe)
    try:
        await db.flush()
    except IntegrityError:
        # Sent twice, such as a retry after a dropped connection: count it once
        await db.rollback()
        first = await db.scalar(select(Swipe).where(
            Swipe.session_id == session_id, Swipe.outfit_id == payload.outfit_id,
            Swipe.event_type.in_(("swipe", "swipe_after_detail")),
        ))
        return SwipeOut.model_validate(first, from_attributes=True)

    # Update preference vector
    engine = PreferenceEngine()
    updated_vector = engine.update(
        vector=session.preference_vector or {},
        outfit_tags=outfit.tags or {},
        event_type=payload.event_type,
        direction=payload.direction,
    )
    session.preference_vector = updated_vector
    session.total_swipes = (session.total_swipes or 0) + 1

    await db.commit()
    await db.refresh(swipe)

    logger.debug(
        "Swipe recorded session=%s outfit=%s direction=%s",
        session_id,
        payload.outfit_id,
        payload.direction,
    )

    return SwipeOut.model_validate(swipe, from_attributes=True)
