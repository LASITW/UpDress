import uuid
from fastapi import APIRouter, Depends, HTTPException, Query
from sqlalchemy.ext.asyncio import AsyncSession
from sqlalchemy import select, and_

from app.core.dependencies import get_db, get_session_id
from app.models.listing import Listing
from app.schemas.listing import ListingOut

router = APIRouter(prefix="/listings", tags=["listings"])


@router.get("", response_model=list[ListingOut])
async def browse_listings(
    aesthetic: list[str] | None = Query(default=None),
    type: str | None = Query(default=None),
    color: str | None = Query(default=None),
    brand_tier: str | None = Query(default=None),
    brand: str | None = Query(default=None),
    price_min: float | None = Query(default=None),
    price_max: float | None = Query(default=None),
    condition: str | None = Query(default=None),
    page: int = Query(default=1, ge=1),
    page_size: int = Query(default=40, le=100),
    db: AsyncSession = Depends(get_db),
    session_id: uuid.UUID = Depends(get_session_id),
):
    filters = [Listing.available == True]

    if brand:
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
        # GIN index: check if aesthetic array contains any of the requested values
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
async def get_listing(
    listing_id: uuid.UUID,
    db: AsyncSession = Depends(get_db),
):
    result = await db.execute(
        select(Listing).where(Listing.id == listing_id)
    )
    listing = result.scalar_one_or_none()
    if not listing:
        raise HTTPException(status_code=404, detail="Listing not found")
    return listing
