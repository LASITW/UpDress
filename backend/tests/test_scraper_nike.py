"""
Unit tests for app.scrapers.marketplaces.nike.NikeScraper

Tests cover:
  - _parse_product: valid product, missing fields, price extraction
  - _price_tier: tier boundaries
  - scrape_outfits returns empty list
"""
import pytest

from app.scrapers.marketplaces.nike import NikeScraper, _price_tier


@pytest.fixture
def scraper():
    return NikeScraper()


def make_product(**overrides) -> dict:
    base = {
        "id": "abc-123",
        "styleColor": "DC3987-001",
        "copy": {"title": "Nike Air Max 90"},
        "slug": "nike-air-max-90",
        "prices": {
            "currentPrice": 120.0,
            "retailPrice": 130.0,
        },
        "nodes": [
            {
                "assets": [
                    {"src": "https://static.nike.com/a/img/a.jpg"},
                    {"src": "https://static.nike.com/a/img/b.jpg"},
                ]
            }
        ],
        "classification": {"category": "footwear"},
    }
    base.update(overrides)
    return base


# ─── _price_tier ─────────────────────────────────────────────────────────────

class TestPriceTier:
    def test_below_60_is_dollar(self):
        assert _price_tier(50.0) == "$"

    def test_60_to_130_is_double_dollar(self):
        assert _price_tier(60.0) == "$$"
        assert _price_tier(129.99) == "$$"

    def test_130_to_250_is_triple_dollar(self):
        assert _price_tier(130.0) == "$$$"
        assert _price_tier(249.99) == "$$$"

    def test_above_250_is_quadruple_dollar(self):
        assert _price_tier(250.0) == "$$$$"
        assert _price_tier(1000.0) == "$$$$"

    def test_none_returns_none(self):
        assert _price_tier(None) is None


# ─── _parse_product ───────────────────────────────────────────────────────────

class TestParseProduct:
    def test_valid_product_parsed(self, scraper):
        listing = scraper._parse_product(make_product())
        assert listing is not None
        assert listing.source == "nike"
        assert listing.source_id == "abc-123"
        assert listing.title == "Nike Air Max 90"
        assert listing.price == pytest.approx(120.0)
        assert listing.brand == "Nike"
        assert listing.condition == "new"
        assert len(listing.images) >= 1

    def test_missing_id_returns_none(self, scraper):
        p = make_product()
        del p["id"]
        del p["styleColor"]
        assert scraper._parse_product(p) is None

    def test_empty_title_returns_none(self, scraper):
        p = make_product()
        p["copy"] = {"title": ""}
        p.pop("title", None)
        assert scraper._parse_product(p) is None

    def test_price_from_retail_fallback(self, scraper):
        p = make_product()
        del p["prices"]["currentPrice"]
        listing = scraper._parse_product(p)
        assert listing.price == pytest.approx(130.0)

    def test_images_extracted_from_nodes(self, scraper):
        listing = scraper._parse_product(make_product())
        assert len(listing.images) == 2
        assert all(img.startswith("https://") for img in listing.images)

    def test_images_limited_to_six(self, scraper):
        assets = [{"src": f"https://static.nike.com/img/{i}.jpg"} for i in range(10)]
        p = make_product(nodes=[{"assets": assets}])
        listing = scraper._parse_product(p)
        assert len(listing.images) <= 6

    def test_category_extracted(self, scraper):
        listing = scraper._parse_product(make_product())
        assert listing.category == "footwear"

    def test_url_constructed(self, scraper):
        listing = scraper._parse_product(make_product())
        assert "nike.com" in listing.url
        assert "abc-123" in listing.url

    def test_currency_is_usd(self, scraper):
        listing = scraper._parse_product(make_product())
        assert listing.currency == "USD"

    def test_price_tier_in_extra(self, scraper):
        listing = scraper._parse_product(make_product())
        assert "price_tier" in listing.extra
        assert listing.extra["price_tier"] == "$$"   # $120 → $$

    def test_no_price_is_none(self, scraper):
        p = make_product(prices={})
        listing = scraper._parse_product(p)
        assert listing.price is None


class TestScrapeOutfits:
    async def test_returns_empty_list(self, scraper):
        result = await scraper.scrape_outfits()
        assert result == []


class TestScraperAttributes:
    def test_source(self, scraper):
        assert scraper.source == "nike"

    def test_rps_is_reasonable(self, scraper):
        assert 0.3 <= scraper.rps <= 2.0
