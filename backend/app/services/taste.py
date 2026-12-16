"""
Taste: turns a session's swipes, saves and chosen vibes into a score for every
item in a CatalogIndex.

Three signals, each standardised across the candidates before mixing:
  visual — how close an item's photos are to what was liked, away from passes
  tags   — the learned colour / garment / fit / style weights (PreferenceEngine)
  vibe   — the styles picked up front; leads at first, fades as swipes build up
"""
import uuid
from dataclasses import dataclass, field

import numpy as np
from sqlalchemy import select
from sqlalchemy.ext.asyncio import AsyncSession

from app.models.listing import Listing
from app.models.outfit import Outfit
from app.models.session import Session
from app.models.swipe import Bookmark, Swipe
from app.services.catalog_index import CatalogIndex
from app.services.preference_engine import PreferenceEngine

HISTORY = 300             # most recent swipes considered
HALF_LIFE = 60            # a swipe counts half as much after this many more
VIBE_FADE = 12            # likes after which vibes carry half their weight
SAVE_WEIGHT = 1.5
NEAREST_LIKES = 3

WEIGHTS = {"visual": 1.0, "tags": 0.5, "vibe": 1.2}
DISLIKE_WEIGHT = 0.4
REPEAT_PENALTY = {"brand": 0.35, "type": 0.2}
REPEAT_WINDOW = 12
OTHER_SECTION_PENALTY = 1.5   # unisex items photographed for the section not being shopped

_engine = PreferenceEngine()


@dataclass
class Taste:
    shop_for: str | None = None
    vibes: list[str] = field(default_factory=list)
    tag_weights: dict = field(default_factory=dict)
    liked: np.ndarray = field(default_factory=lambda: np.zeros((0, 512), dtype=np.float32))
    liked_weights: np.ndarray = field(default_factory=lambda: np.zeros(0))
    passed: np.ndarray = field(default_factory=lambda: np.zeros((0, 512), dtype=np.float32))
    passed_weights: np.ndarray = field(default_factory=lambda: np.zeros(0))

    @property
    def is_blank(self) -> bool:
        return not (self.vibes or len(self.liked) or len(self.passed))


async def load_taste(db: AsyncSession, session: Session | None) -> Taste:
    if session is None:
        return Taste()
    swipes = (await db.execute(
        select(Swipe.direction, Swipe.event_type, Outfit.clip_embedding)
        .join(Outfit, Outfit.id == Swipe.outfit_id)
        .where(Swipe.session_id == session.session_id, Outfit.clip_embedding.is_not(None))
        .order_by(Swipe.timestamp.desc())
        .limit(HISTORY)
    )).all()
    saves = (await db.execute(
        select(Listing.clip_embedding)
        .join(Bookmark, Bookmark.listing_id == Listing.id)
        .where(Bookmark.session_id == session.session_id, Listing.clip_embedding.is_not(None))
        .order_by(Bookmark.created_at.desc())
        .limit(HISTORY)
    )).all()

    liked, passed = [], []
    for age, (direction, _event, vector) in enumerate(swipes):
        (liked if direction == "right" else passed).append((vector, 0.5 ** (age / HALF_LIFE)))
    liked += [(row[0], SAVE_WEIGHT * 0.5 ** (age / HALF_LIFE)) for age, row in enumerate(saves)]

    def split(pairs):
        if not pairs:
            return np.zeros((0, 512), dtype=np.float32), np.zeros(0)
        return np.array([p[0] for p in pairs], dtype=np.float32), np.array([p[1] for p in pairs])

    return Taste(
        session.shop_for, list(session.vibes or []), session.preference_vector or {},
        *split(liked), *split(passed),
    )


def _standardise(x: np.ndarray) -> np.ndarray:
    spread = x.std()
    return (x - x.mean()) / spread if spread > 1e-9 else np.zeros_like(x)


def _visual(index: CatalogIndex, rows: np.ndarray, taste: Taste) -> np.ndarray:
    vectors = index.vectors[rows]
    score = np.zeros(len(rows))
    if len(taste.liked):
        sims = vectors @ index.centered(taste.liked).T
        overall = sims @ taste.liked_weights / taste.liked_weights.sum()
        # Closest few likes, so someone into two different styles gets both
        # rather than the blur halfway between them
        k = min(NEAREST_LIKES, sims.shape[1])
        nearest = np.sort(sims, axis=1)[:, -k:].mean(axis=1)
        score += _standardise(overall) + _standardise(nearest)
    if len(taste.passed):
        sims = vectors @ index.centered(taste.passed).T
        overall = sims @ taste.passed_weights / taste.passed_weights.sum()
        score -= DISLIKE_WEIGHT * _standardise(overall)
    return _standardise(score)


def _vibe(index: CatalogIndex, rows: np.ndarray, vibes: list[str]) -> np.ndarray:
    """Share of each item's style that falls in the chosen vibes."""
    return _standardise(np.array([
        sum((index.tags[i].get("aesthetic_blend") or {}).get(v, 0.0) for v in vibes) for i in rows
    ]))


def _tag_score(tags: dict, weights: dict) -> float:
    # Outfits and listings spell the same attributes differently
    if "item_types" in tags:
        return _engine.score_outfit(tags, weights)
    return _engine.score_listing(tags, weights)


def score(index: CatalogIndex, rows: np.ndarray, taste: Taste) -> np.ndarray:
    """Higher is a better match. `rows` are positions in the index."""
    if not len(rows):
        return np.zeros(0)
    total = 0.15 * index.recency[rows]   # breaks ties towards new arrivals
    if len(taste.liked) or len(taste.passed):
        total = total + WEIGHTS["visual"] * _visual(index, rows, taste)
        tags = np.array([_tag_score(index.tags[i], taste.tag_weights) for i in rows])
        total = total + WEIGHTS["tags"] * _standardise(tags)
    if taste.vibes:
        fade = VIBE_FADE / (VIBE_FADE + len(taste.liked))
        total = total + WEIGHTS["vibe"] * fade * _vibe(index, rows, taste.vibes)
    if taste.shop_for in ("men", "women"):
        styled_for = [index.tags[i].get("styled_for") for i in rows]
        total = total - OTHER_SECTION_PENALTY * np.array([s not in (None, taste.shop_for) for s in styled_for])
    return total


def diversify(
    index: CatalogIndex, rows: np.ndarray, scores: np.ndarray, n: int, brand_cap: int | None = None
) -> np.ndarray:
    """
    Best-first order for the first `n`, holding back repeats of a brand or garment.
    With `brand_cap`, no brand gets more than that many, even if fewer than `n` result.
    """
    pool = np.argsort(-scores, kind="stable")[: max(4 * n, 200)]
    rows, left = rows[pool], scores[pool].astype(float).copy()
    brands, types = index.brand[rows], index.type[rows]
    picked: list[int] = []
    for _ in range(min(n, len(rows))):
        best = int(np.argmax(left))
        if left[best] == -np.inf:
            break
        picked.append(best)
        left[best] = -np.inf
        left[brands == brands[best]] -= REPEAT_PENALTY["brand"]
        left[types == types[best]] -= REPEAT_PENALTY["type"]
        if brand_cap and np.count_nonzero(brands[picked] == brands[best]) >= brand_cap:
            left[brands == brands[best]] = -np.inf
        if len(picked) > REPEAT_WINDOW:   # forgive repeats once they're far enough back
            old = picked[-REPEAT_WINDOW - 1]
            left[brands == brands[old]] += REPEAT_PENALTY["brand"]
            left[types == types[old]] += REPEAT_PENALTY["type"]
    return rows[picked]


def rank(index: CatalogIndex, mask: np.ndarray, taste: Taste, page: int, page_size: int) -> list[uuid.UUID]:
    """One page of item IDs. Deterministic, so pages don't overlap."""
    rows = np.flatnonzero(mask)
    if not len(rows):
        return []
    # A fixed-size first stretch keeps page 1 identical whichever page is asked for
    end = page * page_size
    head = diversify(index, rows, score(index, rows, taste), 400 * (1 + (end - 1) // 400))
    return [index.ids[i] for i in head[end - page_size : end]]
