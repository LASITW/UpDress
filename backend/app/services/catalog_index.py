"""
In-memory index of everything rankable, so a request can score the whole
catalogue with a few matrix products instead of shortlisting in SQL.

About 2 KB per item, 1 KB over the network. Rebuilt when the underlying rows change.
"""
import asyncio
import time
import uuid
from dataclasses import dataclass

import numpy as np
from pgvector.sqlalchemy import HALFVEC
from sqlalchemy import LargeBinary, cast, func, select, text
from sqlalchemy.ext.asyncio import AsyncSession

from app.models.listing import Listing
from app.models.outfit import Outfit

CHECK_EVERY = 60.0   # seconds between staleness checks


@dataclass
class CatalogIndex:
    ids: list[uuid.UUID]
    tags: list[dict]
    gender: np.ndarray      # men | women | unisex
    brand: np.ndarray
    type: np.ndarray
    aesthetic: np.ndarray   # lead aesthetic
    vectors: np.ndarray     # centred and unit length; zeros where there's no photo vector
    price: np.ndarray
    recency: np.ndarray     # 0 (oldest) to 1 (newest)
    condition: np.ndarray
    center: np.ndarray      # catalogue mean, to centre other vectors the same way

    def __len__(self) -> int:
        return len(self.ids)

    def centered(self, vectors: np.ndarray) -> np.ndarray:
        return _unit(vectors - self.center)

    def serves(self, shop_for: str | None) -> np.ndarray:
        """Mask of items to show someone shopping for men, women, or all."""
        if shop_for not in ("men", "women"):
            return np.ones(len(self), dtype=bool)
        return (self.gender == shop_for) | (self.gender == "unisex")


def _unit(x: np.ndarray) -> np.ndarray:
    norm = np.linalg.norm(x, axis=-1, keepdims=True)
    return x / np.where(norm == 0, 1, norm)


def build_index(rows: list[dict]) -> CatalogIndex:
    """Rows need: id, tags, gender, brand, type, aesthetic, vector, price, date, condition."""
    raw = np.zeros((len(rows), 512), dtype=np.float32)
    has_vector = np.zeros(len(rows), dtype=bool)
    for i, row in enumerate(rows):
        if row["vector"] is not None:
            raw[i] = row["vector"]
            has_vector[i] = True
    # CLIP vectors all point roughly the same way; removing the shared part
    # leaves what distinguishes one item from another
    center = raw[has_vector].mean(axis=0) if has_vector.any() else np.zeros(512, dtype=np.float32)
    vectors = np.where(has_vector[:, None], _unit(raw - center), 0)

    recency = np.zeros(len(rows))
    if rows:
        order = np.argsort([r["date"].timestamp() if r["date"] else 0 for r in rows], kind="stable")
        recency[order] = np.linspace(0, 1, len(rows))

    def column(key):
        return np.array([r[key] or "" for r in rows], dtype=object)

    return CatalogIndex(
        ids=[r["id"] for r in rows],
        tags=[r["tags"] or {} for r in rows],
        gender=column("gender"),
        brand=column("brand"),
        type=column("type"),
        aesthetic=column("aesthetic"),
        vectors=vectors,
        price=np.array([np.nan if r["price"] is None else r["price"] for r in rows], dtype=float),
        recency=recency,
        condition=column("condition"),
        center=center,
    )


def compact(column):
    """Fetch vectors as half-precision bytes: a sixth of the size of pgvector's text."""
    return func.halfvec_send(cast(column, HALFVEC(512)), type_=LargeBinary)


def unpack(data: bytes) -> np.ndarray:
    return np.frombuffer(data, dtype=">f2", offset=4).astype(np.float32)   # skip the length header


async def _load_listings(db: AsyncSession) -> CatalogIndex:
    rows = await db.execute(
        select(Listing.id, Listing.tags, Listing.gender, Listing.brand, compact(Listing.clip_embedding).label("vector"),
               Listing.price, Listing.listed_at, Listing.condition)
        .where(Listing.available.is_(True))
    )
    return await asyncio.to_thread(build_index, [
        {"id": r.id, "tags": r.tags, "gender": r.gender, "brand": r.brand,
         "type": (r.tags or {}).get("type"), "aesthetic": ((r.tags or {}).get("aesthetic") or [None])[0],
         "vector": unpack(r.vector) if r.vector else None, "price": r.price, "date": r.listed_at, "condition": r.condition}
        for r in rows
    ])


async def _load_outfits(db: AsyncSession) -> CatalogIndex:
    rows = await db.execute(
        select(Outfit.id, Outfit.tags, Outfit.gender, compact(Outfit.clip_embedding).label("vector"), Outfit.created_at)
        .where(Outfit.available.is_(True))
    )
    return await asyncio.to_thread(build_index, [
        {"id": r.id, "tags": r.tags, "gender": r.gender,
         "brand": ((r.tags or {}).get("brands") or [None])[0],
         "type": ((r.tags or {}).get("item_types") or [None])[0],
         "aesthetic": (r.tags or {}).get("aesthetic_primary"),
         "vector": unpack(r.vector) if r.vector else None, "price": None, "date": r.created_at, "condition": None}
        for r in rows
    ])


class _Cached:
    def __init__(self, load, version_query):
        self._load = load
        self._version_query = version_query
        self._index: CatalogIndex | None = None
        self._version = None
        self._checked = 0.0
        self._lock = asyncio.Lock()

    async def get(self, db: AsyncSession) -> CatalogIndex:
        if self._index is not None and time.monotonic() - self._checked < CHECK_EVERY:
            return self._index
        async with self._lock:
            if self._index is not None and time.monotonic() - self._checked < CHECK_EVERY:
                return self._index
            version = tuple((await db.execute(self._version_query)).one())
            if self._index is None or version != self._version:
                self._index = await self._load(db)
                self._version = version
            self._checked = time.monotonic()
            return self._index


# xmin is the transaction that last wrote a row, so this notices tag edits too
_VERSION = "SELECT count(*), max(xmin::text::bigint) FROM {}"
_listings = _Cached(_load_listings, text(_VERSION.format("listings")))
_outfits = _Cached(_load_outfits, text(_VERSION.format("outfits")))


async def listing_index(db: AsyncSession) -> CatalogIndex:
    return await _listings.get(db)


async def outfit_index(db: AsyncSession) -> CatalogIndex:
    return await _outfits.get(db)
