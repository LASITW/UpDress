import uuid
from fastapi import APIRouter, Depends, HTTPException, Request
from sqlalchemy.ext.asyncio import AsyncSession
from sqlalchemy import select, delete

from app.core.dependencies import get_db, get_session_id
from app.core.rate_limit import limiter
from app.models.swipe import Bookmark
from app.models.listing import Listing
from app.models.submission import not_hidden
from app.schemas.listing import ListingOut

router = APIRouter(prefix="/bookmarks", tags=["bookmarks"])


@router.get("", response_model=list[ListingOut])
@limiter.limit("60/minute")
async def get_bookmarks(
    request: Request,
    session_id: uuid.UUID = Depends(get_session_id),
    db: AsyncSession = Depends(get_db),
):
    """Return all listings bookmarked by this session, newest first."""
    result = await db.execute(
        select(Listing)
        .join(Bookmark, Bookmark.listing_id == Listing.id)
        .where(Bookmark.session_id == session_id, not_hidden(Listing.brand))
        .order_by(Bookmark.created_at.desc())
    )
    return result.scalars().all()


@router.post("/{listing_id}", status_code=204)
@limiter.limit("30/minute")
async def add_bookmark(
    request: Request,
    listing_id: uuid.UUID,
    session_id: uuid.UUID = Depends(get_session_id),
    db: AsyncSession = Depends(get_db),
):
    """Bookmark a listing. Idempotent — safe to call if already bookmarked."""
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
@limiter.limit("30/minute")
async def remove_bookmark(
    request: Request,
    listing_id: uuid.UUID,
    session_id: uuid.UUID = Depends(get_session_id),
    db: AsyncSession = Depends(get_db),
):
    """Remove a bookmark. Idempotent — safe to call if not bookmarked."""
    await db.execute(
        delete(Bookmark).where(
            Bookmark.session_id == session_id,
            Bookmark.listing_id == listing_id,
        )
    )
    await db.commit()
