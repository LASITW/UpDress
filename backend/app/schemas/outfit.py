import uuid
from datetime import datetime
from typing import Any

from pydantic import BaseModel


class OutfitTagSet(BaseModel):
    color_palette: list[str] = []
    patterns: list[str] = []
    item_types: list[str] = []
    fits: list[str] = []
    brand_tiers: list[str] = []
    brand_tier_dominant: str | None = None
    brands: list[str] = []
    aesthetic_primary: str | None = None
    aesthetic_secondary: list[str] = []
    aesthetic_blend: dict[str, float] = {}
    silhouette_overall: str | None = None
    mood: str | None = None
    season: list[str] = []
    color_temperature: str | None = None
    color_contrast: str | None = None
    price_tier: str | None = None
    item_count: int = 0
    completeness_score: float = 0.0
    image_quality_score: float = 0.0
    confidence: float = 0.0
    tag_version: int = 1
    classified_at: datetime | None = None


class OutfitItemOut(BaseModel):
    id: uuid.UUID
    listing_id: uuid.UUID
    confidence: float
    item_role: str


class OutfitOut(BaseModel):
    id: uuid.UUID
    image_url: str
    source_url: str | None
    source_type: str | None
    tags: dict[str, Any]
    completeness_score: float
    trending_score: float
    items: list[OutfitItemOut] = []
    created_at: datetime

    model_config = {"from_attributes": True}
