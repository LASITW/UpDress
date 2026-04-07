import uuid
from fastapi import APIRouter, Depends, HTTPException
from sqlalchemy.ext.asyncio import AsyncSession
from sqlalchemy import select, delete
from sqlalchemy.orm import selectinload

from app.core.dependencies import get_db, get_session_id
from app.models.swipe import Bookmark
from app.models.listing import Listing
from app.schemas.listing import ListingOut

router = APIRouter(prefix="/bookmarks", tags=["bookmarks"])


@router.get("", response_model=list[ListingOut])
async def get_bookmarks(
    session_id: uuid.UUID = Depends(get_session_id),
    db: AsyncSession = Depends(get_db),
):
    result = await db.execute(
        select(Listing)
        .join(Bookmark, Bookmark.listing_id == Listing.id)
        .where(Bookmark.session_id == session_id)
        .order_by(Bookmark.created_at.desc())
    )
    return result.scalars().all()


@router.post("/{listing_id}", status_code=204)
async def add_bookmark(
    listing_id: uuid.UUID,
    session_id: uuid.UUID = Depends(get_session_id),
    db: AsyncSession = Depends(get_db),
):
    listing = await db.get(Listing, listing_id)
    if not listing:
        raise HTTPException(status_code=404, detail="Listing not found")

    existing = await db.execute(
        select(Bookmark).where(
            Bookmark.session_id == session_id,
            Bookmark.listing_id == listing_id,
        )
    )
    if existing.scalar_one_or_none() is None:
        db.add(Bookmark(session_id=session_id, listing_id=listing_id))
        await db.commit()


@router.delete("/{listing_id}", status_code=204)
async def remove_bookmark(
    listing_id: uuid.UUID,
    session_id: uuid.UUID = Depends(get_session_id),
    db: AsyncSession = Depends(get_db),
):
    await db.execute(
        delete(Bookmark).where(
            Bookmark.session_id == session_id,
            Bookmark.listing_id == listing_id,
        )
    )
    await db.commit()
