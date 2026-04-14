"""Seed the database with sample outfits and brands for development."""

import asyncio
import json
import os
import sys
import uuid

# Ensure /app is on the path when running from /app/scripts/
sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.abspath(__file__))))

from sqlalchemy import text
from sqlalchemy.ext.asyncio import AsyncSession, create_async_engine, async_sessionmaker

from app.core.config import settings

engine = create_async_engine(settings.DATABASE_URL, echo=False)
Session = async_sessionmaker(engine, class_=AsyncSession, expire_on_commit=False)

SAMPLE_OUTFITS = [
    {
        "image_url": "https://images.unsplash.com/photo-1552374196-1ab2a1c593e8?w=800",
        "source_url": "https://example.com/outfit/1",
        "source_type": "editorial",
        "tags": {"aesthetic_primary": "streetwear", "aesthetic_secondary": [], "aesthetic_blend": {"streetwear": 0.9}, "color_palette": ["black", "white"], "fits": ["relaxed"], "item_types": ["hoodie", "cargo_pants"], "brand_tier_dominant": "streetwear", "image_quality_score": 0.8},
        "completeness_score": 0.85,
        "trending_score": 0.7,
    },
    {
        "image_url": "https://images.unsplash.com/photo-1507003211169-0a1dd7228f2d?w=800",
        "source_url": "https://example.com/outfit/2",
        "source_type": "editorial",
        "tags": {"aesthetic_primary": "minimalist", "aesthetic_secondary": [], "aesthetic_blend": {"minimalist": 0.9}, "color_palette": ["beige", "white"], "fits": ["slim"], "item_types": ["shirt", "trousers"], "brand_tier_dominant": "contemporary", "image_quality_score": 0.9},
        "completeness_score": 0.90,
        "trending_score": 0.5,
    },
    {
        "image_url": "https://images.unsplash.com/photo-1515886657613-9f3515b0c78f?w=800",
        "source_url": "https://example.com/outfit/3",
        "source_type": "editorial",
        "tags": {"aesthetic_primary": "avant-garde", "aesthetic_secondary": [], "aesthetic_blend": {"avant-garde": 0.85}, "color_palette": ["black"], "fits": ["oversized"], "item_types": ["coat", "boots"], "brand_tier_dominant": "luxury", "image_quality_score": 0.85},
        "completeness_score": 0.80,
        "trending_score": 0.9,
    },
    {
        "image_url": "https://images.unsplash.com/photo-1529139574466-a303027c1d8b?w=800",
        "source_url": "https://example.com/outfit/4",
        "source_type": "editorial",
        "tags": {"aesthetic_primary": "workwear", "aesthetic_secondary": [], "aesthetic_blend": {"workwear": 0.85}, "color_palette": ["brown", "navy"], "fits": ["regular"], "item_types": ["jacket", "jeans"], "brand_tier_dominant": "heritage", "image_quality_score": 0.75},
        "completeness_score": 0.75,
        "trending_score": 0.4,
    },
    {
        "image_url": "https://images.unsplash.com/photo-1488161628813-04466f0016e4?w=800",
        "source_url": "https://example.com/outfit/5",
        "source_type": "editorial",
        "tags": {"aesthetic_primary": "preppy", "aesthetic_secondary": [], "aesthetic_blend": {"preppy": 0.9}, "color_palette": ["green", "beige"], "fits": ["regular"], "item_types": ["polo", "chinos"], "brand_tier_dominant": "contemporary", "image_quality_score": 0.7},
        "completeness_score": 0.70,
        "trending_score": 0.3,
    },
    {
        "image_url": "https://images.unsplash.com/photo-1558618666-fcd25c85f82e?w=800",
        "source_url": "https://example.com/outfit/6",
        "source_type": "editorial",
        "tags": {"aesthetic_primary": "streetwear", "aesthetic_secondary": ["techwear"], "aesthetic_blend": {"streetwear": 0.6, "techwear": 0.4}, "color_palette": ["black", "grey"], "fits": ["oversized"], "item_types": ["puffer", "joggers"], "brand_tier_dominant": "streetwear", "image_quality_score": 0.88},
        "completeness_score": 0.88,
        "trending_score": 0.8,
    },
    {
        "image_url": "https://images.unsplash.com/photo-1520367445093-50dc08a59d9d?w=800",
        "source_url": "https://example.com/outfit/7",
        "source_type": "editorial",
        "tags": {"aesthetic_primary": "minimalist", "aesthetic_secondary": [], "aesthetic_blend": {"minimalist": 0.9}, "color_palette": ["black", "white"], "fits": ["slim"], "item_types": ["tee", "trousers"], "brand_tier_dominant": "contemporary", "image_quality_score": 0.82},
        "completeness_score": 0.82,
        "trending_score": 0.6,
    },
    {
        "image_url": "https://images.unsplash.com/photo-1594938298603-c8148c4dae35?w=800",
        "source_url": "https://example.com/outfit/8",
        "source_type": "editorial",
        "tags": {"aesthetic_primary": "vintage", "aesthetic_secondary": [], "aesthetic_blend": {"vintage": 0.85}, "color_palette": ["brown", "orange"], "fits": ["relaxed"], "item_types": ["corduroy", "flannel"], "brand_tier_dominant": "value", "image_quality_score": 0.65},
        "completeness_score": 0.65,
        "trending_score": 0.35,
    },
    {
        "image_url": "https://images.unsplash.com/photo-1617137968427-85924c800a22?w=800",
        "source_url": "https://example.com/outfit/9",
        "source_type": "editorial",
        "tags": {"aesthetic_primary": "streetwear", "aesthetic_secondary": [], "aesthetic_blend": {"streetwear": 0.9}, "color_palette": ["red", "black"], "fits": ["oversized"], "item_types": ["graphic_tee", "shorts"], "brand_tier_dominant": "streetwear", "image_quality_score": 0.78},
        "completeness_score": 0.78,
        "trending_score": 0.72,
    },
    {
        "image_url": "https://images.unsplash.com/photo-1490114538077-0a7f8cb49891?w=800",
        "source_url": "https://example.com/outfit/10",
        "source_type": "editorial",
        "tags": {"aesthetic_primary": "minimalist", "aesthetic_secondary": [], "aesthetic_blend": {"minimalist": 0.8}, "color_palette": ["grey", "white"], "fits": ["slim"], "item_types": ["knitwear", "trousers"], "brand_tier_dominant": "contemporary", "image_quality_score": 0.91},
        "completeness_score": 0.91,
        "trending_score": 0.55,
    },
    {
        "image_url": "https://images.unsplash.com/photo-1550614000-4895a10e1bfd?w=800",
        "source_url": "https://example.com/outfit/11",
        "source_type": "editorial",
        "tags": {"aesthetic_primary": "luxury-casual", "aesthetic_secondary": [], "aesthetic_blend": {"luxury-casual": 0.85}, "color_palette": ["navy", "gold"], "fits": ["tailored"], "item_types": ["blazer", "trousers"], "brand_tier_dominant": "luxury", "image_quality_score": 0.95},
        "completeness_score": 0.95,
        "trending_score": 0.65,
    },
    {
        "image_url": "https://images.unsplash.com/photo-1576566588028-4147f3842f27?w=800",
        "source_url": "https://example.com/outfit/12",
        "source_type": "editorial",
        "tags": {"aesthetic_primary": "vintage", "aesthetic_secondary": [], "aesthetic_blend": {"vintage": 0.7}, "color_palette": ["black", "red"], "fits": ["relaxed"], "item_types": ["flannel", "ripped_jeans"], "brand_tier_dominant": "value", "image_quality_score": 0.68},
        "completeness_score": 0.68,
        "trending_score": 0.45,
    },
    {
        "image_url": "https://images.unsplash.com/photo-1591047139829-d91aecb6caea?w=800",
        "source_url": "https://example.com/outfit/13",
        "source_type": "editorial",
        "tags": {"aesthetic_primary": "old-money", "aesthetic_secondary": [], "aesthetic_blend": {"old-money": 0.85}, "color_palette": ["beige", "brown"], "fits": ["regular"], "item_types": ["trench_coat", "loafers"], "brand_tier_dominant": "heritage", "image_quality_score": 0.87},
        "completeness_score": 0.87,
        "trending_score": 0.50,
    },
    {
        "image_url": "https://images.unsplash.com/photo-1509631179647-0177331693ae?w=800",
        "source_url": "https://example.com/outfit/14",
        "source_type": "editorial",
        "tags": {"aesthetic_primary": "sport", "aesthetic_secondary": [], "aesthetic_blend": {"sport": 0.85}, "color_palette": ["black", "white"], "fits": ["slim"], "item_types": ["leggings", "sneakers", "crop_top"], "brand_tier_dominant": "streetwear", "image_quality_score": 0.73},
        "completeness_score": 0.73,
        "trending_score": 0.60,
    },
    {
        "image_url": "https://images.unsplash.com/photo-1604176354204-9268737828e4?w=800",
        "source_url": "https://example.com/outfit/15",
        "source_type": "editorial",
        "tags": {"aesthetic_primary": "techwear", "aesthetic_secondary": [], "aesthetic_blend": {"techwear": 0.9}, "color_palette": ["black"], "fits": ["oversized"], "item_types": ["shell_jacket", "cargo_pants", "boots"], "brand_tier_dominant": "streetwear", "image_quality_score": 0.92},
        "completeness_score": 0.92,
        "trending_score": 0.85,
    },
    {
        "image_url": "https://images.unsplash.com/photo-1523398002811-999ca8dec234?w=800",
        "source_url": "https://example.com/outfit/16",
        "source_type": "editorial",
        "tags": {"aesthetic_primary": "streetwear", "aesthetic_secondary": [], "aesthetic_blend": {"streetwear": 0.8}, "color_palette": ["blue", "white"], "fits": ["relaxed"], "item_types": ["denim_jacket", "tee"], "brand_tier_dominant": "contemporary", "image_quality_score": 0.80},
        "completeness_score": 0.80,
        "trending_score": 0.48,
    },
    {
        "image_url": "https://images.unsplash.com/photo-1544957992-20514f595d6f?w=800",
        "source_url": "https://example.com/outfit/17",
        "source_type": "editorial",
        "tags": {"aesthetic_primary": "cottagecore", "aesthetic_secondary": [], "aesthetic_blend": {"cottagecore": 0.8}, "color_palette": ["beige", "brown", "orange"], "fits": ["relaxed"], "item_types": ["linen_shirt", "wide_pants"], "brand_tier_dominant": "contemporary", "image_quality_score": 0.71},
        "completeness_score": 0.71,
        "trending_score": 0.38,
    },
    {
        "image_url": "https://images.unsplash.com/photo-1548624313-0396c75e4b1a?w=800",
        "source_url": "https://example.com/outfit/18",
        "source_type": "editorial",
        "tags": {"aesthetic_primary": "minimalist", "aesthetic_secondary": [], "aesthetic_blend": {"minimalist": 0.85}, "color_palette": ["white", "grey"], "fits": ["slim"], "item_types": ["turtleneck", "trousers"], "brand_tier_dominant": "contemporary", "image_quality_score": 0.89},
        "completeness_score": 0.89,
        "trending_score": 0.52,
    },
    {
        "image_url": "https://images.unsplash.com/photo-1551232864-3f0890e580d9?w=800",
        "source_url": "https://example.com/outfit/19",
        "source_type": "editorial",
        "tags": {"aesthetic_primary": "y2k", "aesthetic_secondary": [], "aesthetic_blend": {"y2k": 0.8}, "color_palette": ["yellow", "brown"], "fits": ["regular"], "item_types": ["track_jacket", "flares"], "brand_tier_dominant": "value", "image_quality_score": 0.66},
        "completeness_score": 0.66,
        "trending_score": 0.42,
    },
    {
        "image_url": "https://images.unsplash.com/photo-1553143820-6bb68bc34679?w=800",
        "source_url": "https://example.com/outfit/20",
        "source_type": "editorial",
        "tags": {"aesthetic_primary": "dark-academia", "aesthetic_secondary": [], "aesthetic_blend": {"dark-academia": 0.9}, "color_palette": ["brown", "black", "beige"], "fits": ["tailored"], "item_types": ["blazer", "turtleneck", "trousers"], "brand_tier_dominant": "heritage", "image_quality_score": 0.86},
        "completeness_score": 0.86,
        "trending_score": 0.58,
    },
]

SAMPLE_LISTINGS = [
    {
        "source": "grailed", "source_id": "grailed-001",
        "url": "https://grailed.com/listings/grailed-001",
        "title": "Nike Air Force 1 '07 White",
        "price": 120.0, "currency": "USD",
        "brand": "Nike", "category": "footwear", "condition": "new",
        "images": ["https://images.unsplash.com/photo-1542291026-7eec264c27ff?w=600"],
        "tags": {"aesthetic": ["streetwear", "sport"], "color_primary": "white", "brand_tier": "sportswear", "type": "sneaker", "fit": "regular"},
    },
    {
        "source": "grailed", "source_id": "grailed-002",
        "url": "https://grailed.com/listings/grailed-002",
        "title": "Acne Studios Face Logo Tee",
        "price": 180.0, "currency": "USD",
        "brand": "Acne Studios", "category": "tops", "condition": "like_new",
        "images": ["https://images.unsplash.com/photo-1521572163474-6864f9cf17ab?w=600"],
        "tags": {"aesthetic": ["minimalist"], "color_primary": "white", "brand_tier": "luxury", "type": "tee", "fit": "slim"},
    },
    {
        "source": "depop", "source_id": "depop-001",
        "url": "https://depop.com/listings/depop-001",
        "title": "Stüssy World Tour Hoodie Black",
        "price": 95.0, "currency": "USD",
        "brand": "Stüssy", "category": "tops", "condition": "good",
        "images": ["https://images.unsplash.com/photo-1556821840-3a63f15732ce?w=600"],
        "tags": {"aesthetic": ["streetwear"], "color_primary": "black", "brand_tier": "streetwear", "type": "hoodie", "fit": "oversized"},
    },
    {
        "source": "depop", "source_id": "depop-002",
        "url": "https://depop.com/listings/depop-002",
        "title": "Carhartt WIP Michigan Jacket Brown",
        "price": 145.0, "currency": "USD",
        "brand": "Carhartt WIP", "category": "outerwear", "condition": "good",
        "images": ["https://images.unsplash.com/photo-1544923408-75c5cef46f14?w=600"],
        "tags": {"aesthetic": ["workwear", "streetwear"], "color_primary": "brown", "brand_tier": "streetwear", "type": "jacket", "fit": "regular"},
    },
    {
        "source": "grailed", "source_id": "grailed-003",
        "url": "https://grailed.com/listings/grailed-003",
        "title": "Rick Owens DRKSHDW Drawstring Pants",
        "price": 420.0, "currency": "USD",
        "brand": "Rick Owens", "category": "bottoms", "condition": "like_new",
        "images": ["https://images.unsplash.com/photo-1473966968600-fa801b869a1a?w=600"],
        "tags": {"aesthetic": ["avant-garde", "dark-academia"], "color_primary": "black", "brand_tier": "luxury", "type": "trousers", "fit": "relaxed"},
    },
    {
        "source": "grailed", "source_id": "grailed-004",
        "url": "https://grailed.com/listings/grailed-004",
        "title": "Our Legacy Borrowed Jacket Olive",
        "price": 310.0, "currency": "USD",
        "brand": "Our Legacy", "category": "outerwear", "condition": "good",
        "images": ["https://images.unsplash.com/photo-1591047139829-d91aecb6caea?w=600"],
        "tags": {"aesthetic": ["minimalist", "old-money"], "color_primary": "olive", "brand_tier": "contemporary", "type": "jacket", "fit": "relaxed"},
    },
    {
        "source": "depop", "source_id": "depop-003",
        "url": "https://depop.com/listings/depop-003",
        "title": "Levi's 501 Original Jeans Light Wash",
        "price": 65.0, "currency": "USD",
        "brand": "Levi's", "category": "bottoms", "condition": "good",
        "images": ["https://images.unsplash.com/photo-1542272604-787c3835535d?w=600"],
        "tags": {"aesthetic": ["vintage", "workwear"], "color_primary": "blue", "brand_tier": "streetwear", "type": "jeans", "fit": "regular"},
    },
    {
        "source": "grailed", "source_id": "grailed-005",
        "url": "https://grailed.com/listings/grailed-005",
        "title": "Uniqlo U Oversized Crew Neck Sweater",
        "price": 45.0, "currency": "USD",
        "brand": "Uniqlo", "category": "tops", "condition": "new",
        "images": ["https://images.unsplash.com/photo-1434389677669-e08b4cac3105?w=600"],
        "tags": {"aesthetic": ["minimalist"], "color_primary": "grey", "brand_tier": "contemporary", "type": "knitwear", "fit": "oversized"},
    },
    {
        "source": "depop", "source_id": "depop-004",
        "url": "https://depop.com/listings/depop-004",
        "title": "Maison Margiela Tabi Split Toe Derby",
        "price": 680.0, "currency": "USD",
        "brand": "Maison Margiela", "category": "footwear", "condition": "like_new",
        "images": ["https://images.unsplash.com/photo-1543163521-1bf539c55dd2?w=600"],
        "tags": {"aesthetic": ["avant-garde"], "color_primary": "black", "brand_tier": "luxury", "type": "shoes", "fit": "regular"},
    },
    {
        "source": "grailed", "source_id": "grailed-006",
        "url": "https://grailed.com/listings/grailed-006",
        "title": "Barbour Beaufort Wax Jacket Navy",
        "price": 275.0, "currency": "USD",
        "brand": "Barbour", "category": "outerwear", "condition": "good",
        "images": ["https://images.unsplash.com/photo-1539109136881-3be0616acf4b?w=600"],
        "tags": {"aesthetic": ["old-money", "workwear"], "color_primary": "navy", "brand_tier": "contemporary", "type": "jacket", "fit": "regular"},
    },
    {
        "source": "depop", "source_id": "depop-005",
        "url": "https://depop.com/listings/depop-005",
        "title": "ACRONYM J1A-GT Gore-Tex Jacket",
        "price": 1200.0, "currency": "USD",
        "brand": "ACRONYM", "category": "outerwear", "condition": "like_new",
        "images": ["https://images.unsplash.com/photo-1604176354204-9268737828e4?w=600"],
        "tags": {"aesthetic": ["techwear"], "color_primary": "black", "brand_tier": "luxury", "type": "jacket", "fit": "regular"},
    },
    {
        "source": "grailed", "source_id": "grailed-007",
        "url": "https://grailed.com/listings/grailed-007",
        "title": "Stüssy 8 Ball Pigment Dyed Tee",
        "price": 75.0, "currency": "USD",
        "brand": "Stüssy", "category": "tops", "condition": "new",
        "images": ["https://images.unsplash.com/photo-1503342217505-b0a15ec3261c?w=600"],
        "tags": {"aesthetic": ["streetwear", "y2k"], "color_primary": "purple", "brand_tier": "streetwear", "type": "tee", "fit": "relaxed"},
    },
]

SAMPLE_BRANDS = [
    {"name": "Nike", "tier": "streetwear", "aesthetic_tags": ["streetwear", "athleisure"], "price_range": "$$"},
    {"name": "Acne Studios", "tier": "contemporary", "aesthetic_tags": ["minimalist", "scandinavian"], "price_range": "$$$"},
    {"name": "Stüssy", "tier": "streetwear", "aesthetic_tags": ["streetwear", "vintage"], "price_range": "$$"},
    {"name": "Our Legacy", "tier": "contemporary", "aesthetic_tags": ["minimalist", "avant_garde"], "price_range": "$$$"},
    {"name": "Carhartt WIP", "tier": "streetwear", "aesthetic_tags": ["workwear", "streetwear"], "price_range": "$$"},
    {"name": "Rick Owens", "tier": "luxury", "aesthetic_tags": ["avant_garde", "dark"], "price_range": "$$$$"},
    {"name": "ASOS", "tier": "value", "aesthetic_tags": ["contemporary", "trendy"], "price_range": "$"},
    {"name": "Barbour", "tier": "heritage", "aesthetic_tags": ["classic", "workwear"], "price_range": "$$$"},
    {"name": "ACRONYM", "tier": "luxury", "aesthetic_tags": ["techwear"], "price_range": "$$$$"},
    {"name": "Uniqlo", "tier": "value", "aesthetic_tags": ["minimalist", "basics"], "price_range": "$"},
    {"name": "Maison Margiela", "tier": "luxury", "aesthetic_tags": ["avant_garde", "deconstructed"], "price_range": "$$$$"},
    {"name": "Levi's", "tier": "heritage", "aesthetic_tags": ["classic", "vintage", "workwear"], "price_range": "$$"},
]


async def seed():
    async with Session() as db:
        # Clear existing data
        await db.execute(text("DELETE FROM outfit_items"))
        await db.execute(text("DELETE FROM swipes"))
        await db.execute(text("DELETE FROM bookmarks"))
        await db.execute(text("DELETE FROM outfits"))
        await db.execute(text("DELETE FROM listings"))
        await db.execute(text("DELETE FROM brands"))
        print("Cleared existing data.")

        # Insert outfits
        for outfit in SAMPLE_OUTFITS:
            oid = uuid.uuid4()
            await db.execute(
                text("""
                    INSERT INTO outfits (id, image_url, source_url, source_type, tags, completeness_score, trending_score)
                    VALUES (:id, :image_url, :source_url, :source_type, CAST(:tags AS jsonb), :completeness_score, :trending_score)
                """),
                {
                    "id": oid,
                    "image_url": outfit["image_url"],
                    "source_url": outfit["source_url"],
                    "source_type": outfit["source_type"],
                    "tags": json.dumps(outfit["tags"]),
                    "completeness_score": outfit["completeness_score"],
                    "trending_score": outfit["trending_score"],
                },
            )

        # Insert brands
        for brand in SAMPLE_BRANDS:
            bid = uuid.uuid4()
            await db.execute(
                text("""
                    INSERT INTO brands (id, name, tier, aesthetic_tags, price_range)
                    VALUES (:id, :name, :tier, :aesthetic_tags, :price_range)
                """),
                {
                    "id": bid,
                    "name": brand["name"],
                    "tier": brand["tier"],
                    "aesthetic_tags": brand["aesthetic_tags"],
                    "price_range": brand["price_range"],
                },
            )

        # Insert listings
        for listing in SAMPLE_LISTINGS:
            lid = uuid.uuid4()
            await db.execute(
                text("""
                    INSERT INTO listings
                        (id, source, source_id, url, title, price, currency,
                         brand, category, condition, images, tags, available, scraped_at)
                    VALUES
                        (:id, :source, :source_id, :url, :title, :price, :currency,
                         :brand, :category, :condition, :images, CAST(:tags AS jsonb),
                         true, NOW())
                """),
                {
                    "id": lid,
                    "source": listing["source"],
                    "source_id": listing["source_id"],
                    "url": listing["url"],
                    "title": listing["title"],
                    "price": listing["price"],
                    "currency": listing["currency"],
                    "brand": listing["brand"],
                    "category": listing["category"],
                    "condition": listing["condition"],
                    "images": listing["images"],
                    "tags": json.dumps(listing["tags"]),
                },
            )

        await db.commit()
        print(f"Seeded {len(SAMPLE_OUTFITS)} outfits, {len(SAMPLE_LISTINGS)} listings, and {len(SAMPLE_BRANDS)} brands.")


if __name__ == "__main__":
    asyncio.run(seed())
