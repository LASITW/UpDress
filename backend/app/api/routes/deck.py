import uuid
from fastapi import APIRouter, Depends, Query, Request
from sqlalchemy.ext.asyncio import AsyncSession

from app.core.dependencies import get_db, get_session_id
from app.core.rate_limit import limiter
from app.schemas.outfit import OutfitOut
from app.services.deck_curator import DeckCurator

router = APIRouter(prefix="/deck", tags=["deck"])


@router.get("", response_model=list[OutfitOut])
@limiter.limit("30/minute")
async def get_deck(
    request: Request,
    queued: list[uuid.UUID] = Query(default=[], max_length=50),
    session_id: uuid.UUID = Depends(get_session_id),
    db: AsyncSession = Depends(get_db),
):
    """
    Return up to 20 outfit cards for the swipe deck.
    Half explore across aesthetics at first, easing to a fifth as swipes build
    up; the rest match the session's section, vibes and taste.
    Excludes outfits already seen this session, and spaces out looks from the
    same brand. Pass the cards already in hand as `queued` (in order) so the new
    ones carry on from them without repeats.

    Rate limit: 30/minute per session.
    """
    curator = DeckCurator(db)
    return await curator.get_deck(session_id, queued=queued)
