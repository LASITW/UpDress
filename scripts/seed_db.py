#!/usr/bin/env python3
"""
seed_db.py — populate the database with realistic sample data for local testing.

Inserts:
  - 14 outfits (one per aesthetic, with tags + a mock CLIP embedding)
  - 30 marketplace listings across Grailed, Depop, Vinted, Nike
  - 5 brands with aesthetic tags

Run via:
  docker compose exec backend python /app/scripts/seed_db.py
  OR
  cd backend && PYTHONPATH=. python scripts/seed_db.py
"""

import asyncio
import random
import uuid
from datetime import datetime, timezone, timedelta

# ---------------------------------------------------------------------------
# Bootstrap DB connection without Docker if needed
# ---------------------------------------------------------------------------
import sys
import os

# Allow running from repo root or backend/
sys.path.insert(0, os.path.join(os.path.dirname(__file__), ".."))

from sqlalchemy.ext.asyncio import create_async_engine, async_sessionmaker, AsyncSession
from sqlalchemy import text

try:
    from app.core.config import settings
    DATABASE_URL = settings.DATABASE_URL
except Exception:
    DATABASE_URL = os.getenv(
        "DATABASE_URL",
        "postgresql+asyncpg://clothss:clothss@localhost:5432/clothss",
    )

# ---------------------------------------------------------------------------
# Sample data
# ---------------------------------------------------------------------------

AESTHETICS = [
    "streetwear", "minimalist", "preppy", "old-money", "gorpcore",
    "techwear", "y2k", "vintage", "workwear", "cottagecore",
    "dark-academia", "avant-garde", "sport", "luxury-casual",
]

OUTFIT_IMAGES = [
    "https://images.unsplash.com/photo-1515886657613-9f3515b0c78f?w=800",
    "https://images.unsplash.com/photo-1529139574466-a303027c1d8b?w=800",
    "https://images.unsplash.com/photo-1552374196-1ab2a1c593e8?w=800",
    "https://images.unsplash.com/photo-1490481651871-ab68de25d43d?w=800",
    "https://images.unsplash.com/photo-1558769132-cb1aea458c5e?w=800",
    "https://images.unsplash.com/photo-1469334031218-e382a71b716b?w=800",
    "https://images.unsplash.com/photo-1581044777550-4cfa60707c03?w=800",
    "https://images.unsplash.com/photo-1524504388940-b1c1722653e1?w=800",
    "https://images.unsplash.com/photo-1583846783214-7229a91b20ed?w=800",
    "https://images.unsplash.com/photo-1434389677669-e08b4cac3105?w=800",
    "https://images.unsplash.com/photo-1487222477894-8943e31ef7b2?w=800",
    "https://images.unsplash.com/photo-1539109136881-3be0616acf4b?w=800",
    "https://images.unsplash.com/photo-1485230895905-ec40ba36b9bc?w=800",
    "https://images.unsplash.com/photo-1492707892479-7bc8d5a4ee93?w=800",
]

LISTING_IMAGES = [
    "https://images.unsplash.com/photo-1594938298603-c8148c4dae35?w=600",
    "https://images.unsplash.com/photo-1551028719-00167b16eac5?w=600",
    "https://images.unsplash.com/photo-1542291026-7eec264c27ff?w=600",
    "https://images.unsplash.com/photo-1491553895911-0055eca6402d?w=600",
    "https://images.unsplash.com/photo-1521572163474-6864f9cf17ab?w=600",
    "https://images.unsplash.com/photo-1576995853123-5a10305d93c0?w=600",
    "https://images.unsplash.com/photo-1555689502-c4b22d76c56f?w=600",
]

BRANDS_DATA = [
    {
        "name": "Supreme", "tier": "streetwear",
        "aesthetic_tags": ["streetwear", "y2k"], "price_range": "$$$",
    },
    {
        "name": "Acne Studios", "tier": "designer",
        "aesthetic_tags": ["minimalist", "avant-garde"], "price_range": "$$$",
    },
    {
        "name": "Carhartt WIP", "tier": "contemporary",
        "aesthetic_tags": ["workwear", "streetwear", "gorpcore"], "price_range": "$$",
    },
    {
        "name": "Arc'teryx", "tier": "contemporary",
        "aesthetic_tags": ["gorpcore", "techwear"], "price_range": "$$$",
    },
    {
        "name": "Ralph Lauren", "tier": "contemporary",
        "aesthetic_tags": ["preppy", "old-money", "luxury-casual"], "price_range": "$$",
    },
]

LISTING_TEMPLATES = [
    {"title": "Vintage Levi's 501 Jeans", "brand": "Levi's", "price": 85, "source": "depop",
     "tags": {"type": "jeans", "fit": "straight", "color_primary": "blue", "aesthetic": ["vintage", "streetwear"]}},
    {"title": "Nike Air Force 1 White", "brand": "Nike", "price": 110, "source": "nike",
     "tags": {"type": "sneakers", "color_primary": "white", "aesthetic": ["streetwear", "sport"]}},
    {"title": "Carhartt WIP Chase Hoodie", "brand": "Carhartt WIP", "price": 95, "source": "grailed",
     "tags": {"type": "hoodie", "fit": "oversized", "color_primary": "black", "aesthetic": ["workwear", "streetwear"]}},
    {"title": "Acne Studios Blå Konst Tee", "brand": "Acne Studios", "price": 130, "source": "grailed",
     "tags": {"type": "t-shirt", "fit": "oversized", "color_primary": "white", "aesthetic": ["minimalist"]}},
    {"title": "Arc'teryx Atom LT Hoody", "brand": "Arc'teryx", "price": 260, "source": "grailed",
     "tags": {"type": "jacket", "color_primary": "grey", "aesthetic": ["gorpcore", "techwear"]}},
    {"title": "Polo Ralph Lauren Chino Trousers", "brand": "Ralph Lauren", "price": 75, "source": "depop",
     "tags": {"type": "trousers", "fit": "straight", "color_primary": "beige", "aesthetic": ["preppy", "old-money"]}},
    {"title": "Supreme Box Logo Hoodie FW23", "brand": "Supreme", "price": 420, "source": "grailed",
     "tags": {"type": "hoodie", "fit": "oversized", "color_primary": "red", "aesthetic": ["streetwear"]}},
    {"title": "Vintage Wrangler Denim Jacket", "brand": "Wrangler", "price": 55, "source": "vinted",
     "tags": {"type": "jacket", "color_primary": "blue", "aesthetic": ["vintage", "workwear"]}},
    {"title": "COS Relaxed Wool Coat", "brand": "COS", "price": 200, "source": "depop",
     "tags": {"type": "coat", "fit": "oversized", "color_primary": "camel", "aesthetic": ["minimalist", "old-money"]}},
    {"title": "Salomon XT-6 Trail Sneakers", "brand": "Salomon", "price": 185, "source": "grailed",
     "tags": {"type": "sneakers", "color_primary": "grey", "aesthetic": ["gorpcore", "techwear"]}},
    {"title": "Dickies 874 Work Pant", "brand": "Dickies", "price": 40, "source": "vinted",
     "tags": {"type": "trousers", "fit": "straight", "color_primary": "black", "aesthetic": ["workwear", "streetwear"]}},
    {"title": "Raf Simons x Fred Perry Polo", "brand": "Raf Simons", "price": 180, "source": "grailed",
     "tags": {"type": "polo", "color_primary": "navy", "aesthetic": ["avant-garde", "preppy"]}},
    {"title": "New Balance 990v5 Grey", "brand": "New Balance", "price": 185, "source": "nike",
     "tags": {"type": "sneakers", "color_primary": "grey", "aesthetic": ["old-money", "minimalist"]}},
    {"title": "Stüssy 8 Ball Fleece", "brand": "Stüssy", "price": 145, "source": "grailed",
     "tags": {"type": "fleece", "fit": "oversized", "color_primary": "black", "aesthetic": ["streetwear", "y2k"]}},
    {"title": "Vintage Tommy Hilfiger Windbreaker", "brand": "Tommy Hilfiger", "price": 65, "source": "depop",
     "tags": {"type": "jacket", "color_primary": "red", "aesthetic": ["y2k", "vintage"]}},
    {"title": "Patagonia Better Sweater Fleece", "brand": "Patagonia", "price": 90, "source": "vinted",
     "tags": {"type": "fleece", "color_primary": "green", "aesthetic": ["gorpcore", "cottagecore"]}},
    {"title": "Uniqlo U Wide Fit Jeans", "brand": "Uniqlo", "price": 50, "source": "vinted",
     "tags": {"type": "jeans", "fit": "wide", "color_primary": "blue", "aesthetic": ["minimalist"]}},
    {"title": "Dr. Martens 1460 Black Boots", "brand": "Dr. Martens", "price": 120, "source": "depop",
     "tags": {"type": "boots", "color_primary": "black", "aesthetic": ["dark-academia", "vintage"]}},
    {"title": "Barbour International Wax Jacket", "brand": "Barbour", "price": 180, "source": "grailed",
     "tags": {"type": "jacket", "color_primary": "olive", "aesthetic": ["old-money", "workwear"]}},
    {"title": "Palace Tri-Ferg Logo Tee", "brand": "Palace", "price": 75, "source": "grailed",
     "tags": {"type": "t-shirt", "color_primary": "white", "aesthetic": ["streetwear", "sport"]}},
    {"title": "Thrift Wool Blazer — Vintage", "brand": None, "price": 35, "source": "vinted",
     "tags": {"type": "blazer", "fit": "tailored", "color_primary": "brown", "aesthetic": ["dark-academia", "vintage"]}},
    {"title": "Stone Island Garment-Dyed Hoodie", "brand": "Stone Island", "price": 380, "source": "grailed",
     "tags": {"type": "hoodie", "fit": "regular", "color_primary": "beige", "aesthetic": ["luxury-casual", "streetwear"]}},
    {"title": "Birkenstock Boston Clogs", "brand": "Birkenstock", "price": 100, "source": "depop",
     "tags": {"type": "shoes", "color_primary": "tan", "aesthetic": ["gorpcore", "minimalist"]}},
    {"title": "Lululemon ABC Slim-Fit Trousers", "brand": "Lululemon", "price": 95, "source": "nike",
     "tags": {"type": "trousers", "fit": "slim", "color_primary": "navy", "aesthetic": ["sport", "minimalist"]}},
    {"title": "Ami de Coeur Sweatshirt", "brand": "Ami Paris", "price": 290, "source": "grailed",
     "tags": {"type": "sweatshirt", "color_primary": "black", "aesthetic": ["luxury-casual", "minimalist"]}},
    {"title": "Vans Old Skool Black/White", "brand": "Vans", "price": 65, "source": "depop",
     "tags": {"type": "sneakers", "color_primary": "black", "aesthetic": ["streetwear", "sport"]}},
    {"title": "Engineered Garments Field Shirt", "brand": "Engineered Garments", "price": 200, "source": "grailed",
     "tags": {"type": "shirt", "color_primary": "olive", "aesthetic": ["workwear", "vintage"]}},
    {"title": "Rowing Blazers Varsity Sweater", "brand": "Rowing Blazers", "price": 150, "source": "grailed",
     "tags": {"type": "sweater", "color_primary": "navy", "aesthetic": ["preppy", "old-money"]}},
    {"title": "Jacquemus Le Bob Artichaut Hat", "brand": "Jacquemus", "price": 120, "source": "depop",
     "tags": {"type": "hat", "color_primary": "beige", "aesthetic": ["luxury-casual", "minimalist"]}},
    {"title": "Gramicci G-Short", "brand": "Gramicci", "price": 75, "source": "vinted",
     "tags": {"type": "shorts", "color_primary": "khaki", "aesthetic": ["gorpcore", "vintage"]}},
]


def random_embedding(dim: int = 512) -> list[float]:
    """Generate a random unit-normalised vector (mimics a CLIP embedding)."""
    import math
    raw = [random.gauss(0, 1) for _ in range(dim)]
    magnitude = math.sqrt(sum(x ** 2 for x in raw))
    return [x / magnitude for x in raw]


# ---------------------------------------------------------------------------
# Seeding logic
# ---------------------------------------------------------------------------

async def seed(session: AsyncSession) -> None:
    now = datetime.now(timezone.utc)

    # ── Check if already seeded ──────────────────────────────────────────────
    result = await session.execute(text("SELECT COUNT(*) FROM outfits"))
    count = result.scalar()
    if count and count > 0:
        print(f"⚠ Database already has {count} outfits. Use --force to re-seed.")
        return

    print("Seeding database …\n")

    # ── 1. Brands ────────────────────────────────────────────────────────────
    print("  Inserting brands …")
    for b in BRANDS_DATA:
        emb = random_embedding()
        emb_str = "[" + ",".join(f"{x:.6f}" for x in emb) + "]"
        await session.execute(text("""
            INSERT INTO brands (id, name, tier, aesthetic_tags, price_range, vector, updated_at)
            VALUES (:id, :name, :tier, :tags, :price_range, :vector::vector, :updated_at)
            ON CONFLICT (name) DO NOTHING
        """), {
            "id": str(uuid.uuid4()),
            "name": b["name"],
            "tier": b["tier"],
            "tags": "{" + ",".join(b["aesthetic_tags"]) + "}",
            "price_range": b["price_range"],
            "vector": emb_str,
            "updated_at": now,
        })
    print(f"    ✓ {len(BRANDS_DATA)} brands")

    # ── 2. Listings ──────────────────────────────────────────────────────────
    print("  Inserting listings …")
    listing_ids: list[str] = []
    for i, tmpl in enumerate(LISTING_TEMPLATES):
        lid = str(uuid.uuid4())
        listing_ids.append(lid)
        img = LISTING_IMAGES[i % len(LISTING_IMAGES)]
        scraped_at = now - timedelta(days=random.randint(0, 30))
        await session.execute(text("""
            INSERT INTO listings
              (id, source, source_id, url, title, price, currency, brand,
               category, condition, images, tags, available, scraped_at)
            VALUES
              (:id, :source, :source_id, :url, :title, :price, 'USD', :brand,
               :category, :condition, :images, :tags::jsonb, true, :scraped_at)
            ON CONFLICT DO NOTHING
        """), {
            "id": lid,
            "source": tmpl["source"],
            "source_id": f"seed-{i+1:04d}",
            "url": f"https://{tmpl['source']}.com/listings/seed-{i+1}",
            "title": tmpl["title"],
            "price": tmpl["price"],
            "brand": tmpl.get("brand"),
            "category": tmpl["tags"].get("type"),
            "condition": random.choice(["new", "like_new", "good"]),
            "images": "{" + img + "}",
            "tags": __import__("json").dumps(tmpl["tags"]),
            "scraped_at": scraped_at,
        })
    print(f"    ✓ {len(LISTING_TEMPLATES)} listings")

    # ── 3. Outfits ───────────────────────────────────────────────────────────
    print("  Inserting outfits …")
    outfit_ids: list[str] = []
    for i, aesthetic in enumerate(AESTHETICS):
        oid = str(uuid.uuid4())
        outfit_ids.append(oid)
        img = OUTFIT_IMAGES[i % len(OUTFIT_IMAGES)]
        emb = random_embedding()
        emb_str = "[" + ",".join(f"{x:.6f}" for x in emb) + "]"
        created_at = now - timedelta(days=random.randint(0, 14))

        # Build a plausible tag set for this aesthetic
        colors = {
            "streetwear": ["black", "white", "grey"],
            "minimalist": ["white", "beige", "grey"],
            "preppy": ["navy", "red", "white"],
            "old-money": ["beige", "navy", "cream"],
            "gorpcore": ["green", "orange", "grey"],
            "techwear": ["black", "grey", "olive"],
            "y2k": ["pink", "silver", "blue"],
            "vintage": ["brown", "rust", "cream"],
            "workwear": ["olive", "brown", "khaki"],
            "cottagecore": ["white", "sage", "cream"],
            "dark-academia": ["brown", "black", "burgundy"],
            "avant-garde": ["black", "white", "grey"],
            "sport": ["white", "black", "red"],
            "luxury-casual": ["beige", "navy", "white"],
        }
        palette = colors.get(aesthetic, ["black", "white"])

        blend = {aesthetic: 0.75}
        for other in random.sample([a for a in AESTHETICS if a != aesthetic], 2):
            blend[other] = round(random.uniform(0.05, 0.20), 2)

        tags = {
            "aesthetic_primary": aesthetic,
            "aesthetic_blend": blend,
            "color_palette": palette,
            "fits": ["oversized"],
            "item_types": ["hoodie", "jeans"],
            "brand_tier_dominant": "streetwear",
            "image_quality_score": round(random.uniform(0.70, 0.95), 2),
            "completeness_score": round(random.uniform(0.60, 1.0), 2),
            "mood": "casual",
            "season": ["all-season"],
        }

        await session.execute(text("""
            INSERT INTO outfits
              (id, image_url, source_url, source_type, tags, clip_embedding,
               completeness_score, trending_score, available, created_at)
            VALUES
              (:id, :image_url, :source_url, 'editorial', :tags::jsonb,
               :embedding::vector, :completeness, :trending, true, :created_at)
            ON CONFLICT DO NOTHING
        """), {
            "id": oid,
            "image_url": img,
            "source_url": f"https://example.com/editorial/outfit-{i+1}",
            "tags": __import__("json").dumps(tags),
            "embedding": emb_str,
            "completeness": tags["completeness_score"],
            "trending": round(random.uniform(0.0, 0.8), 3),
            "created_at": created_at,
        })

        # Link 1–2 listings to each outfit
        linked = random.sample(listing_ids, min(2, len(listing_ids)))
        for j, lid in enumerate(linked):
            await session.execute(text("""
                INSERT INTO outfit_items (id, outfit_id, listing_id, confidence, item_role)
                VALUES (:id, :outfit_id, :listing_id, :confidence, :role)
                ON CONFLICT DO NOTHING
            """), {
                "id": str(uuid.uuid4()),
                "outfit_id": oid,
                "listing_id": lid,
                "confidence": round(random.uniform(0.7, 0.99), 2),
                "role": "primary" if j == 0 else "secondary",
            })

    print(f"    ✓ {len(AESTHETICS)} outfits (one per aesthetic)")

    await session.commit()
    print("")
    print("✅ Seed complete!")
    print(f"   {len(BRANDS_DATA)} brands | {len(LISTING_TEMPLATES)} listings | {len(AESTHETICS)} outfits")
    print("")
    print("   Open http://localhost:5173 to start swiping")


# ---------------------------------------------------------------------------
# Entry point
# ---------------------------------------------------------------------------

async def main() -> None:
    engine = create_async_engine(DATABASE_URL, echo=False)
    async_session = async_sessionmaker(engine, expire_on_commit=False)

    async with async_session() as session:
        await seed(session)

    await engine.dispose()


if __name__ == "__main__":
    asyncio.run(main())
