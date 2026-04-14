"""
Unit tests for app.scrapers.marketplaces.vinted.VintedScraper

Tests cover:
  - _parse_item: valid item dicts, missing fields, bad price formats
  - Condition ID mapping
  - scrape_outfits returns empty list (Vinted is listings-only)
"""
import pytest
from datetime import timezone

from app.scrapers.marketplaces.vinted import VintedScraper, _CONDITION_MAP


@pytest.fixture
def scraper():
    return VintedScraper()


def make_item(**overrides) -> dict:
    """Minimal valid Vinted catalog item."""
    base = {
        "id": 99991,
        "title": "Vintage Levi's 501 Jeans",
        "url": "/items/99991",
        "price_numeric": 45.0,
        "photos": [
            {"full_size_url": "https://images.vinted.net/img/a.jpg"},
            {"full_size_url": "https://images.vinted.net/img/b.jpg"},
        ],
        "status_id": 2,   # like_new
        "brand_dto": {"title": "Levi's"},
        "user": {"id": 77777},
        "created_at_ts": 1712000000,
    }
    base.update(overrides)
    return base


class TestParseItem:
    def test_valid_item_parsed_correctly(self, scraper):
        listing = scraper._parse_item(make_item())
        assert listing is not None
        assert listing.source == "vinted"
        assert listing.source_id == "99991"
        assert listing.title == "Vintage Levi's 501 Jeans"
        assert listing.price == pytest.approx(45.0)
        assert listing.brand == "Levi's"
        assert listing.condition == "like_new"
        assert len(listing.images) == 2

    def test_missing_id_returns_none(self, scraper):
        item = make_item()
        del item["id"]
        assert scraper._parse_item(item) is None

    def test_missing_title_returns_none(self, scraper):
        item = make_item(title="")
        assert scraper._parse_item(item) is None

    def test_url_prefixed_correctly(self, scraper):
        listing = scraper._parse_item(make_item(url="/items/99991"))
        assert listing.url.startswith("https://www.vinted.com")

    def test_absolute_url_unchanged(self, scraper):
        item = make_item(url="https://www.vinted.com/items/99991")
        listing = scraper._parse_item(item)
        assert listing.url == "https://www.vinted.com/items/99991"

    def test_images_limited_to_six(self, scraper):
        photos = [{"full_size_url": f"https://images.vinted.net/img/{i}.jpg"} for i in range(10)]
        item = make_item(photos=photos)
        listing = scraper._parse_item(item)
        assert len(listing.images) <= 6

    def test_non_http_images_excluded(self, scraper):
        item = make_item(photos=[{"full_size_url": "data:image/jpeg;base64,/9j/"}])
        listing = scraper._parse_item(item)
        assert listing.images == []

    def test_price_from_price_field(self, scraper):
        item = make_item()
        del item["price_numeric"]
        item["price"] = "29.99"
        listing = scraper._parse_item(item)
        assert listing.price == pytest.approx(29.99)

    def test_unknown_condition_maps_to_none(self, scraper):
        item = make_item(status_id=999)
        listing = scraper._parse_item(item)
        assert listing.condition is None

    def test_listed_at_parsed_from_timestamp(self, scraper):
        listing = scraper._parse_item(make_item(created_at_ts=1712000000))
        assert listing.listed_at is not None
        assert listing.listed_at.tzinfo is not None

    def test_seller_id_extracted(self, scraper):
        listing = scraper._parse_item(make_item())
        assert listing.seller_id == "77777"

    def test_currency_is_eur(self, scraper):
        listing = scraper._parse_item(make_item())
        assert listing.currency == "EUR"


class TestConditionMap:
    def test_all_known_ids_map(self):
        assert _CONDITION_MAP[6] == "new"
        assert _CONDITION_MAP[1] == "new"
        assert _CONDITION_MAP[2] == "like_new"
        assert _CONDITION_MAP[3] == "good"
        assert _CONDITION_MAP[4] == "fair"


class TestScrapeOutfits:
    async def test_returns_empty_list(self, scraper):
        result = await scraper.scrape_outfits()
        assert result == []


class TestScraperAttributes:
    def test_source(self, scraper):
        assert scraper.source == "vinted"

    def test_base_url(self, scraper):
        assert "vinted.com" in scraper.base_url
