import uuid
import logging
from fastapi import APIRouter, Depends, HTTPException, Query, Request
from sqlalchemy.ext.asyncio import AsyncSession
from sqlalchemy import select, delete

from app.core.dependencies import get_db, get_session_id
from app.core.rate_limit import limiter
from app.models.brand import Brand, BrandFollow
from app.models.listing import Listing
from app.schemas.brand import BrandOut
from app.schemas.listing import ListingOut
from app.services.brand_recommender import BrandRecommender

router = APIRouter(prefix="/brands", tags=["brands"])
logger = logging.getLogger(__name__)


@router.get("/recommended", response_model=list[BrandOut])
@limiter.limit("30/minute")
async def get_recommended_brands(
    request: Request,
    limit: int = Query(default=20, ge=1, le=50),
    session_id: uuid.UUID = Depends(get_session_id),
    db: AsyncSession = Depends(get_db),
):
    """Return brands ranked by cosine similarity to the user's aesthetic embedding."""
    recommender = BrandRecommender(db)
    return await recommender.get_new_to_you(session_id, limit=limit)


@router.get("/{brand_name}", response_model=BrandOut)
@limiter.limit("60/minute")
async def get_brand(
    request: Request,
    brand_name: str,
    db: AsyncSession = Depends(get_db),
    session_id: uuid.UUID = Depends(get_session_id),
):
    """Return brand detail and whether this session follows it."""
    if len(brand_name) > 255:
        raise HTTPException(status_code=422, detail="brand_name too long")

    result = await db.execute(
        select(Brand).where(Brand.name.ilike(brand_name))
    )
    brand = result.scalar_one_or_none()
    if not brand:
        raise HTTPException(status_code=404, detail="Brand not found")

    follow_result = await db.execute(
        select(BrandFollow).where(
            BrandFollow.session_id == session_id,
            BrandFollow.brand_name == brand.name,
        )
    )
    is_followed = follow_result.scalar_one_or_none() is not None
    out = BrandOut.model_validate(brand)
    out.is_followed = is_followed
    return out


@router.get("/{brand_name}/listings", response_model=list[ListingOut])
@limiter.limit("60/minute")
async def get_brand_listings(
    request: Request,
    brand_name: str,
    page: int = Query(default=1, ge=1, le=1000),
    page_size: int = Query(default=40, ge=1, le=100),
    db: AsyncSession = Depends(get_db),
):
    """Return paginated listings for a brand."""
    if len(brand_name) > 255:
        raise HTTPException(status_code=422, detail="brand_name too long")

    result = await db.execute(
        select(Listing)
        .where(Listing.brand.ilike(f"%{brand_name}%"), Listing.available == True)
        .order_by(Listing.scraped_at.desc())
        .offset((page - 1) * page_size)
        .limit(page_size)
    )
    return result.scalars().all()


@router.post("/{brand_name}/follow", status_code=204)
@limiter.limit("20/minute")
async def follow_brand(
    request: Request,
    brand_name: str,
    session_id: uuid.UUID = Depends(get_session_id),
    db: AsyncSession = Depends(get_db),
):
    """Follow a brand. Idempotent."""
    if len(brand_name) > 255:
        raise HTTPException(status_code=422, detail="brand_name too long")

    existing = await db.execute(
        select(BrandFollow).where(
            BrandFollow.session_id == session_id,
            BrandFollow.brand_name == brand_name,
        )
    )
    if existing.scalar_one_or_none() is None:
        db.add(BrandFollow(session_id=session_id, brand_name=brand_name))
        await db.commit()


@router.delete("/{brand_name}/follow", status_code=204)
@limiter.limit("20/minute")
async def unfollow_brand(
    request: Request,
    brand_name: str,
    session_id: uuid.UUID = Depends(get_session_id),
    db: AsyncSession = Depends(get_db),
):
    """Unfollow a brand. Idempotent."""
    await db.execute(
        delete(BrandFollow).where(
            BrandFollow.session_id == session_id,
            BrandFollow.brand_name == brand_name,
        )
    )
    await db.commit()
