"""
Deck Curator — assembles swipe decks and personalised product feeds.

Cold-start (< 10 swipes): maximally diverse deck, 1-2 outfits per aesthetic.
Scored (>= 10 swipes): 80% preference-matched + 20% exploration.
"""
import uuid
import math
import random
from datetime import datetime, timezone, timedelta

from sqlalchemy.ext.asyncio import AsyncSession
from sqlalchemy import select, func, text, Float as SAFloat
from sqlalchemy.orm import selectinload

from app.models.outfit import Outfit
from app.models.swipe import Swipe
from app.models.session import Session
from app.models.listing import Listing
from app.services.preference_engine import PreferenceEngine

DECK_SIZE = 20
EXPLORATION_FRACTION = 0.20
COLD_START_THRESHOLD = 10

AESTHETICS = [
    "streetwear", "minimalist", "preppy", "old-money", "gorpcore",
    "techwear", "y2k", "vintage", "workwear", "cottagecore",
    "dark-academia", "avant-garde", "sport", "luxury-casual",
]


def _recency_bonus(created_at: datetime) -> float:
    """Max +0.20 for outfits created in the last 7 days, decays to 0 at 30 days."""
    days_old = (datetime.now(timezone.utc) - created_at.replace(tzinfo=timezone.utc)).days
    return max(0.0, 0.20 * (1 - days_old / 30))


def _quality_bonus(tags: dict) -> float:
    return tags.get("image_quality_score", 0.0) * 0.10


def _trending_bonus(trending_score: float) -> float:
    return min(trending_score, 1.0) * 0.20


class DeckCurator:
    def __init__(self, db: AsyncSession):
        self.db = db
        self.engine = PreferenceEngine()

    async def _get_seen_outfit_ids(self, session_id: uuid.UUID) -> set[uuid.UUID]:
        result = await self.db.execute(
            select(Swipe.outfit_id).where(Swipe.session_id == session_id)
        )
        return {row[0] for row in result.fetchall()}

    async def _get_session(self, session_id: uuid.UUID) -> Session | None:
        result = await self.db.execute(
            select(Session).where(Session.session_id == session_id)
        )
        return result.scalar_one_or_none()

    async def get_deck(self, session_id: uuid.UUID, n: int = DECK_SIZE) -> list[Outfit]:
        session = await self._get_session(session_id)
        seen_ids = await self._get_seen_outfit_ids(session_id)

        total_swipes = session.total_swipes if session else 0

        if total_swipes < COLD_START_THRESHOLD:
            return await self._cold_start_deck(seen_ids, n)
        return await self._scored_deck(session, seen_ids, n)

    async def _cold_start_deck(self, seen_ids: set[uuid.UUID], n: int) -> list[Outfit]:
        """
        Pick 1-2 outfits per aesthetic, sorted by image_quality_score.
        Maximally diverse to extract preference signal as fast as possible.
        """
        per_aesthetic = max(1, n // len(AESTHETICS))
        selected: list[Outfit] = []

        for aesthetic in AESTHETICS:
            if len(selected) >= n:
                break
            result = await self.db.execute(
                select(Outfit)
                .options(selectinload(Outfit.items))
                .where(
                    Outfit.available == True,
                    Outfit.id.notin_(seen_ids) if seen_ids else True,
                    func.jsonb_extract_path_text(Outfit.tags, "aesthetic_primary") == aesthetic,
                )
                .order_by(
                    func.cast(
                        func.jsonb_extract_path_text(Outfit.tags, "image_quality_score"),
                        SAFloat,
                    ).desc()
                )
                .limit(per_aesthetic)
            )
            selected.extend(result.scalars().all())

        # Fallback: if aesthetic filtering didn't fill the deck, grab top-quality remaining outfits
        if len(selected) < n:
            selected_ids = {o.id for o in selected} | seen_ids
            result = await self.db.execute(
                select(Outfit)
                .options(selectinload(Outfit.items))
                .where(
                    Outfit.available == True,
                    Outfit.id.notin_(selected_ids) if selected_ids else True,
                )
                .order_by(
                    func.cast(
                        func.jsonb_extract_path_text(Outfit.tags, "image_quality_score"),
                        SAFloat,
                    ).desc()
                )
                .limit(n - len(selected))
            )
            selected.extend(result.scalars().all())

        random.shuffle(selected)
        return selected[:n]

    async def _scored_deck(
        self, session: Session, seen_ids: set[uuid.UUID], n: int
    ) -> list[Outfit]:
        """
        80% scored (preference match) + 20% exploration (outside top-3 aesthetics).
        """
        vector = session.preference_vector or {}
        exploit_n = math.ceil(n * (1 - EXPLORATION_FRACTION))
        explore_n = n - exploit_n

        # Top-3 aesthetic preferences for exploitation
        top_aesthetics = sorted(
            vector.get("aesthetic", {}).items(), key=lambda x: -x[1]
        )[:3]
        top_aesthetic_names = [a for a, _ in top_aesthetics if _ > 0]

        # Exploration aesthetics: NOT in user's top-3
        explore_aesthetics = [a for a in AESTHETICS if a not in top_aesthetic_names]

        # Fetch candidate outfits (broader pool for scoring)
        candidate_result = await self.db.execute(
            select(Outfit)
            .options(selectinload(Outfit.items))
            .where(
                Outfit.available == True,
                Outfit.id.notin_(seen_ids) if seen_ids else True,
            )
            .order_by(Outfit.created_at.desc())
            .limit(200)
        )
        candidates = candidate_result.scalars().all()

        # Score all candidates
        scored = []
        for outfit in candidates:
            s = self.engine.score_outfit(outfit.tags, vector)
            s += _recency_bonus(outfit.created_at)
            s += _quality_bonus(outfit.tags)
            s += _trending_bonus(outfit.trending_score)
            scored.append((s, outfit))

        scored.sort(key=lambda x: -x[0])

        # Exploitation: top-scored
        exploit = [o for _, o in scored[:exploit_n]]

        # Exploration: from non-top aesthetics
        explore_pool = [
            o for _, o in scored
            if o.tags.get("aesthetic_primary") in explore_aesthetics
        ]
        random.shuffle(explore_pool)
        explore = explore_pool[:explore_n]

        deck = exploit + explore
        random.shuffle(deck)
        return deck[:n]

    async def get_personalized_feed(
        self,
        session_id: uuid.UUID,
        page: int = 1,
        page_size: int = 40,
    ) -> list[Listing]:
        """Scored paginated listing feed."""
        session = await self._get_session(session_id)
        vector = session.preference_vector if session else {}

        result = await self.db.execute(
            select(Listing)
            .where(Listing.available == True)
            .order_by(Listing.scraped_at.desc())
            .limit(page_size * 5)  # fetch wider pool for scoring
        )
        listings = result.scalars().all()

        scored = [
            (self.engine.score_listing(l.tags, vector), l)
            for l in listings
        ]
        scored.sort(key=lambda x: -x[0])

        start = (page - 1) * page_size
        return [l for _, l in scored[start : start + page_size]]
