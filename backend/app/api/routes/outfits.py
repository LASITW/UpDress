import uuid
from fastapi import APIRouter, Depends, HTTPException
from sqlalchemy.ext.asyncio import AsyncSession
from sqlalchemy import select
from sqlalchemy.orm import selectinload

from app.core.dependencies import get_db, get_session_id
from app.models.outfit import Outfit
from app.schemas.outfit import OutfitOut
from app.services.similar_items import SimilarItemsService

router = APIRouter(prefix="/outfits", tags=["outfits"])


@router.get("/{outfit_id}", response_model=OutfitOut)
async def get_outfit(
    outfit_id: uuid.UUID,
    db: AsyncSession = Depends(get_db),
    session_id: uuid.UUID = Depends(get_session_id),
):
    result = await db.execute(
        select(Outfit)
        .options(selectinload(Outfit.items))
        .where(Outfit.id == outfit_id)
    )
    outfit = result.scalar_one_or_none()
    if not outfit:
        raise HTTPException(status_code=404, detail="Outfit not found")
    return outfit


@router.get("/{outfit_id}/similar", response_model=list[OutfitOut])
async def get_similar_outfits(
    outfit_id: uuid.UUID,
    limit: int = 6,
    db: AsyncSession = Depends(get_db),
    session_id: uuid.UUID = Depends(get_session_id),
):
    """Return similar outfits via pgvector cosine ANN search."""
    svc = SimilarItemsService(db)
    return await svc.similar_outfits(outfit_id, limit=limit)
