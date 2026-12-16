"""
Shared pytest fixtures for the UpDress test suite.

Strategy:
  - Unit tests (preference engine, deck curator, etc.) — no DB needed; plain Python.
  - API integration tests — use FastAPI's TestClient / AsyncClient with mocked
    DB and session dependencies so no real Postgres is required during CI.

Fixtures are async-compatible via pytest-asyncio (asyncio_mode = "auto").
"""
import uuid
from datetime import datetime, timezone
from typing import AsyncGenerator
from unittest.mock import AsyncMock, MagicMock

import pytest
from httpx import ASGITransport, AsyncClient
from sqlalchemy.ext.asyncio import AsyncSession

from app.main import app
from app.core.dependencies import get_db, get_session_id
from app.services import deck_curator
from app.services.catalog_index import build_index
from app.services.taste import Taste


# ---------------------------------------------------------------------------
# Helper builders — create lightweight in-memory model-like objects
# ---------------------------------------------------------------------------

def make_outfit(
    outfit_id: uuid.UUID | None = None,
    tags: dict | None = None,
    clip_embedding: list[float] | None = None,
    available: bool = True,
    trending_score: float = 0.0,
    completeness_score: float = 0.8,
) -> MagicMock:
    """Return a MagicMock that looks like an ORM Outfit instance."""
    obj = MagicMock()
    obj.id = outfit_id or uuid.uuid4()
    obj.image_url = "https://example.com/outfit.jpg"
    obj.source_url = "https://example.com"
    obj.source_type = "editorial"
    obj.tags = tags or {
        "aesthetic_primary": "streetwear",
        "aesthetic_blend": {"streetwear": 0.8, "minimalist": 0.2},
        "color_palette": ["black", "white"],
        "fits": ["oversized"],
        "item_types": ["hoodie", "jeans"],
        "brand_tier_dominant": "streetwear",
        "image_quality_score": 0.85,
    }
    obj.clip_embedding = clip_embedding or [0.1] * 512
    obj.available = available
    obj.trending_score = trending_score
    obj.completeness_score = completeness_score
    obj.created_at = datetime.now(timezone.utc)
    obj.items = []
    return obj


def make_listing(
    listing_id: uuid.UUID | None = None,
    tags: dict | None = None,
    price: float = 120.0,
    brand: str = "TestBrand",
    available: bool = True,
) -> MagicMock:
    """Return a MagicMock that looks like an ORM Listing instance."""
    obj = MagicMock()
    obj.id = listing_id or uuid.uuid4()
    obj.source = "grailed"
    obj.source_id = "test-123"
    obj.url = "https://grailed.com/listings/test-123"
    obj.title = "Test Listing"
    obj.description = None
    obj.price = price
    obj.currency = "USD"
    obj.brand = brand
    obj.category = "tops"
    obj.condition = "good"
    obj.images = ["https://example.com/img.jpg"]
    obj.seller_id = "seller-1"
    obj.tags = tags or {
        "color_primary": "black",
        "aesthetic": ["streetwear"],
        "fit": "oversized",
        "type": "hoodie",
        "brand_tier": "streetwear",
    }
    obj.clip_embedding = None
    obj.available = available
    obj.listed_at = None
    obj.scraped_at = datetime.now(timezone.utc)
    return obj


def make_session(
    session_id: uuid.UUID | None = None,
    preference_vector: dict | None = None,
    total_swipes: int = 0,
) -> MagicMock:
    """Return a MagicMock that looks like an ORM Session instance."""
    obj = MagicMock()
    obj.session_id = session_id or uuid.uuid4()
    obj.preference_vector = preference_vector or {}
    obj.total_swipes = total_swipes
    obj.created_at = datetime.now(timezone.utc)
    obj.last_active = datetime.now(timezone.utc)
    return obj


def make_brand(
    brand_id: uuid.UUID | None = None,
    name: str = "TestBrand",
    tier: str = "streetwear",
    aesthetic_tags: list[str] | None = None,
    vector: list[float] | None = None,
) -> MagicMock:
    obj = MagicMock()
    obj.id = brand_id or uuid.uuid4()
    obj.name = name
    obj.tier = tier
    obj.aesthetic_tags = aesthetic_tags or ["streetwear", "minimalist"]
    obj.price_range = "$$"
    obj.logo_url = None
    obj.vector = vector
    return obj


# ---------------------------------------------------------------------------
# DB mock fixture — returns an AsyncMock of AsyncSession
# ---------------------------------------------------------------------------

@pytest.fixture
def mock_db() -> AsyncMock:
    """AsyncSession mock — override DB queries in individual tests."""
    db = AsyncMock(spec=AsyncSession)
    # execute() returns a mock result; tests override .scalar_one_or_none() etc.
    db.execute = AsyncMock()
    db.commit = AsyncMock()
    db.refresh = AsyncMock()
    db.add = MagicMock()
    return db


class FakeCatalog:
    """Stands in for the in-memory index; tests fill in outfits and listings."""
    def __init__(self):
        self.outfits: list = []
        self.listings: list = []
        self.taste = Taste()


@pytest.fixture(autouse=True)
def catalog(monkeypatch) -> FakeCatalog:
    fake = FakeCatalog()

    def index(items):
        return build_index([{
            "id": i.id, "tags": i.tags, "gender": "unisex", "brand": i.brand if isinstance(getattr(i, "brand", None), str) else (i.tags.get("brands") or ["X"])[0],
            "type": i.tags.get("type"), "aesthetic": i.tags.get("aesthetic_primary"),
            "vector": None, "price": getattr(i, "price", None), "date": None,
            "condition": getattr(i, "condition", None),
        } for i in items])

    async def outfit_index(db):
        return index(fake.outfits)

    async def listing_index(db):
        return index(fake.listings)

    async def load_taste(db, session):
        return fake.taste

    async def in_order(db, query, model, ids):
        found = {i.id: i for i in fake.outfits + fake.listings}
        return [found[i] for i in ids]

    monkeypatch.setattr(deck_curator, "outfit_index", outfit_index)
    monkeypatch.setattr(deck_curator, "listing_index", listing_index)
    monkeypatch.setattr(deck_curator, "in_order", in_order)
    monkeypatch.setattr(deck_curator.tastes, "load_taste", load_taste)
    return fake


@pytest.fixture
def test_session_id() -> uuid.UUID:
    return uuid.uuid4()


# ---------------------------------------------------------------------------
# HTTP test client — overrides DB and session dependencies
# ---------------------------------------------------------------------------

@pytest.fixture
async def client(mock_db: AsyncMock, test_session_id: uuid.UUID) -> AsyncGenerator:
    """
    Async HTTP client wired against the real FastAPI app but with:
    - get_db → mock_db
    - get_session_id → test_session_id (no DB lookup)
    """
    app.dependency_overrides[get_db] = lambda: mock_db
    app.dependency_overrides[get_session_id] = lambda: test_session_id

    async with AsyncClient(
        transport=ASGITransport(app=app),
        base_url="http://testserver",
        headers={"X-Session-ID": str(test_session_id)},
    ) as ac:
        yield ac

    app.dependency_overrides.clear()


# ---------------------------------------------------------------------------
# Preference vector fixtures
# ---------------------------------------------------------------------------

@pytest.fixture
def empty_vector() -> dict:
    return {}


@pytest.fixture
def populated_vector() -> dict:
    return {
        "aesthetic": {"streetwear": 0.70, "minimalist": 0.40, "gorpcore": 0.10},
        "color":     {"black": 0.80, "white": 0.30},
        "fit":       {"oversized": 0.60},
        "type":      {"hoodie": 0.50, "jeans": 0.30},
        "brand_tier": {"streetwear": 0.55, "luxury": -0.20},
        "last_updated": "2026-04-01T12:00:00+00:00",
    }


@pytest.fixture
def outfit_tags_streetwear() -> dict:
    return {
        "aesthetic_primary": "streetwear",
        "aesthetic_blend": {"streetwear": 0.75, "techwear": 0.15, "minimalist": 0.10},
        "color_palette": ["black", "grey"],
        "fits": ["oversized", "relaxed"],
        "item_types": ["hoodie", "cargo-pants"],
        "brand_tier_dominant": "streetwear",
        "image_quality_score": 0.85,
    }


@pytest.fixture
def outfit_tags_minimalist() -> dict:
    return {
        "aesthetic_primary": "minimalist",
        "aesthetic_blend": {"minimalist": 0.80, "old-money": 0.20},
        "color_palette": ["beige", "white", "cream"],
        "fits": ["slim", "tailored"],
        "item_types": ["shirt", "trousers"],
        "brand_tier_dominant": "luxury",
        "image_quality_score": 0.90,
    }
