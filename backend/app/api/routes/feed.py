import uuid
from fastapi import APIRouter, Depends, Query
from sqlalchemy.ext.asyncio import AsyncSession

from app.core.dependencies import get_db, get_session_id
from app.schemas.listing import ListingOut
from app.services.deck_curator import DeckCurator

router = APIRouter(prefix="/feed", tags=["feed"])


@router.get("", response_model=list[ListingOut])
async def get_feed(
    page: int = Query(default=1, ge=1),
    page_size: int = Query(default=40, le=100),
    session_id: uuid.UUID = Depends(get_session_id),
    db: AsyncSession = Depends(get_db),
):
    """
    Personalised product feed — individual listings scored against
    the session's preference vector. Paginated.
    """
    curator = DeckCurator(db)
    return await curator.get_personalized_feed(session_id, page=page, page_size=page_size)
