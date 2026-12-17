"""
Catalogue refresh: loads current products from brand stores and partner feeds
into listings and their outfit photos into the swipe deck, then tags every item
by how it looks. CATALOG_SOURCES picks which of the two are used.

Each store is committed as it finishes, so items appear progressively. Safe to
re-run: rows are upserted, and only products not seen before are downloaded.

Run by hand:  python -m app.services.catalog

Online, the scheduled job (app/jobs.py) runs this in short turns: each turn takes
the sources not yet refreshed today and stops before its time limit, and the next
turn carries on.
"""
import asyncio
import logging
import time
import uuid
from datetime import datetime, timedelta, timezone
from io import BytesIO

import httpx
import numpy as np
from PIL import Image
from sqlalchemy import bindparam, cast, func, or_, select, text, update
from sqlalchemy.dialects.postgresql import JSONB, insert
from sqlalchemy.ext.asyncio import AsyncSession

from app.core.config import settings
from app.db.base import AsyncSessionLocal
from app.ml import local_clip
from app.models.brand import ScrapeJob
from app.models.listing import Listing
from app.models.outfit import Outfit, OutfitItem
from app.models.submission import HiddenBrand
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
from app.scrapers.product_feed import fetch_feed, load_feeds
from app.services.catalog_index import compact, unpack

logger = logging.getLogger(__name__)

PHOTOS_PER_ITEM = 4          # enough to find the outfit shot
MIN_OUTFIT_SCORE = 1.0
STALE_AFTER = timedelta(days=7)
BATCH = 50                   # products saved at a time; about a minute's work if all are new
REFRESH_AFTER = timedelta(hours=20)   # a source refreshed more recently isn't due yet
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
            image.thumbnail((512, 512))   # feeds can serve full-size originals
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
    hidden = {name.lower() for name in await db.scalars(select(HiddenBrand.name))}
    raws = [r for r in raws if (r.brand or "").lower() not in hidden]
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
    styles = {s.slug: s.aesthetics for s in STORES} | {f.source: f.aesthetics for f in load_feeds()}
    rows = (await db.execute(
        select(Listing.id, Listing.source, Listing.tags, Listing.gender, compact(Listing.clip_embedding).label("vector"))
        .where(Listing.available.is_(True), Listing.clip_embedding.is_not(None))
    )).all()
    if len(rows) < 50:
        return   # too few items to standardise against
    priors = np.zeros((len(rows), len(local_clip.AESTHETICS)), dtype=np.float32)
    for i, row in enumerate(rows):
        for rank, name in enumerate(styles.get(row.source, ())):
            priors[i, local_clip.AESTHETICS.index(name)] = BRAND_PRIOR[min(rank, 1)]
    vectors = [unpack(r.vector) for r in rows]
    blends = local_clip.aesthetic_blends(np.array(vectors), priors)

    listing_updates, outfit_updates = [], []
    for row, vector, blend in zip(rows, vectors, blends):
        order = np.argsort(-blend)[:3]
        top = {local_clip.AESTHETICS[j]: round(float(blend[j]), 3) for j in order}
        # The lead style always counts; others only when they are a real presence
        names = [n for k, (n, p) in enumerate(top.items()) if k == 0 or p >= 0.2]
        new_tags = {**row.tags, "aesthetic": names, "aesthetic_blend": top, "styled_for": None}
        if row.gender == "unisex":
            new_tags["styled_for"] = local_clip.lookbook_section(vector)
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
            (Listing.source.in_([s.slug for s in STORES]) | Listing.source.like("feed:%")) & (Listing.scraped_at < now - STALE_AFTER),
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


def _sources() -> list[tuple[str, str, object]]:
    """(id, name, function returning its products) for everything this install imports."""
    wanted = {s.strip() for s in settings.CATALOG_SOURCES.split(",")}
    feeds = [(f.source, f.slug, lambda f=f: fetch_feed(f)) for f in (load_feeds() if "feeds" in wanted else ())]
    stores = [
        (s.slug, s.brand, lambda s=s: BrandStoreScraper(s).scrape_listings())
        for s in (STORES if "stores" in wanted else ())
    ]
    return feeds + stores


async def _due(db: AsyncSession, now: datetime) -> list[tuple[str, str, object]]:
    """Sources not refreshed lately, least recently tried first, so one that hangs can't block the rest."""
    rows = await db.execute(
        select(ScrapeJob.source, func.max(ScrapeJob.started_at).label("tried"),
               func.max(ScrapeJob.started_at).filter(ScrapeJob.status == "ok").label("worked"))
        .group_by(ScrapeJob.source)
    )
    history = {r.source: r for r in rows}
    due = [s for s in _sources() if s[0] not in history
           or history[s[0]].worked is None or history[s[0]].worked < now - REFRESH_AFTER]
    never = datetime.min.replace(tzinfo=timezone.utc)
    return sorted(due, key=lambda s: history[s[0]].tried if s[0] in history else never)


async def refresh_catalog(only_due: bool = False, seconds: float | None = None) -> tuple[int, int]:
    """
    Returns (products seen, new looks). Raises if nothing could be read.
    `seconds` is how long to keep starting new work; about a minute more may be spent finishing.
    """
    deadline = time.monotonic() + seconds if seconds else float("inf")
    async with AsyncSessionLocal() as lock_db:
        # Held by this transaction, so it's released even if the run is killed
        got_lock = (await lock_db.execute(
            text("SELECT pg_try_advisory_xact_lock(:id)"), {"id": _LOCK_ID}
        )).scalar_one()
        if not got_lock:
            logger.info("Another catalogue refresh is already running")
            return 0, 0
        return await _refresh(only_due, deadline)


async def _save(name: str, raws: list[RawListing], now: datetime, deadline: float) -> tuple[int, bool]:
    """Returns (new looks, whether everything was saved before the deadline)."""
    looks = 0
    for start in range(0, len(raws), BATCH):
        if time.monotonic() > deadline:
            return looks, False
        async with AsyncSessionLocal() as db:
            looks += await _save_store(db, raws[start : start + BATCH], now)
            await db.commit()
    print(f"{name}: {len(raws)} products, {looks} new looks", flush=True)
    return looks, True


async def _finish(job_id: uuid.UUID, status: str, found: int = 0, error: str | None = None) -> None:
    async with AsyncSessionLocal() as db:
        await db.execute(update(ScrapeJob).where(ScrapeJob.id == job_id).values(
            status=status, completed_at=datetime.now(timezone.utc), listings_found=found,
            errors={"error": error} if error else {},
        ))
        await db.commit()


async def _refresh(only_due: bool, deadline: float) -> tuple[int, int]:
    now = datetime.now(timezone.utc)
    async with AsyncSessionLocal() as db:
        sources = await _due(db, now) if only_due else _sources()
    if only_due and not sources:
        return 0, 0
    seen = looks = 0
    # One at a time: Shopify limits requests per visitor across all its stores
    for source, name, fetch in sources:
        if time.monotonic() > deadline:
            break
        job = ScrapeJob(id=uuid.uuid4(), source=source, status="running", started_at=datetime.now(timezone.utc))
        async with AsyncSessionLocal() as db:
            db.add(job)
            await db.commit()
        try:
            raws = await fetch()
            if not raws:
                raise RuntimeError("no products found")
            new, finished = await _save(name, raws, now, deadline)
        except RateLimited:
            logger.warning("Rate limited at %s; stopping here until the next refresh", name)
            await _finish(job.id, "failed", error="rate limited")
            break
        except Exception as e:
            logger.warning("Skipping %s: %r", name, e)
            # The kind of error only: a feed's message could include its private link
            await _finish(job.id, "failed", error=type(e).__name__)
            continue
        await _finish(job.id, "ok" if finished else "partial", len(raws))
        looks += new
        seen += len(raws)
    if not seen:
        raise RuntimeError("No store or feed could be read; catalogue left unchanged")

    async with AsyncSessionLocal() as db:
        await _retire_old_rows(db, now)
        await _retag_aesthetics(db)
        await db.commit()
    return seen, looks


if __name__ == "__main__":
    print("Refreshed %d products, added %d looks" % asyncio.run(refresh_catalog()))
