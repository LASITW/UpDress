import uuid
import re
import logging
from fastapi import APIRouter, Depends, HTTPException, Query, Request
from sqlalchemy.ext.asyncio import AsyncSession
from sqlalchemy import select, and_

from app.core.dependencies import get_db, get_session_id
from app.core.rate_limit import limiter
from app.models.listing import Listing
from app.schemas.listing import ListingOut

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
    aesthetic: list[str] | None = Query(default=None),
    type: str | None = Query(default=None, max_length=50),
    color: str | None = Query(default=None, max_length=30),
    brand_tier: str | None = Query(default=None),
    brand: str | None = Query(default=None, max_length=80),
    price_min: float | None = Query(default=None, ge=0, le=100_000),
    price_max: float | None = Query(default=None, ge=0, le=100_000),
    condition: str | None = Query(default=None),
    page: int = Query(default=1, ge=1, le=1000),
    page_size: int = Query(default=40, ge=1, le=100),
    db: AsyncSession = Depends(get_db),
    session_id: uuid.UUID = Depends(get_session_id),
):
    """Browse marketplace listings with optional filters."""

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

    filters = [Listing.available == True]

    if brand:
        # SQLAlchemy parameterises this — safe from SQL injection
        filters.append(Listing.brand.ilike(f"%{brand}%"))
    if condition:
        filters.append(Listing.condition == condition)
    if price_min is not None:
        filters.append(Listing.price >= price_min)
    if price_max is not None:
        filters.append(Listing.price <= price_max)
    if type:
        filters.append(Listing.tags["type"].astext == type)
    if color:
        filters.append(Listing.tags["color_primary"].astext == color)
    if brand_tier:
        filters.append(Listing.tags["brand_tier"].astext == brand_tier)
    if aesthetic:
        for a in aesthetic:
            filters.append(Listing.tags["aesthetic"].contains([a]))

    result = await db.execute(
        select(Listing)
        .where(and_(*filters))
        .order_by(Listing.scraped_at.desc())
        .offset((page - 1) * page_size)
        .limit(page_size)
    )
    return result.scalars().all()


@router.get("/{listing_id}", response_model=ListingOut)
@limiter.limit("60/minute")
async def get_listing(
    request: Request,
    listing_id: uuid.UUID,
    db: AsyncSession = Depends(get_db),
):
    """Get a single listing by ID."""
    result = await db.execute(
        select(Listing).where(Listing.id == listing_id)
    )
    listing = result.scalar_one_or_none()
    if not listing:
        raise HTTPException(status_code=404, detail="Listing not found")
    return listing
