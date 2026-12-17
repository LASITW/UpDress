import uuid
from fastapi import APIRouter, Depends, HTTPException, Query, Request
from sqlalchemy.ext.asyncio import AsyncSession
from sqlalchemy import select
from sqlalchemy.orm import selectinload

from app.core.dependencies import get_db, get_session_id
from app.core.rate_limit import limiter
from app.models.outfit import Outfit
from app.schemas.outfit import OutfitOut
from app.services.similar_items import SimilarItemsService

router = APIRouter(prefix="/outfits", tags=["outfits"])


@router.get("/{outfit_id}", response_model=OutfitOut)
@limiter.limit("60/minute")
async def get_outfit(
    request: Request,
    outfit_id: uuid.UUID,
    db: AsyncSession = Depends(get_db),
    session_id: uuid.UUID = Depends(get_session_id),
):
    """Return outfit detail including linked marketplace items."""
    result = await db.execute(
        select(Outfit)
        .options(selectinload(Outfit.items))
        .where(Outfit.id == outfit_id, Outfit.available.is_(True))
    )
    outfit = result.scalar_one_or_none()
    if not outfit:
        raise HTTPException(status_code=404, detail="Outfit not found")
    return outfit


@router.get("/{outfit_id}/similar", response_model=list[OutfitOut])
@limiter.limit("30/minute")
async def get_similar_outfits(
    request: Request,
    outfit_id: uuid.UUID,
    limit: int = Query(default=6, ge=1, le=20),
    db: AsyncSession = Depends(get_db),
    session_id: uuid.UUID = Depends(get_session_id),
):
    """Return visually similar outfits via pgvector cosine ANN search."""
    svc = SimilarItemsService(db)
    return await svc.similar_outfits(outfit_id, limit=limit)
