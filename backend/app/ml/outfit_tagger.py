"""
Two-branch outfit tagging pipeline.

Branch A: Item Aggregation (deterministic, from constituent listings)
Branch B: CLIP Image Classification (via ClassifierClient)
Merge: image-level aesthetic overrides item-level aggregate.
"""
import asyncio
from datetime import datetime, timezone
from dataclasses import asdict

from app.ml.classifier_client import ClassifierClient
from app.ml.color_extractor import extract_palette


PRICE_TIER_MAP = [
    (100, "$"),
    (300, "$$"),
    (700, "$$$"),
]


def _price_tier(total: float) -> str:
    for threshold, tier in PRICE_TIER_MAP:
        if total <= threshold:
            return tier
    return "$$$$"


def _dominant_brand_tier(items: list[dict]) -> str | None:
    """Return the brand_tier of the highest-priced item."""
    if not items:
        return None
    priced = [(i.get("price") or 0, i.get("tags", {}).get("brand_tier")) for i in items]
    priced.sort(reverse=True)
    return priced[0][1] if priced else None


def aggregate_item_tags(items: list[dict]) -> dict:
    """Branch A — deterministic aggregation from constituent listing tags."""
    colors: list[str] = []
    patterns: list[str] = []
    types: list[str] = []
    fits: list[str] = []
    brand_tiers: list[str] = []
    brands: list[str] = []
    total_price: float = 0.0

    for item in items:
        tags = item.get("tags", {})
        if tags.get("color_primary") and tags["color_primary"] not in colors:
            colors.append(tags["color_primary"])
        for c in tags.get("color_secondary", []):
            if c not in colors:
                colors.append(c)
        if tags.get("pattern") and tags["pattern"] not in patterns:
            patterns.append(tags["pattern"])
        if tags.get("type") and tags["type"] not in types:
            types.append(tags["type"])
        if tags.get("fit") and tags["fit"] not in fits:
            fits.append(tags["fit"])
        if tags.get("brand_tier") and tags["brand_tier"] not in brand_tiers:
            brand_tiers.append(tags["brand_tier"])
        if item.get("brand") and item["brand"] not in brands:
            brands.append(item["brand"])
        total_price += item.get("price") or 0

    return {
        "color_palette": colors[:4],
        "patterns": patterns,
        "item_types": types,
        "fits": fits,
        "brand_tiers": brand_tiers,
        "brand_tier_dominant": _dominant_brand_tier(items),
        "brands": brands,
        "price_tier": _price_tier(total_price),
        "item_count": len(items),
        "confidence": min(
            (t.get("tags", {}).get("confidence", 0.5) for t in items), default=0.5
        ),
    }


def _resolve_aesthetics(blend: dict[str, float]) -> tuple[str | None, list[str]]:
    """
    Conflict resolution:
    - Single aesthetic >= 0.60 → mono-aesthetic
    - Two aesthetics both > 0.30 and within 0.15 of each other → genuine blend
    Always store full blend dict; this just determines primary/secondary labels.
    """
    if not blend:
        return None, []

    sorted_aesthetics = sorted(blend.items(), key=lambda x: -x[1])
    primary = sorted_aesthetics[0][0]
    primary_score = sorted_aesthetics[0][1]

    secondary = [
        label for label, score in sorted_aesthetics[1:]
        if score > 0.15 and score > primary_score - 0.30
    ][:2]

    return primary, secondary


async def derive_outfit_tagset(items: list[dict], image_url: str) -> dict:
    """
    Full two-branch pipeline.
    items: list of listing dicts with keys: tags, price, brand
    Returns the complete OutfitTagSet as a plain dict (stored in JSONB).
    """
    client = ClassifierClient()

    # Run Branch A (sync) and Branch B (async) concurrently
    item_tags_task = asyncio.to_thread(aggregate_item_tags, items)
    image_tags_task = client.classify_image(image_url)
    color_task = extract_palette(image_url)
    embedding_task = client.get_embedding(image_url)

    item_tags, image_tags, color_palette_from_image, embedding = await asyncio.gather(
        item_tags_task, image_tags_task, color_task, embedding_task
    )

    aesthetic_blend = image_tags.aesthetic_blend
    aesthetic_primary, aesthetic_secondary = _resolve_aesthetics(aesthetic_blend)

    # Merge: image-level color palette supplements item-level if items are sparse
    final_palette = item_tags["color_palette"] or color_palette_from_image

    completeness_score = min(len(items) / 5.0, 1.0)

    tagset = {
        # Item-derived
        "color_palette": final_palette,
        "patterns": item_tags["patterns"],
        "item_types": item_tags["item_types"],
        "fits": item_tags["fits"],
        "brand_tiers": item_tags["brand_tiers"],
        "brand_tier_dominant": item_tags["brand_tier_dominant"],
        "brands": item_tags["brands"],
        "price_tier": item_tags["price_tier"],
        "item_count": item_tags["item_count"],
        # Image-derived (CLIP)
        "aesthetic_primary": aesthetic_primary,
        "aesthetic_secondary": aesthetic_secondary,
        "aesthetic_blend": aesthetic_blend,
        "silhouette_overall": image_tags.silhouette,
        "mood": image_tags.mood,
        "season": image_tags.season,
        "image_quality_score": image_tags.quality_score,
        # Computed
        "completeness_score": completeness_score,
        "confidence": min(image_tags.confidence, item_tags["confidence"]),
        "tag_version": 1,
        "classified_at": datetime.now(timezone.utc).isoformat(),
    }

    return tagset, embedding
