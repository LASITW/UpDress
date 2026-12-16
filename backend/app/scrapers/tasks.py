"""
Celery tasks — scraping and outfit ingestion pipeline.

8-step outfit ingestion:
1. CRAWL        — scraper returns RawOutfit
2. DEDUP        — skip if image already in DB (SHA-256 + phash)
3. QUALITY      — reject low-res or flat-lay images
4. ITEM LINKAGE — match product_urls to listings table
5. CLASSIFY     — CLIP + item aggregation → OutfitTagSet
6. EMBED        — store 512-dim CLIP embedding
7. DB WRITE     — insert outfits + outfit_items
8. INDEX UPDATE — pgvector index refreshes automatically on insert

Celery beat schedules:
- scrape_editorial_sources: every 24h
- refresh_brand_catalog: every 6h
- compute_brand_vectors: every 24h
- update_trending_scores: every 1h
"""
import asyncio
import hashlib
import logging
import re
from datetime import datetime, timezone, timedelta

import httpx
import imagehash
from PIL import Image
from io import BytesIO
from celery import Celery
from celery.schedules import crontab
from sqlalchemy import select, func, update
from sqlalchemy.ext.asyncio import AsyncSession

from app.core.config import settings
from app.db.base import AsyncSessionLocal
from app.models.outfit import Outfit, OutfitItem
from app.models.listing import Listing
from app.models.brand import Brand
from app.models.swipe import Swipe
from app.scrapers.base import RawOutfit, RawListing, listing_dedup_key
from app.ml.outfit_tagger import derive_outfit_tagset

logger = logging.getLogger(__name__)

celery_app = Celery(
    "clothss",
    broker=settings.REDIS_URL,
    backend=settings.REDIS_URL,
)

celery_app.conf.update(
    task_serializer="json",
    result_serializer="json",
    accept_content=["json"],
    timezone="UTC",
    beat_schedule={
        "scrape-editorial-daily": {
            "task": "app.scrapers.tasks.scrape_editorial_sources",
            "schedule": crontab(hour=2, minute=0),
        },
        # Grailed and Depop block automated visits, so scrape_marketplace_listings
        # is no longer scheduled; it can still be queued by hand.
        "refresh-brand-catalog-6h": {
            "task": "app.scrapers.tasks.refresh_brand_catalog",
            "schedule": crontab(minute=0, hour="*/6"),
        },
        "compute-brand-vectors-daily": {
            "task": "app.scrapers.tasks.compute_brand_vectors",
            "schedule": crontab(hour=3, minute=30),
        },
        "update-trending-hourly": {
            "task": "app.scrapers.tasks.update_trending_scores",
            "schedule": crontab(minute=5),
        },
        "retry-low-completeness-nightly": {
            "task": "app.scrapers.tasks.retry_low_completeness_outfits",
            "schedule": crontab(hour=4, minute=0),
        },
    },
)


_BLOCK_PAGE = re.compile(
    r"not authori[sz]ed|access denied|just a moment|verify you are|^www\.", re.I
)


def _run(coro):
    """Run an async coroutine from a sync Celery task."""
    return asyncio.get_event_loop().run_until_complete(coro)


# ─── Step helpers ────────────────────────────────────────────────────────────

async def _image_phash(image_url: str) -> str | None:
    try:
        async with httpx.AsyncClient(timeout=15.0) as client:
            resp = await client.get(image_url)
            resp.raise_for_status()
        img = Image.open(BytesIO(resp.content))
        return str(imagehash.phash(img))
    except Exception:
        return None


async def _check_image_quality(image_url: str, tags: dict) -> bool:
    """Return False if image is too small or is a flat-lay (reject it)."""
    quality_score = tags.get("image_quality_score", 0.0)
    is_flat_lay = tags.get("is_flat_lay", False)
    if quality_score < 0.5:
        return False
    if is_flat_lay:
        return False
    return True


async def _link_items(
    db: AsyncSession, product_urls: list[str]
) -> list[tuple[Listing, float]]:
    """
    Path A: match product URLs directly against listings.url.
    Returns list of (Listing, confidence) tuples.
    """
    if not product_urls:
        return []
    result = await db.execute(
        select(Listing).where(Listing.url.in_(product_urls))
    )
    matched = result.scalars().all()
    return [(listing, 1.0) for listing in matched]


async def _ingest_outfit(db: AsyncSession, raw: RawOutfit) -> Outfit | None:
    """Full 8-step ingestion pipeline for a single RawOutfit."""

    # Step 2: Dedup — skip if image_url already stored
    url_hash = hashlib.sha256(raw.image_url.encode()).hexdigest()
    existing = await db.execute(
        select(Outfit).where(
            func.encode(func.digest(Outfit.image_url, "sha256"), "hex") == url_hash
        )
    )
    if existing.scalar_one_or_none():
        logger.debug(f"Dedup: outfit already exists for {raw.image_url}")
        return None

    # Also check phash
    phash = await _image_phash(raw.image_url)
    if phash:
        phash_existing = await db.execute(
            select(Outfit).where(
                func.jsonb_extract_path_text(Outfit.tags, "phash") == phash
            )
        )
        if phash_existing.scalar_one_or_none():
            logger.debug(f"Dedup (phash): outfit already exists")
            return None

    # Step 4: Item linkage (Path A: URL matching)
    linked_items = await _link_items(db, raw.product_urls)
    item_dicts = [
        {"tags": l.tags, "price": l.price, "brand": l.brand}
        for l, _ in linked_items
    ]

    # Step 5 + 6: Classify + embed
    try:
        tagset, embedding = await derive_outfit_tagset(item_dicts, raw.image_url)
    except Exception as e:
        logger.warning(f"Classification failed for {raw.image_url}: {e}")
        return None

    # Step 3: Quality filter (uses classification output)
    if not await _check_image_quality(raw.image_url, tagset):
        logger.debug(f"Quality filter rejected {raw.image_url}")
        return None

    # Add phash to tags for future dedup
    if phash:
        tagset["phash"] = phash

    # Step 7: DB write
    outfit = Outfit(
        image_url=raw.image_url,
        source_url=raw.source_url,
        source_type=raw.source_type,
        tags=tagset,
        clip_embedding=embedding,
        completeness_score=tagset.get("completeness_score", 0.0),
    )
    db.add(outfit)
    await db.flush()  # get outfit.id before adding items

    for listing, confidence in linked_items:
        db.add(OutfitItem(
            outfit_id=outfit.id,
            listing_id=listing.id,
            confidence=confidence,
            item_role="primary",
        ))

    await db.commit()
    logger.info(f"Ingested outfit {outfit.id} from {raw.source_type} ({raw.source_url})")
    return outfit


async def _ingest_listing(db: AsyncSession, raw: RawListing) -> Listing | None:
    """Ingest a single marketplace listing, skipping duplicates."""
    # Block and bot-check pages parse as "listings" with a heading but no photos
    if not raw.images or _BLOCK_PAGE.search(raw.title):
        logger.warning("Rejected %s listing %s: no product content", raw.source, raw.url)
        return None

    # Dedup check
    existing = await db.execute(
        select(Listing).where(
            Listing.source == raw.source,
            Listing.source_id == raw.source_id,
        )
    )
    if existing.scalar_one_or_none():
        return None

    listing = Listing(
        source=raw.source,
        source_id=raw.source_id,
        url=raw.url,
        title=raw.title,
        description=raw.description,
        price=raw.price,
        currency=raw.currency,
        brand=raw.brand,
        category=raw.category,
        condition=raw.condition,
        images=raw.images,
        seller_id=raw.seller_id,
        listed_at=raw.listed_at,
    )
    db.add(listing)
    await db.commit()
    await db.refresh(listing)

    # Enqueue classification task
    classify_listing_tags.delay(str(listing.id))
    return listing


# ─── Celery Tasks ─────────────────────────────────────────────────────────────

@celery_app.task(name="app.scrapers.tasks.scrape_editorial_sources")
def scrape_editorial_sources():
    """Scrape Tier 1 editorial sources for outfit images."""
    from app.scrapers.editorial.highsnobiety import HighsnobietyScraper
    from app.scrapers.editorial.end_clothing import ENDClothingScraper

    async def _run_scrapers():
        scrapers = [HighsnobietyScraper(), ENDClothingScraper()]
        async with AsyncSessionLocal() as db:
            for scraper in scrapers:
                try:
                    raw_outfits = await scraper.scrape_outfits()
                    for raw in raw_outfits:
                        await _ingest_outfit(db, raw)
                except Exception as e:
                    logger.error(f"Scraper {scraper.source} failed: {e}")

    _run(_run_scrapers())


@celery_app.task(name="app.scrapers.tasks.refresh_brand_catalog")
def refresh_brand_catalog():
    """Load current products and looks from brands' own stores."""
    from app.services.catalog import refresh_catalog

    _run(refresh_catalog())


@celery_app.task(name="app.scrapers.tasks.scrape_marketplace_listings")
def scrape_marketplace_listings():
    """Scrape marketplace listing sources (Grailed, Depop)."""
    from app.scrapers.marketplaces.grailed import GrailedScraper
    from app.scrapers.marketplaces.depop import DepopScraper

    async def _run_scrapers():
        scrapers = [GrailedScraper(), DepopScraper()]
        async with AsyncSessionLocal() as db:
            for scraper in scrapers:
                try:
                    raw_listings = await scraper.scrape_listings()
                    for raw in raw_listings:
                        await _ingest_listing(db, raw)
                except Exception as e:
                    logger.error(f"Scraper {scraper.source} failed: {e}")

    _run(_run_scrapers())


@celery_app.task(name="app.scrapers.tasks.classify_listing_tags")
def classify_listing_tags(listing_id: str):
    """Classify tags for a single listing (runs after ingestion)."""
    import uuid
    from app.ml.classifier_client import ClassifierClient

    async def _classify():
        async with AsyncSessionLocal() as db:
            result = await db.execute(
                select(Listing).where(Listing.id == uuid.UUID(listing_id))
            )
            listing = result.scalar_one_or_none()
            if not listing or not listing.images:
                return

            client = ClassifierClient()
            try:
                image_tags = await client.classify_image(listing.images[0])
                tags = {
                    "aesthetic": list(image_tags.aesthetic_blend.keys())[:3]
                    if image_tags.aesthetic_blend else [],
                    "aesthetic_blend": image_tags.aesthetic_blend,
                    "confidence": image_tags.confidence,
                    "tag_version": 1,
                    "classified_at": datetime.now(timezone.utc).isoformat(),
                }
                listing.tags = {**listing.tags, **tags}
                await db.commit()
            except Exception as e:
                logger.warning(f"Classification failed for listing {listing_id}: {e}")

    _run(_classify())


@celery_app.task(name="app.scrapers.tasks.compute_brand_vectors")
def compute_brand_vectors():
    """
    Nightly: compute mean CLIP embedding for each brand with >= 5 listings.
    Stores result in brands.vector for brand recommendation scoring.
    """
    async def _compute():
        async with AsyncSessionLocal() as db:
            # Get distinct brands with enough listings
            brands_result = await db.execute(
                select(Listing.brand, func.count(Listing.id).label("count"))
                .where(Listing.brand != None, Listing.available == True)
                .group_by(Listing.brand)
                .having(func.count(Listing.id) >= 5)
            )
            brand_rows = brands_result.fetchall()

            from app.ml.classifier_client import ClassifierClient
            client = ClassifierClient()

            for brand_name, count in brand_rows:
                try:
                    # Get embeddings for up to 50 listings for this brand
                    listing_result = await db.execute(
                        select(Listing.images)
                        .where(Listing.brand == brand_name, Listing.available == True)
                        .limit(50)
                    )
                    listings = listing_result.fetchall()

                    embeddings = []
                    for (images,) in listings:
                        if images:
                            emb = await client.get_embedding(images[0])
                            if emb:
                                embeddings.append(emb)

                    if not embeddings:
                        continue

                    # Mean embedding
                    dim = len(embeddings[0])
                    mean_vec = [
                        sum(e[i] for e in embeddings) / len(embeddings)
                        for i in range(dim)
                    ]

                    # Upsert brand record
                    brand_result = await db.execute(
                        select(Brand).where(Brand.name == brand_name)
                    )
                    brand = brand_result.scalar_one_or_none()
                    if brand:
                        brand.vector = mean_vec
                        brand.updated_at = datetime.now(timezone.utc)
                    else:
                        db.add(Brand(name=brand_name, vector=mean_vec))

                    await db.commit()
                    logger.info(f"Brand vector computed for {brand_name} ({len(embeddings)} listings)")

                except Exception as e:
                    logger.warning(f"Failed brand vector for {brand_name}: {e}")

    _run(_compute())


@celery_app.task(name="app.scrapers.tasks.update_trending_scores")
def update_trending_scores():
    """
    Hourly: update trending_score for outfits based on 7-day swipe-right rate.
    Score = right_swipes_7d / max(total_swipes_7d, 1), normalised to [0, 1].
    """
    async def _update():
        async with AsyncSessionLocal() as db:
            cutoff = datetime.now(timezone.utc) - timedelta(days=7)

            # Count right swipes per outfit in last 7 days
            right_counts = await db.execute(
                select(Swipe.outfit_id, func.count(Swipe.id).label("rights"))
                .where(Swipe.timestamp >= cutoff, Swipe.direction == "right")
                .group_by(Swipe.outfit_id)
            )
            right_map = {row[0]: row[1] for row in right_counts.fetchall()}

            total_counts = await db.execute(
                select(Swipe.outfit_id, func.count(Swipe.id).label("total"))
                .where(Swipe.timestamp >= cutoff)
                .group_by(Swipe.outfit_id)
            )
            total_map = {row[0]: row[1] for row in total_counts.fetchall()}

            for outfit_id, rights in right_map.items():
                total = total_map.get(outfit_id, rights)
                score = rights / max(total, 1)
                await db.execute(
                    update(Outfit)
                    .where(Outfit.id == outfit_id)
                    .values(trending_score=score)
                )

            await db.commit()
            logger.info(f"Trending scores updated for {len(right_map)} outfits")

    _run(_update())


@celery_app.task(name="app.scrapers.tasks.retry_low_completeness_outfits")
def retry_low_completeness_outfits():
    """
    Nightly: re-attempt item linkage for outfits with completeness_score < 0.3.
    Tries to match newly-ingested listings to existing outfit product_urls.
    """
    async def _retry():
        async with AsyncSessionLocal() as db:
            result = await db.execute(
                select(Outfit)
                .where(Outfit.completeness_score < 0.3, Outfit.available == True)
                .limit(100)
            )
            outfits = result.scalars().all()

            for outfit in outfits:
                source_url = outfit.source_url or ""
                # Re-run linkage for outfits that stored product_urls in tags
                product_urls = outfit.tags.get("product_urls", [])
                if not product_urls:
                    continue

                new_links = await _link_items(db, product_urls)
                if new_links:
                    # Add newly found items
                    existing_listing_ids = {
                        item.listing_id for item in outfit.items
                    } if hasattr(outfit, "items") else set()

                    added = 0
                    for listing, confidence in new_links:
                        if listing.id not in existing_listing_ids:
                            db.add(OutfitItem(
                                outfit_id=outfit.id,
                                listing_id=listing.id,
                                confidence=confidence,
                                item_role="primary",
                            ))
                            added += 1

                    if added > 0:
                        new_score = min(
                            (len(existing_listing_ids) + added) / 5.0, 1.0
                        )
                        outfit.completeness_score = new_score
                        await db.commit()

    _run(_retry())
