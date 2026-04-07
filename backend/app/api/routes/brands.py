import uuid
from fastapi import APIRouter, Depends, HTTPException, Query
from sqlalchemy.ext.asyncio import AsyncSession
from sqlalchemy import select, delete

from app.core.dependencies import get_db, get_session_id
from app.models.brand import Brand, BrandFollow
from app.models.listing import Listing
from app.schemas.brand import BrandOut
from app.schemas.listing import ListingOut
from app.services.brand_recommender import BrandRecommender

router = APIRouter(prefix="/brands", tags=["brands"])


@router.get("/recommended", response_model=list[BrandOut])
async def get_recommended_brands(
    limit: int = Query(default=20, le=50),
    session_id: uuid.UUID = Depends(get_session_id),
    db: AsyncSession = Depends(get_db),
):
    recommender = BrandRecommender(db)
    return await recommender.get_new_to_you(session_id, limit=limit)


@router.get("/{brand_name}", response_model=BrandOut)
async def get_brand(
    brand_name: str,
    db: AsyncSession = Depends(get_db),
    session_id: uuid.UUID = Depends(get_session_id),
):
    result = await db.execute(
        select(Brand).where(Brand.name.ilike(brand_name))
    )
    brand = result.scalar_one_or_none()
    if not brand:
        raise HTTPException(status_code=404, detail="Brand not found")

    # Check if followed
    follow_result = await db.execute(
        select(BrandFollow).where(
            BrandFollow.session_id == session_id,
            BrandFollow.brand_name == brand_name,
        )
    )
    is_followed = follow_result.scalar_one_or_none() is not None
    return BrandOut(**brand.__dict__, is_followed=is_followed)


@router.get("/{brand_name}/listings", response_model=list[ListingOut])
async def get_brand_listings(
    brand_name: str,
    page: int = Query(default=1, ge=1),
    page_size: int = Query(default=40, le=100),
    db: AsyncSession = Depends(get_db),
):
    result = await db.execute(
        select(Listing)
        .where(Listing.brand.ilike(f"%{brand_name}%"), Listing.available == True)
        .order_by(Listing.scraped_at.desc())
        .offset((page - 1) * page_size)
        .limit(page_size)
    )
    return result.scalars().all()


@router.post("/{brand_name}/follow", status_code=204)
async def follow_brand(
    brand_name: str,
    session_id: uuid.UUID = Depends(get_session_id),
    db: AsyncSession = Depends(get_db),
):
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
async def unfollow_brand(
    brand_name: str,
    session_id: uuid.UUID = Depends(get_session_id),
    db: AsyncSession = Depends(get_db),
):
    await db.execute(
        delete(BrandFollow).where(
            BrandFollow.session_id == session_id,
            BrandFollow.brand_name == brand_name,
        )
    )
    await db.commit()
