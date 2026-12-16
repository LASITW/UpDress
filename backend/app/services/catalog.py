"""
Catalogue refresh: loads current brand-store products into listings and their
outfit photos into the swipe deck, then tags every item by how it looks.

Each store is committed as it finishes, so items appear progressively. Safe to
re-run: rows are upserted, and only products not seen before are downloaded.

Run by hand:  python -m app.services.catalog
"""
import asyncio
import logging
import uuid
from datetime import datetime, timedelta, timezone
from io import BytesIO

import httpx
import numpy as np
from PIL import Image
from sqlalchemy import bindparam, cast, func, or_, select, text, update
from sqlalchemy.dialects.postgresql import JSONB, insert
from sqlalchemy.ext.asyncio import AsyncSession

from app.db.base import AsyncSessionLocal
from app.ml import local_clip
from app.models.listing import Listing
from app.models.outfit import Outfit, OutfitItem
from app.scrapers.base import RawListing
from app.scrapers.brand_stores import (
    NOT_A_LOOK,
    STORES,
    BrandStoreScraper,
    RateLimited,
    is_excluded,
    look_fields,
    resized,
)

logger = logging.getLogger(__name__)

PHOTOS_PER_ITEM = 4          # enough to find the outfit shot
MIN_OUTFIT_SCORE = 1.0
STALE_AFTER = timedelta(days=7)
_LOCK_ID = 7_301_945         # arbitrary; stops two refreshes overlapping

BRAND_PRIOR = (1.0, 0.5)     # weight of a brand's first and later aesthetics


# ── Photos ────────────────────────────────────────────────────────────────

async def _download(client: httpx.AsyncClient, limit: asyncio.Semaphore, url: str):
    async with limit:
        try:
            resp = await client.get(resized(url, 256))
            resp.raise_for_status()
            image = Image.open(BytesIO(resp.content))
            if image.mode != "RGB":   # flatten cutouts onto white, not black
                rgba = image.convert("RGBA")
                image = Image.new("RGB", rgba.size, "white")
                image.paste(rgba, mask=rgba.getchannel("A"))
            return image
        except Exception as e:
            logger.debug("Photo failed %s: %r", url, e)
            return None


async def _analyse_photos(raws: list[RawListing]) -> dict[str, dict]:
    """Per source_id: the item's vector and, if it has one, its outfit look."""
    limit = asyncio.Semaphore(16)
    jobs = [(raw, url) for raw in raws for url in raw.images[:PHOTOS_PER_ITEM]]
    async with httpx.AsyncClient(timeout=30.0) as client:
        images = await asyncio.gather(*(_download(client, limit, url) for _, url in jobs))

    loaded = [(raw, url, img) for (raw, url), img in zip(jobs, images) if img is not None]
    if not loaded:
        return {}
    vectors = await asyncio.to_thread(local_clip.embed_images, [img for *_, img in loaded])
    scores = local_clip.outfit_photo_scores(vectors)

    by_item: dict[str, list[int]] = {}
    for i, (raw, _, _) in enumerate(loaded):
        by_item.setdefault(raw.source_id, []).append(i)

    results = {}
    for source_id, rows in by_item.items():
        # Averaging the gallery evens out "on a model" versus "laid flat"
        vector = local_clip.unit(vectors[rows].mean(axis=0))
        result = {"vector": vector, "look": None}
        raw = loaded[rows[0]][0]
        best = max(rows, key=lambda i: scores[i] if loaded[i][2].height > loaded[i][2].width else -np.inf)
        portrait = loaded[best][2].height > loaded[best][2].width
        if raw.category not in NOT_A_LOOK and portrait and scores[best] >= MIN_OUTFIT_SCORE:
            gender = raw.extra["gender"]
            result["look"] = {
                "image_url": loaded[best][1],
                "vector": local_clip.unit(vectors[best] + vector),
                "quality": min(float(scores[best]) / 5, 1.0),
                "gender": local_clip.lookbook_section(vectors[best]) if gender == "unisex" else gender,
            }
        results[source_id] = result
    return results


# ── Database writes ───────────────────────────────────────────────────────

def _relabelled(raw: RawListing) -> dict:
    """What a known look takes from its listing again, in case the store's labels changed."""
    keep = ("color_palette", "fits", "item_types", "price_tier")
    tags = look_fields(raw, 0.0)["tags"]
    values = {"tags": Outfit.tags.op("||")(cast({k: tags[k] for k in keep}, JSONB))}
    if raw.extra["gender"] != "unisex":   # unisex looks stay where their photo put them
        values["gender"] = raw.extra["gender"]
    return values


async def _save_store(db: AsyncSession, raws: list[RawListing], now: datetime) -> int:
    """Upsert one store's products. Returns how many new looks were added."""
    if not raws:
        return 0
    known = {
        row.source_id: row.tags for row in await db.execute(
            select(Listing.source_id, Listing.tags)
            .where(Listing.source == raws[0].source, Listing.clip_embedding.is_not(None))
        )
    }
    photos = await _analyse_photos([r for r in raws if r.source_id not in known])
    looks = 0

    for raw in raws:
        photo = photos.get(raw.source_id)
        if raw.source_id not in known and photo is None:
            continue   # no loadable photo
        tags = raw.extra["tags"]
        if raw.source_id in known:   # keep the aesthetics worked out from its photos
            tags = {**tags, **{k: v for k, v in known[raw.source_id].items() if k.startswith("aesthetic")}}
        fresh = {
            "url": raw.url, "title": raw.title, "price": raw.price, "images": raw.images,
            "tags": tags, "category": raw.category, "gender": raw.extra["gender"],
            "available": True, "scraped_at": now, "listed_at": raw.listed_at,
        }
        if photo:
            fresh["clip_embedding"] = photo["vector"].tolist()
        listing_id = (await db.execute(
            insert(Listing)
            .values(id=uuid.uuid4(), source=raw.source, source_id=raw.source_id,
                    currency=raw.currency, brand=raw.brand, condition=raw.condition, **fresh)
            .on_conflict_do_update(index_elements=["source", "source_id"], set_=fresh)
            .returning(Listing.id)
        )).scalar_one()

        # IDs derive from the listing so repeat runs update rather than duplicate
        outfit_id = uuid.uuid5(listing_id, "look")
        if photo is None:
            # Back in stock: show its look again, unless it never had a usable one
            await db.execute(
                update(Outfit)
                .where(Outfit.id == outfit_id, Outfit.clip_embedding.is_not(None))
                .values(available=True, **_relabelled(raw))
            )
            continue
        look = photo["look"]
        if look is None:
            await db.execute(update(Outfit).where(Outfit.id == outfit_id).values(available=False))
            continue
        fields = {
            **look_fields(raw, look["quality"]),
            "image_url": look["image_url"], "gender": look["gender"],
            "clip_embedding": look["vector"].tolist(), "available": True,
        }
        await db.execute(
            insert(Outfit)
            .values(id=outfit_id, trending_score=0.0, **fields)
            .on_conflict_do_update(index_elements=["id"], set_=fields)
        )
        await db.execute(
            insert(OutfitItem)
            .values(id=uuid.uuid5(listing_id, "look-item"), outfit_id=outfit_id,
                    listing_id=listing_id, confidence=1.0, item_role="primary")
            .on_conflict_do_nothing()
        )
        looks += 1
    return looks


async def _retag_aesthetics(db: AsyncSession) -> None:
    """Score every available item against every aesthetic, relative to the rest."""
    slugs = {s.slug: s for s in STORES}
    rows = (await db.execute(
        select(Listing.id, Listing.source, Listing.tags, Listing.gender, Listing.clip_embedding)
        .where(Listing.available.is_(True), Listing.clip_embedding.is_not(None))
    )).all()
    if len(rows) < 50:
        return   # too few items to standardise against
    priors = np.zeros((len(rows), len(local_clip.AESTHETICS)), dtype=np.float32)
    for i, row in enumerate(rows):
        store = slugs.get(row.source)
        for rank, name in enumerate(store.aesthetics if store else ()):
            priors[i, local_clip.AESTHETICS.index(name)] = BRAND_PRIOR[min(rank, 1)]
    blends = local_clip.aesthetic_blends(np.array([r.clip_embedding for r in rows], dtype=np.float32), priors)

    listing_updates, outfit_updates = [], []
    for row, blend in zip(rows, blends):
        order = np.argsort(-blend)[:3]
        top = {local_clip.AESTHETICS[j]: round(float(blend[j]), 3) for j in order}
        # The lead style always counts; others only when they are a real presence
        names = [n for k, (n, p) in enumerate(top.items()) if k == 0 or p >= 0.2]
        new_tags = {**row.tags, "aesthetic": names, "aesthetic_blend": top, "styled_for": None}
        if row.gender == "unisex":
            new_tags["styled_for"] = local_clip.lookbook_section(np.array(row.clip_embedding))
        listing_updates.append({"row_id": row.id, "new_tags": new_tags})
        outfit_updates.append({
            "row_id": uuid.uuid5(row.id, "look"),
            "patch": {"aesthetic_primary": names[0], "aesthetic_secondary": names[1:], "aesthetic_blend": top},
        })
    conn = await db.connection()
    await conn.execute(
        update(Listing.__table__).where(Listing.__table__.c.id == bindparam("row_id"))
        .values(tags=bindparam("new_tags", type_=Listing.__table__.c.tags.type)), listing_updates,
    )
    t = Outfit.__table__
    await conn.execute(
        update(t).where(t.c.id == bindparam("row_id"))
        .values(tags=t.c.tags.op("||")(bindparam("patch", type_=t.c.tags.type))), outfit_updates,
    )


async def _retire_old_rows(db: AsyncSession, now: datetime) -> None:
    """Hide (never delete) products gone from stores, non-clothing, sample data and photo-less rows."""
    titles = await db.execute(select(Listing.id, Listing.title).where(Listing.available.is_(True)))
    not_clothing = [row.id for row in titles if is_excluded(row.title)]
    await db.execute(
        update(Listing)
        .where(or_(
            Listing.source.in_([s.slug for s in STORES]) & (Listing.scraped_at < now - STALE_AFTER),
            Listing.source_id.regexp_match(r"^(grailed|depop|vinted|nike)-\d{3}$"),
            func.cardinality(Listing.images) == 0,
            Listing.id.in_(not_clothing),
        ))
        .values(available=False)
        .execution_options(synchronize_session=False)
    )
    hidden = (
        select(OutfitItem.outfit_id)
        .join(Listing, Listing.id == OutfitItem.listing_id)
        .where(Listing.available.is_(False))
    )
    await db.execute(
        update(Outfit)
        .where(or_(
            Outfit.source_url.like("https://example.com/%"),
            (Outfit.source_type == "brand_store")
            & (Outfit.id.in_(hidden) | Outfit.clip_embedding.is_(None)),
        ))
        .values(available=False)
        .execution_options(synchronize_session=False)
    )


async def refresh_catalog() -> tuple[int, int]:
    """Returns (products seen, new looks). Raises if no store could be read."""
    async with AsyncSessionLocal() as lock_db:
        got_lock = (await lock_db.execute(
            text("SELECT pg_try_advisory_lock(:id)"), {"id": _LOCK_ID}
        )).scalar_one()
        if not got_lock:
            logger.info("Another catalogue refresh is already running")
            return 0, 0
        try:
            return await _refresh()
        finally:
            await lock_db.execute(text("SELECT pg_advisory_unlock(:id)"), {"id": _LOCK_ID})


async def _refresh() -> tuple[int, int]:
    now = datetime.now(timezone.utc)
    seen = looks = 0
    # One store at a time: Shopify limits requests per visitor across all its stores
    for store in STORES:
        try:
            raws = await BrandStoreScraper(store).scrape_listings()
        except RateLimited:
            logger.warning("Rate limited at %s; stopping here until the next refresh", store.brand)
            break
        except Exception as e:
            logger.warning("Skipping %s: %r", store.brand, e)
            continue
        async with AsyncSessionLocal() as db:
            added = await _save_store(db, raws, now)
            await db.commit()
        seen += len(raws)
        looks += added
        print(f"{store.brand}: {len(raws)} products, {added} new looks", flush=True)
    if not seen:
        raise RuntimeError("No brand store could be read; catalogue left unchanged")

    async with AsyncSessionLocal() as db:
        await _retire_old_rows(db, now)
        await _retag_aesthetics(db)
        await db.commit()
    return seen, looks


if __name__ == "__main__":
    print("Refreshed %d products, added %d looks" % asyncio.run(refresh_catalog()))
