import uuid

from fastapi import APIRouter, Depends, Query, Request
from pydantic import BaseModel
from sqlalchemy.ext.asyncio import AsyncSession

from app.core.dependencies import get_db, get_session_id
from app.core.rate_limit import limiter
from app.schemas.listing import ListingOut
from app.schemas.outfit import OutfitOut
from app.services.deck_curator import DeckCurator

router = APIRouter(prefix="/feed", tags=["feed"])


class BecauseOut(BaseModel):
    outfit: OutfitOut
    listings: list[ListingOut]


@router.get("", response_model=list[ListingOut])
@limiter.limit("60/minute")
async def get_feed(
    request: Request,
    type: str | None = Query(default=None, max_length=50),
    page: int = Query(default=1, ge=1, le=500),
    page_size: int = Query(default=40, ge=1, le=100),
    session_id: uuid.UUID = Depends(get_session_id),
    db: AsyncSession = Depends(get_db),
):
    """Closest matches to this session's likes and saves. Empty until it has some."""
    return await DeckCurator(db).for_you(session_id, page, page_size, type=type)


@router.get("/because", response_model=list[BecauseOut])
@limiter.limit("60/minute")
async def get_because(
    request: Request,
    session_id: uuid.UUID = Depends(get_session_id),
    db: AsyncSession = Depends(get_db),
):
    """Recently liked looks, each with the items most like it."""
    rows = await DeckCurator(db).because_you_liked(session_id)
    return [{"outfit": outfit, "listings": listings} for outfit, listings in rows]
