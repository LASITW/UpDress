import uuid
import re
import logging
from typing import Literal

from fastapi import APIRouter, Depends, HTTPException, Query, Request, Response
from sqlalchemy.ext.asyncio import AsyncSession
from sqlalchemy import select

from app.core.dependencies import get_db, get_session_id
from app.core.rate_limit import limiter
from app.models.listing import Listing
from app.models.submission import not_hidden
from app.schemas.listing import ListingOut
from app.services.deck_curator import DeckCurator

router = APIRouter(prefix="/listings", tags=["listings"])
logger = logging.getLogger(__name__)

# Allowed enum values for filter fields — prevents injection of arbitrary strings
_VALID_CONDITIONS = {"new", "like_new", "good", "fair", "poor"}
_VALID_BRAND_TIERS = {"luxury", "designer", "streetwear", "contemporary", "sportswear", "fast-fashion"}
_VALID_AESTHETICS = {
    "streetwear", "minimalist", "preppy", "old-money", "gorpcore",
    "techwear", "y2k", "vintage", "workwear", "cottagecore",
    "dark-academia", "avant-garde", "sport", "luxury-casual",
}

# Brand name: allow letters, numbers, spaces, hyphens — max 80 chars
_BRAND_PATTERN = re.compile(r"^[\w\s\-&.]{1,80}$")


@router.get("", response_model=list[ListingOut])
@limiter.limit("60/minute")
async def browse_listings(
    request: Request,
    response: Response,
    aesthetic: list[str] | None = Query(default=None),
    type: str | None = Query(default=None, max_length=50),
    color: str | None = Query(default=None, max_length=30),
    brand_tier: str | None = Query(default=None),
    brand: str | None = Query(default=None, max_length=80),
    price_min: float | None = Query(default=None, ge=0, le=100_000),
    price_max: float | None = Query(default=None, ge=0, le=100_000),
    condition: str | None = Query(default=None),
    sort: Literal["featured", "newest", "price_low", "price_high"] = Query(default="featured"),
    page: int = Query(default=1, ge=1, le=1000),
    page_size: int = Query(default=40, ge=1, le=100),
    db: AsyncSession = Depends(get_db),
    session_id: uuid.UUID = Depends(get_session_id),
):
    """
    The general shop for the section this session shops. Not personalised: that is
    /feed. X-Total-Count holds the match count.
    """

    # Validate enum filter values
    if condition and condition not in _VALID_CONDITIONS:
        raise HTTPException(status_code=422, detail=f"Invalid condition. Allowed: {sorted(_VALID_CONDITIONS)}")
    if brand_tier and brand_tier not in _VALID_BRAND_TIERS:
        raise HTTPException(status_code=422, detail=f"Invalid brand_tier. Allowed: {sorted(_VALID_BRAND_TIERS)}")
    if aesthetic:
        invalid = [a for a in aesthetic if a not in _VALID_AESTHETICS]
        if invalid:
            raise HTTPException(status_code=422, detail=f"Invalid aesthetic values: {invalid}")

    # Validate brand name pattern (prevents wildcard/SQL-like injection)
    if brand and not _BRAND_PATTERN.match(brand):
        raise HTTPException(status_code=422, detail="Invalid brand name format")

    # Price range sanity check
    if price_min is not None and price_max is not None and price_min > price_max:
        raise HTTPException(status_code=422, detail="price_min must not exceed price_max")

    listings, total = await DeckCurator(db).browse(
        session_id, page, page_size, sort=sort,
        aesthetic=aesthetic, type=type, color=color, brand_tier=brand_tier, brand=brand,
        price_min=price_min, price_max=price_max, condition=condition,
    )
    response.headers["X-Total-Count"] = str(total)
    return listings


@router.get("/{listing_id}", response_model=ListingOut)
@limiter.limit("60/minute")
async def get_listing(
    request: Request,
    listing_id: uuid.UUID,
    db: AsyncSession = Depends(get_db),
):
    """Get a single listing by ID."""
    result = await db.execute(
        select(Listing).where(Listing.id == listing_id, not_hidden(Listing.brand))
    )
    listing = result.scalar_one_or_none()
    if not listing:
        raise HTTPException(status_code=404, detail="Listing not found")
    return listing
