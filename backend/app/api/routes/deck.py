import uuid
from fastapi import APIRouter, Depends
from sqlalchemy.ext.asyncio import AsyncSession

from app.core.dependencies import get_db, get_session_id
from app.schemas.outfit import OutfitOut
from app.services.deck_curator import DeckCurator

router = APIRouter(prefix="/deck", tags=["deck"])


@router.get("", response_model=list[OutfitOut])
async def get_deck(
    session_id: uuid.UUID = Depends(get_session_id),
    db: AsyncSession = Depends(get_db),
):
    """
    Return 20 outfit cards for the swipe deck.
    - cold-start (< 10 swipes): maximally diverse across all aesthetics
    - scored (>= 10 swipes): 80% preference-matched + 20% exploration
    Excludes outfits already seen this session.
    """
    curator = DeckCurator(db)
    return await curator.get_deck(session_id)
