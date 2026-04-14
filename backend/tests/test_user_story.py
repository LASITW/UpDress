"""
User story integration test — verifies that each screen returns seeded data.

Story: A new user opens Clothss for the first time.

  Act 1  Swipe / Discover  →  cold-start deck shows diverse outfit cards
  Act 2  Browse            →  listing catalog returns all seeded items;
                               brand filter narrows results correctly
  Act 3  For You           →  personalised feed returns the seeded listings

Each act seeds a known dataset, hits the real FastAPI route (with a mocked
DB), and asserts that the seeded items appear in the response.
"""

import uuid
from unittest.mock import MagicMock

import pytest

from tests.conftest import make_listing, make_outfit, make_session

# ---------------------------------------------------------------------------
# Test dataset — fixed UUIDs for deterministic assertions
# ---------------------------------------------------------------------------

OUTFIT_STREETWEAR_ID = uuid.UUID("aaaaaaaa-0000-0000-0000-000000000001")
OUTFIT_MINIMALIST_ID = uuid.UUID("aaaaaaaa-0000-0000-0000-000000000002")
OUTFIT_VINTAGE_ID    = uuid.UUID("aaaaaaaa-0000-0000-0000-000000000003")

LISTING_NIKE_ID     = uuid.UUID("bbbbbbbb-0000-0000-0000-000000000001")
LISTING_ACNE_ID     = uuid.UUID("bbbbbbbb-0000-0000-0000-000000000002")
LISTING_STUSSY_ID   = uuid.UUID("bbbbbbbb-0000-0000-0000-000000000003")
LISTING_CARHARTT_ID = uuid.UUID("bbbbbbbb-0000-0000-0000-000000000004")


def _make_seeded_outfit(outfit_id, aesthetic, image_url):
    o = make_outfit(
        outfit_id=outfit_id,
        tags={
            "aesthetic_primary": aesthetic,
            "aesthetic_blend": {aesthetic: 0.85},
            "color_palette": ["black", "white"],
            "fits": ["relaxed"],
            "item_types": ["tee", "jeans"],
            "brand_tier_dominant": "streetwear",
            "image_quality_score": 0.80,
        },
    )
    o.image_url = image_url
    return o


def _make_seeded_listing(listing_id, brand, price, condition, aesthetic):
    listing = make_listing(listing_id=listing_id, brand=brand, price=price)
    listing.condition = condition
    listing.tags = {
        "color_primary": "black",
        "aesthetic": [aesthetic],
        "fit": "regular",
        "type": "top",
        "brand_tier": "streetwear",
    }
    listing.images = [f"https://cdn.example.com/{brand.lower().replace(' ', '-')}.jpg"]
    return listing


# Seeded outfits — one per distinct aesthetic to exercise cold-start diversity
OUTFIT_STREETWEAR = _make_seeded_outfit(
    OUTFIT_STREETWEAR_ID, "streetwear",
    "https://images.unsplash.com/photo-1552374196-1ab2a1c593e8?w=800",
)
OUTFIT_MINIMALIST = _make_seeded_outfit(
    OUTFIT_MINIMALIST_ID, "minimalist",
    "https://images.unsplash.com/photo-1507003211169-0a1dd7228f2d?w=800",
)
OUTFIT_VINTAGE = _make_seeded_outfit(
    OUTFIT_VINTAGE_ID, "vintage",
    "https://images.unsplash.com/photo-1594938298603-c8148c4dae35?w=800",
)

# Seeded listings — four brands across different price points and conditions
LISTING_NIKE     = _make_seeded_listing(LISTING_NIKE_ID,     "Nike",         120.0, "new",      "sport")
LISTING_ACNE     = _make_seeded_listing(LISTING_ACNE_ID,     "Acne Studios", 350.0, "like_new", "minimalist")
LISTING_STUSSY   = _make_seeded_listing(LISTING_STUSSY_ID,   "Stüssy",        85.0, "good",     "streetwear")
LISTING_CARHARTT = _make_seeded_listing(LISTING_CARHARTT_ID, "Carhartt",      95.0, "good",     "workwear")

ALL_OUTFITS  = [OUTFIT_STREETWEAR, OUTFIT_MINIMALIST, OUTFIT_VINTAGE]
ALL_LISTINGS = [LISTING_NIKE, LISTING_ACNE, LISTING_STUSSY, LISTING_CARHARTT]

# Must mirror AESTHETICS order in deck_curator.py exactly
_AESTHETICS = [
    "streetwear", "minimalist", "preppy", "old-money", "gorpcore",
    "techwear", "y2k", "vintage", "workwear", "cottagecore",
    "dark-academia", "avant-garde", "sport", "luxury-casual",
]
_AESTHETIC_OUTFITS = {
    "streetwear": [OUTFIT_STREETWEAR],
    "minimalist": [OUTFIT_MINIMALIST],
    "vintage":    [OUTFIT_VINTAGE],
}


# ---------------------------------------------------------------------------
# Mock result helpers
# ---------------------------------------------------------------------------

def _scalar(value):
    """Mocks a result whose .scalar_one_or_none() returns value."""
    r = MagicMock()
    r.scalar_one_or_none.return_value = value
    return r


def _fetchall(rows):
    """Mocks a result whose .fetchall() returns [(row,), ...] tuples."""
    r = MagicMock()
    r.fetchall.return_value = [(row,) for row in rows]
    return r


def _scalars(items):
    """Mocks a result whose .scalars().all() returns a list."""
    r = MagicMock()
    r.scalars.return_value.all.return_value = list(items)
    return r


def _deck_side_effects(session):
    """
    Build the complete DB execute() side-effect chain for a cold-start
    GET /deck call.  Call order mirrors DeckCurator.get_deck:

      1. _get_session(session_id)           → scalar_one_or_none
      2. _get_seen_outfit_ids(session_id)   → fetchall
      3–16. per-aesthetic query × 14        → scalars().all()
      17. fallback query                     → scalars().all()
    """
    effects = [
        _scalar(session),  # _get_session
        _fetchall([]),     # _get_seen_outfit_ids — fresh user, no swipes yet
    ]
    for aesthetic in _AESTHETICS:
        effects.append(_scalars(_AESTHETIC_OUTFITS.get(aesthetic, [])))
    effects.append(_scalars([]))  # fallback: catch outfits not matched by aesthetic
    return effects


# ---------------------------------------------------------------------------
# Act 1 — Swipe / Discover
# ---------------------------------------------------------------------------

class TestAct1SwipeDiscover:
    """A new user opens the Swipe screen for the first time."""

    async def test_deck_returns_seeded_outfit_cards(self, client, mock_db, test_session_id):
        """
        Cold-start deck must contain all three seeded outfits.
        Each card must carry an image URL and an aesthetic_primary tag.
        """
        session = make_session(session_id=test_session_id, total_swipes=0)
        mock_db.execute.side_effect = _deck_side_effects(session)

        response = await client.get("/deck")

        assert response.status_code == 200
        cards = response.json()
        assert isinstance(cards, list)
        assert len(cards) >= 1, "Deck must not be empty for a new user"

        returned_ids = {c["id"] for c in cards}
        assert str(OUTFIT_STREETWEAR_ID) in returned_ids, "Streetwear outfit missing from deck"
        assert str(OUTFIT_MINIMALIST_ID) in returned_ids, "Minimalist outfit missing from deck"
        assert str(OUTFIT_VINTAGE_ID)    in returned_ids, "Vintage outfit missing from deck"

    async def test_each_card_has_required_display_fields(self, client, mock_db, test_session_id):
        """Every card the frontend renders must have image_url and aesthetic tag."""
        session = make_session(session_id=test_session_id, total_swipes=0)
        mock_db.execute.side_effect = _deck_side_effects(session)

        response = await client.get("/deck")
        assert response.status_code == 200

        for card in response.json():
            assert card.get("image_url"), f"Card {card['id']} is missing image_url"
            assert "tags" in card,        f"Card {card['id']} is missing tags"
            assert card["tags"].get("aesthetic_primary"), \
                f"Card {card['id']} has no aesthetic_primary tag"


# ---------------------------------------------------------------------------
# Act 2 — Browse
# ---------------------------------------------------------------------------

class TestAct2Browse:
    """User navigates to the Browse catalog screen."""

    async def test_catalog_returns_all_seeded_listings(self, client, mock_db):
        """
        All four seeded listings appear in the catalog with correct
        brand, price, and condition values.
        """
        mock_db.execute.return_value = _scalars(ALL_LISTINGS)

        response = await client.get("/listings")

        assert response.status_code == 200
        listings = response.json()
        assert isinstance(listings, list)

        returned_ids = {l["id"] for l in listings}
        assert str(LISTING_NIKE_ID)     in returned_ids, "Nike listing missing from Browse"
        assert str(LISTING_ACNE_ID)     in returned_ids, "Acne Studios listing missing from Browse"
        assert str(LISTING_STUSSY_ID)   in returned_ids, "Stüssy listing missing from Browse"
        assert str(LISTING_CARHARTT_ID) in returned_ids, "Carhartt listing missing from Browse"

        by_id = {l["id"]: l for l in listings}

        nike = by_id[str(LISTING_NIKE_ID)]
        assert nike["brand"] == "Nike"
        assert nike["price"] == pytest.approx(120.0)
        assert nike["condition"] == "new"

        acne = by_id[str(LISTING_ACNE_ID)]
        assert acne["brand"] == "Acne Studios"
        assert acne["price"] == pytest.approx(350.0)
        assert acne["condition"] == "like_new"

    async def test_each_listing_has_required_display_fields(self, client, mock_db):
        """Every listing card must have brand, price, condition, and at least one image."""
        mock_db.execute.return_value = _scalars(ALL_LISTINGS)

        response = await client.get("/listings")
        assert response.status_code == 200

        for listing in response.json():
            lid = listing["id"]
            assert listing.get("brand"),     f"Listing {lid} missing brand"
            assert listing.get("price") is not None, f"Listing {lid} missing price"
            assert listing.get("condition"), f"Listing {lid} missing condition"
            assert listing.get("images"),    f"Listing {lid} has no images"

    async def test_brand_filter_narrows_to_nike_only(self, client, mock_db):
        """
        When the user filters by brand='Nike', only the Nike listing is returned.
        The Browse route delegates filtering to the DB query; the mock simulates
        the DB already having applied the filter.
        """
        mock_db.execute.return_value = _scalars([LISTING_NIKE])

        response = await client.get("/listings", params={"brand": "Nike"})

        assert response.status_code == 200
        listings = response.json()
        assert len(listings) == 1
        assert listings[0]["brand"] == "Nike"
        assert listings[0]["id"] == str(LISTING_NIKE_ID)


# ---------------------------------------------------------------------------
# Act 3 — For You
# ---------------------------------------------------------------------------

class TestAct3ForYou:
    """User visits the personalised For You feed."""

    async def test_feed_returns_all_seeded_listings(self, client, mock_db, test_session_id):
        """
        All four seeded listings appear in the feed.
        The DeckCurator scores them against an empty preference vector
        (new user) and returns all results.
        """
        session = make_session(session_id=test_session_id, preference_vector={})
        mock_db.execute.side_effect = [
            _scalar(session),       # DeckCurator._get_session
            _scalars(ALL_LISTINGS), # select(Listing).where(available == True)
        ]

        response = await client.get("/feed")

        assert response.status_code == 200
        feed = response.json()
        assert isinstance(feed, list)

        returned_ids = {item["id"] for item in feed}
        assert str(LISTING_NIKE_ID)     in returned_ids, "Nike listing missing from For You"
        assert str(LISTING_ACNE_ID)     in returned_ids, "Acne listing missing from For You"
        assert str(LISTING_STUSSY_ID)   in returned_ids, "Stüssy listing missing from For You"
        assert str(LISTING_CARHARTT_ID) in returned_ids, "Carhartt listing missing from For You"

    async def test_each_feed_item_has_required_display_fields(self, client, mock_db, test_session_id):
        """Every feed item must have brand, price, and at least one image to render."""
        session = make_session(session_id=test_session_id, preference_vector={})
        mock_db.execute.side_effect = [
            _scalar(session),
            _scalars(ALL_LISTINGS),
        ]

        response = await client.get("/feed")
        assert response.status_code == 200

        for item in response.json():
            iid = item["id"]
            assert item.get("brand"),              f"Feed item {iid} missing brand"
            assert item.get("price") is not None,  f"Feed item {iid} missing price"
            assert item.get("images"),             f"Feed item {iid} has no images"
            assert len(item["images"]) >= 1,       f"Feed item {iid} has empty images list"
