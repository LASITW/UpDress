"""
Deck Curator: picks what each page shows.

  Discover — swipe cards (get_deck)
  Browse   — the general shop, not personalised (browse)
  For You  — only close matches to this person's likes (for_you, because_you_liked)

Every deck mixes looks that match the session's taste with looks that test it.
Early on it mostly explores, because a swipe on something unfamiliar teaches
more; the balance shifts towards matches as swipes build up.
"""
import uuid
from collections import Counter

import numpy as np
from sqlalchemy import select
from sqlalchemy.ext.asyncio import AsyncSession
from sqlalchemy.orm import selectinload

from app.models.listing import Listing
from app.models.outfit import Outfit, OutfitItem
from app.models.session import Session
from app.models.swipe import Swipe
from app.services import taste as tastes
from app.services.catalog_index import CatalogIndex, listing_index, outfit_index

DECK_SIZE = 20
EXPLORE_START = 0.5      # share of the deck that explores at zero swipes
EXPLORE_FLOOR = 0.2
EXPLORE_SETTLES = 40     # swipes to get from one to the other
FOR_YOU_SIZE = 300       # how deep For You goes before it stops being "for you"
ROWS, ROW_SIZE = 3, 8    # "because you liked" rows
SHORTLIST = 4            # matches are sampled from the best n * SHORTLIST
BRAND_SHARE = 0.2        # most of one deck that can be a single brand
BRAND_GAP = 3            # cards from other brands between two from the same one


def explore_share(total_swipes: int) -> float:
    progress = min(total_swipes / EXPLORE_SETTLES, 1.0)
    return EXPLORE_START + (EXPLORE_FLOOR - EXPLORE_START) * progress


def space_brands(
    index: CatalogIndex, rows: list[int], before: list[str], rng: np.random.Generator
) -> list[int]:
    """
    Shuffle, keeping BRAND_GAP other brands between two looks from the same one.
    `before` is the brands of the cards this deck follows. If there are too few
    brands to manage that, the one shown longest ago goes next.
    """
    waiting: dict[str, list[int]] = {}
    for i in rng.permutation(rows):
        waiting.setdefault(index.brand[i], []).append(int(i))
    shown = list(before)
    ordered: list[int] = []
    while waiting:
        def since(brand: str) -> int:
            return shown[::-1].index(brand) if brand in shown else len(shown) + BRAND_GAP
        # Of the brands far enough back, the one with most left to place, so
        # they don't pile up at the end
        brand = max(waiting, key=lambda b: (min(since(b), BRAND_GAP), len(waiting[b])))
        ordered.append(waiting[brand].pop())
        shown.append(brand)
        if not waiting[brand]:
            del waiting[brand]
    return ordered


def pick_deck(
    index: CatalogIndex,
    mask: np.ndarray,
    taste: tastes.Taste,
    total_swipes: int,
    n: int,
    rng: np.random.Generator,
    before: list[str] | None = None,
) -> list[uuid.UUID]:
    """`before` is the brands of the cards this deck will follow, oldest first."""
    cap = max(1, round(n * BRAND_SHARE))
    rows = np.flatnonzero(mask)
    if not len(rows):
        return []

    n_match = 0 if taste.is_blank else round(n * (1 - explore_share(total_swipes)))
    chosen: list[int] = []
    if n_match:
        scores = tastes.score(index, rows, taste)
        # Gumbel noise samples by score: strong matches usually, not the same ones always
        noisy = scores + 0.3 * rng.gumbel(size=len(rows))
        # Limit each brand here too, or a favourite could fill the whole shortlist
        best, per_brand = [], Counter()
        for i in np.argsort(-scores):
            brand = index.brand[rows[i]]
            if per_brand[brand] < cap * SHORTLIST:
                per_brand[brand] += 1
                best.append(i)
                if len(best) == n_match * SHORTLIST:
                    break
        chosen = list(tastes.diversify(index, rows[best], noisy[best], n_match, brand_cap=cap))

    # Explore by going round the aesthetics in random order, one look from each
    left = rng.permutation(np.setdiff1d(rows, chosen))
    groups: dict[str, list[int]] = {}
    for i in left:
        groups.setdefault(index.aesthetic[i], []).append(i)
    order = [groups[a] for a in rng.permutation(sorted(groups))]
    used = Counter(index.brand[i] for i in chosen)
    over_cap: list[int] = []
    while len(chosen) < n and any(order):
        for group in order:
            while group and len(chosen) < n:
                i = group.pop()
                if used[index.brand[i]] < cap:
                    used[index.brand[i]] += 1
                    chosen.append(i)
                    break
                over_cap.append(i)
    chosen += over_cap[: n - len(chosen)]   # few brands left: better than a short deck

    return [index.ids[i] for i in space_brands(index, chosen, before or [], rng)]


async def in_order(db: AsyncSession, query, model, ids: list[uuid.UUID]) -> list:
    """Fetch rows by ID, keeping the order of `ids`."""
    if not ids:
        return []
    found = {row.id: row for row in (await db.execute(query.where(model.id.in_(ids)))).scalars().all()}
    return [found[i] for i in ids if i in found]


class DeckCurator:
    def __init__(self, db: AsyncSession):
        self.db = db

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

    async def get_deck(
        self, session_id: uuid.UUID, n: int = DECK_SIZE, queued: list[uuid.UUID] | None = None
    ) -> list[Outfit]:
        """`queued` is the cards the client already holds, in order; this deck goes after them."""
        queued = queued or []
        session = await self._get_session(session_id)
        seen = await self._get_seen_outfit_ids(session_id)
        taste = await tastes.load_taste(self.db, session)
        index = await outfit_index(self.db)
        brand_of = dict(zip(index.ids, index.brand))
        before = [brand_of[i] for i in queued if i in brand_of]
        seen |= set(queued)

        mask = index.serves(taste.shop_for) & np.array([i not in seen for i in index.ids], dtype=bool)
        ids = pick_deck(
            index, mask, taste, session.total_swipes if session else 0, n, np.random.default_rng(), before
        )
        return await in_order(self.db, select(Outfit).options(selectinload(Outfit.items)), Outfit, ids)

    async def browse(
        self, session_id: uuid.UUID, page: int, page_size: int, sort: str = "featured", **filters
    ) -> tuple[list[Listing], int]:
        """
        The general shop: same for everyone in a section, whatever they've swiped.
        Returns one page and the total that matched.
        """
        session = await self._get_session(session_id)
        shop_for = session.shop_for if session else None
        index = await listing_index(self.db)
        mask = index.serves(shop_for) & filter_mask(index, **filters)
        if sort == "featured":   # new arrivals, spread across brands and garments
            ids = tastes.rank(index, mask, tastes.Taste(shop_for=shop_for), page, page_size)
        else:
            rows = np.flatnonzero(mask)
            key = {"newest": -index.recency, "price_low": index.price, "price_high": -index.price}[sort]
            rows = rows[np.argsort(key[rows], kind="stable")]
            ids = [index.ids[i] for i in rows[(page - 1) * page_size : page * page_size]]
        return await in_order(self.db, select(Listing), Listing, ids), int(mask.sum())

    async def for_you(
        self, session_id: uuid.UUID, page: int, page_size: int, **filters
    ) -> list[Listing]:
        """
        Only the closest matches to what this person has liked and saved. Empty
        until they have liked something: there is no generic fallback.
        """
        taste = await tastes.load_taste(self.db, await self._get_session(session_id))
        if not len(taste.liked):
            return []
        index = await listing_index(self.db)
        passed = await self._passed_listing_ids(session_id)
        mask = (
            index.serves(taste.shop_for)
            & filter_mask(index, **filters)
            & np.array([i not in passed for i in index.ids], dtype=bool)
        )
        rows = np.flatnonzero(mask)
        best = rows[np.argsort(-tastes.score(index, rows, taste))[:FOR_YOU_SIZE]]
        closest = np.zeros(len(index), dtype=bool)
        closest[best] = True
        ids = tastes.rank(index, closest, taste, page, page_size)
        return await in_order(self.db, select(Listing), Listing, ids)

    async def because_you_liked(self, session_id: uuid.UUID) -> list[tuple[Outfit, list[Listing]]]:
        """The latest liked looks, each with the items that look most like it."""
        session = await self._get_session(session_id)
        liked = (await self.db.execute(
            select(Outfit)
            .options(selectinload(Outfit.items))
            .join(Swipe, Swipe.outfit_id == Outfit.id)
            .where(
                Swipe.session_id == session_id,
                Swipe.direction == "right",
                Outfit.clip_embedding.is_not(None),
                Outfit.available.is_(True),
            )
            .order_by(Swipe.timestamp.desc())
            .limit(40)
        )).scalars().all()
        index = await listing_index(self.db)
        shop_for = session.shop_for if session else None
        mask = index.serves(shop_for)
        passed = await self._passed_listing_ids(session_id)

        picks: list[tuple[Outfit, list[uuid.UUID]]] = []
        used: set[uuid.UUID] = set(passed)
        styles: set[str | None] = set()
        for outfit in liked:
            style = (outfit.tags or {}).get("aesthetic_primary")
            if style in styles or (shop_for in ("men", "women") and outfit.gender != shop_for):
                continue   # one row per style, from the section being shopped
            styles.add(style)
            used |= {item.listing_id for item in outfit.items}
            rows = np.flatnonzero(mask & np.array([i not in used for i in index.ids], dtype=bool))
            vector = index.centered(np.array([outfit.clip_embedding], dtype=np.float32))[0]
            near = tastes.diversify(index, rows, 4 * index.vectors[rows] @ vector, ROW_SIZE)
            ids = [index.ids[i] for i in near]
            used |= set(ids)
            picks.append((outfit, ids))
            if len(picks) == ROWS:
                break
        return [(o, await in_order(self.db, select(Listing), Listing, ids)) for o, ids in picks]

    async def _passed_listing_ids(self, session_id: uuid.UUID) -> set[uuid.UUID]:
        result = await self.db.execute(
            select(OutfitItem.listing_id)
            .join(Swipe, Swipe.outfit_id == OutfitItem.outfit_id)
            .where(Swipe.session_id == session_id, Swipe.direction == "left")
        )
        return {row[0] for row in result.fetchall()}


def filter_mask(
    index: CatalogIndex,
    aesthetic: list[str] | None = None,
    type: str | None = None,
    color: str | None = None,
    brand_tier: str | None = None,
    brand: str | None = None,
    price_min: float | None = None,
    price_max: float | None = None,
    condition: str | None = None,
) -> np.ndarray:
    mask = np.ones(len(index), dtype=bool)

    def where(test) -> np.ndarray:
        return np.array([test(i) for i in range(len(index))], dtype=bool)

    if type:
        mask &= index.type == type
    if condition:
        mask &= index.condition == condition
    if price_min is not None:
        mask &= index.price >= price_min
    if price_max is not None:
        mask &= index.price <= price_max
    if brand:
        mask &= where(lambda i: brand.lower() in index.brand[i].lower())
    if color:
        mask &= where(lambda i: index.tags[i].get("color_primary") == color)
    if brand_tier:
        mask &= where(lambda i: index.tags[i].get("brand_tier") == brand_tier)
    for a in aesthetic or []:
        mask &= where(lambda i: a in (index.tags[i].get("aesthetic") or []))
    return mask
