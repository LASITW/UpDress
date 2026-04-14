import uuid
from fastapi import APIRouter, Depends, Request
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
    session_id: uuid.UUID = Depends(get_session_id),
    db: AsyncSession = Depends(get_db),
):
    """
    Return up to 20 outfit cards for the swipe deck.
    - Cold-start (< 10 swipes): maximally diverse across all 14 aesthetics.
    - Scored (>= 10 swipes): 80% preference-matched + 20% exploration.
    Excludes outfits already seen this session.

    Rate limit: 30/minute per session.
    """
    curator = DeckCurator(db)
    return await curator.get_deck(session_id)
