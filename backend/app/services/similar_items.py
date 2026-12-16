"""
Similar items/outfits via pgvector cosine ANN search.
"""
import uuid
from sqlalchemy.ext.asyncio import AsyncSession
from sqlalchemy import select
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
        result = await self.db.execute(
            select(Outfit.clip_embedding, Outfit.gender).where(Outfit.id == outfit_id)
        )
        row = result.one_or_none()
        if not row or row[0] is None:
            return []

        embedding, gender = row

        similar = await self.db.execute(
            select(Outfit)
            .options(selectinload(Outfit.items))
            .where(
                Outfit.id != outfit_id,
                Outfit.gender == gender,
                Outfit.available == True,
                Outfit.clip_embedding.is_not(None),
            )
            .order_by(Outfit.clip_embedding.cosine_distance(embedding))
            .limit(limit)
        )
        return similar.scalars().all()

    async def similar_listings(
        self,
        listing_id: uuid.UUID,
        limit: int = 6,
        exclude_ids: list[uuid.UUID] | None = None,
    ) -> list[Listing]:
        """
        Find listings visually similar to a given listing using cosine ANN on
        their CLIP embeddings.  Returns an empty list if the source listing has
        no embedding yet (it will be populated by the classify_listing Celery task).
        """
        # Fetch the source embedding
        result = await self.db.execute(
            select(Listing.clip_embedding).where(Listing.id == listing_id)
        )
        row = result.one_or_none()
        if not row or row[0] is None:
            return []

        embedding = row[0]

        exclusions = [listing_id]
        if exclude_ids:
            exclusions.extend(exclude_ids)

        similar = await self.db.execute(
            select(Listing)
            .where(
                Listing.id.notin_(exclusions),
                Listing.available == True,
                Listing.clip_embedding.is_not(None),
            )
            .order_by(Listing.clip_embedding.cosine_distance(embedding))
            .limit(limit)
        )
        return similar.scalars().all()

    async def similar_listings_by_embedding(
        self,
        embedding: list[float],
        limit: int = 6,
        exclude_ids: list[uuid.UUID] | None = None,
    ) -> list[Listing]:
        """
        Find listings visually similar to an arbitrary embedding vector.
        Used in OutfitDetail for unlinked outfit items.
        """
        exclusions = exclude_ids or []

        query = (
            select(Listing)
            .where(
                Listing.available == True,
                Listing.clip_embedding.is_not(None),
            )
            .order_by(Listing.clip_embedding.cosine_distance(embedding))
            .limit(limit)
        )
        if exclusions:
            query = query.where(Listing.id.notin_(exclusions))

        similar = await self.db.execute(query)
        return similar.scalars().all()
