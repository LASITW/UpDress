import uuid
from datetime import datetime
from typing import Any

from pydantic import BaseModel


class ListingTagSet(BaseModel):
    color_primary: str | None = None
    color_secondary: list[str] = []
    pattern: str | None = None
    type: str | None = None
    fit: str | None = None
    length: str | None = None
    structure: str | None = None
    aesthetic: list[str] = []
    brand_tier: str | None = None
    confidence: float = 0.0
    tag_version: int = 1
    classified_at: datetime | None = None


class ListingOut(BaseModel):
    id: uuid.UUID
    source: str
    url: str
    title: str
    price: float | None
    currency: str
    brand: str | None
    category: str | None
    condition: str | None
    images: list[str]
    tags: dict[str, Any]
    available: bool
    listed_at: datetime | None

    model_config = {"from_attributes": True}


class ListingFilterParams(BaseModel):
    aesthetic: list[str] | None = None
    type: str | None = None
    color: str | None = None
    brand_tier: str | None = None
    brand: str | None = None
    price_min: float | None = None
    price_max: float | None = None
    condition: str | None = None
    page: int = 1
    page_size: int = 40
