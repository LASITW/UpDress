"""
Brand Recommender — surfaces brands the user hasn't interacted with
but is likely to love based on their preference vector.

brand_score = cosine_similarity(brand.vector, user_aesthetic_embedding)
           + brand_tier preference weight
           + trending bonus
"""
import uuid
import math
from sqlalchemy.ext.asyncio import AsyncSession
from sqlalchemy import select

from app.models.brand import Brand, BrandFollow
from app.models.swipe import Swipe
from app.models.outfit import Outfit
from app.schemas.brand import BrandOut


def _cosine_similarity(a: list[float], b: list[float]) -> float:
    dot = sum(x * y for x, y in zip(a, b))
    mag_a = math.sqrt(sum(x ** 2 for x in a))
    mag_b = math.sqrt(sum(x ** 2 for x in b))
    if mag_a == 0 or mag_b == 0:
        return 0.0
    return dot / (mag_a * mag_b)


async def _get_user_aesthetic_embedding(
    db: AsyncSession, session_id: uuid.UUID
) -> list[float] | None:
    """
    Weighted mean of CLIP embeddings of all right-swiped outfits.
    This is the user's aesthetic embedding in CLIP space.
    """
    result = await db.execute(
        select(Outfit.clip_embedding)
        .join(Swipe, Swipe.outfit_id == Outfit.id)
        .where(
            Swipe.session_id == session_id,
            Swipe.direction == "right",
            Outfit.clip_embedding != None,
        )
    )
    embeddings = [row[0] for row in result.fetchall() if row[0] is not None]
    if not embeddings:
        return None

    dim = len(embeddings[0])
    mean = [sum(e[i] for e in embeddings) / len(embeddings) for i in range(dim)]
    return mean


class BrandRecommender:
    def __init__(self, db: AsyncSession):
        self.db = db

    async def get_new_to_you(
        self, session_id: uuid.UUID, limit: int = 20
    ) -> list[BrandOut]:
        """
        Return brands the user hasn't interacted with, ranked by score.
        """
        # Brands already followed or interacted with
        followed = await self.db.execute(
            select(BrandFollow.brand_name).where(BrandFollow.session_id == session_id)
        )
        followed_names = {row[0] for row in followed.fetchall()}

        # All brands with vectors computed
        all_brands_result = await self.db.execute(
            select(Brand).where(Brand.name.notin_(followed_names))
        )
        all_brands = all_brands_result.scalars().all()

        user_embedding = await _get_user_aesthetic_embedding(self.db, session_id)

        scored: list[tuple[float, Brand]] = []
        for brand in all_brands:
            score = 0.0
            if user_embedding and brand.vector:
                score += _cosine_similarity(user_embedding, brand.vector) * 0.7
            scored.append((score, brand))

        scored.sort(key=lambda x: -x[0])

        return [
            BrandOut(
                id=brand.id,
                name=brand.name,
                tier=brand.tier,
                aesthetic_tags=brand.aesthetic_tags,
                price_range=brand.price_range,
                logo_url=brand.logo_url,
                score=round(score, 4),
                is_followed=False,
            )
            for score, brand in scored[:limit]
        ]
