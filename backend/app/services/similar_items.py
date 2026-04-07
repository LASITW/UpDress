"""
Similar items/outfits via pgvector cosine ANN search.
"""
import uuid
from sqlalchemy.ext.asyncio import AsyncSession
from sqlalchemy import select, text
from sqlalchemy.orm import selectinload

from app.models.outfit import Outfit
from app.models.listing import Listing


class SimilarItemsService:
    def __init__(self, db: AsyncSession):
        self.db = db

    async def similar_outfits(
        self, outfit_id: uuid.UUID, limit: int = 6
    ) -> list[Outfit]:
        """Return outfits with nearest CLIP embeddings (cosine similarity)."""
        # Get the source embedding
        result = await self.db.execute(
            select(Outfit.clip_embedding).where(Outfit.id == outfit_id)
        )
        row = result.one_or_none()
        if not row or row[0] is None:
            return []

        embedding = row[0]

        similar = await self.db.execute(
            select(Outfit)
            .options(selectinload(Outfit.items))
            .where(
                Outfit.id != outfit_id,
                Outfit.available == True,
                Outfit.clip_embedding != None,
            )
            .order_by(Outfit.clip_embedding.cosine_distance(embedding))
            .limit(limit)
        )
        return similar.scalars().all()

    async def similar_listings(
        self, image_embedding: list[float], limit: int = 6, exclude_ids: list[uuid.UUID] | None = None
    ) -> list[Listing]:
        """
        Find listings visually similar to a given embedding.
        Used in OutfitDetail "Similar Items" for unlinked items.
        """
        # Listings don't have clip_embedding yet — placeholder for Phase 3
        # when we add embeddings to the listings table
        return []
