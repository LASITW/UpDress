import uuid
import logging
from fastapi import APIRouter, Depends, HTTPException, Request
from sqlalchemy.ext.asyncio import AsyncSession
from sqlalchemy import select

from app.core.dependencies import get_db, get_session_id
from app.core.rate_limit import limiter
from app.models.swipe import Swipe
from app.models.outfit import Outfit
from app.models.session import Session
from app.schemas.swipe import SwipeIn, SwipeOut
from app.services.preference_engine import PreferenceEngine
from app.services.deck_curator import DeckCurator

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
    Returns the swipe record + a pre-fetched next card.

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

    # Pre-fetch one next card
    curator = DeckCurator(db)
    next_cards = await curator.get_deck(session_id, n=1)
    next_card = next_cards[0] if next_cards else None

    return SwipeOut(
        id=swipe.id,
        outfit_id=swipe.outfit_id,
        direction=swipe.direction,
        event_type=swipe.event_type,
        timestamp=swipe.timestamp,
        next_card=next_card,
    )
