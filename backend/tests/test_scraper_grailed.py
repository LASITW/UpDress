"""
Unit tests for app.scrapers.marketplaces.grailed.GrailedScraper

Tests cover:
  - _parse_price: valid formats, currency symbols, invalid input
  - _normalize_condition: all condition strings
  - scrape_outfits returns empty list (Grailed is listings-only)
"""
import pytest

from app.scrapers.marketplaces.grailed import GrailedScraper


@pytest.fixture
def scraper():
    return GrailedScraper()


class TestParsePrice:
    def test_simple_number(self, scraper):
        assert scraper._parse_price("150") == pytest.approx(150.0)

    def test_dollar_sign(self, scraper):
        assert scraper._parse_price("$89.99") == pytest.approx(89.99)

    def test_comma_separated(self, scraper):
        assert scraper._parse_price("1,200") == pytest.approx(1200.0)

    def test_none_returns_none(self, scraper):
        assert scraper._parse_price(None) is None

    def test_empty_string_returns_none(self, scraper):
        assert scraper._parse_price("") is None

    def test_non_numeric_returns_none(self, scraper):
        assert scraper._parse_price("Price not listed") is None

    def test_decimal_price(self, scraper):
        assert scraper._parse_price("49.50") == pytest.approx(49.50)


class TestNormalizeCondition:
    def test_new_with_tags(self, scraper):
        assert scraper._normalize_condition("New with tags") == "new"

    def test_like_new(self, scraper):
        assert scraper._normalize_condition("Like New") == "like_new"

    def test_excellent(self, scraper):
        assert scraper._normalize_condition("Excellent condition") == "like_new"

    def test_good(self, scraper):
        assert scraper._normalize_condition("Good") == "good"

    def test_fair(self, scraper):
        assert scraper._normalize_condition("Fair") == "fair"

    def test_used(self, scraper):
        assert scraper._normalize_condition("Used") == "fair"

    def test_poor(self, scraper):
        assert scraper._normalize_condition("Poor condition") == "poor"

    def test_unknown_returns_none(self, scraper):
        assert scraper._normalize_condition("Unknown condition string") is None

    def test_none_input(self, scraper):
        assert scraper._normalize_condition(None) is None

    def test_case_insensitive(self, scraper):
        assert scraper._normalize_condition("LIKE NEW") == "like_new"
        assert scraper._normalize_condition("NEW WITH TAGS") == "new"


class TestScrapeOutfits:
    async def test_scrape_outfits_returns_empty(self, scraper):
        result = await scraper.scrape_outfits()
        assert result == []


class TestScraperAttributes:
    def test_source_is_grailed(self, scraper):
        assert scraper.source == "grailed"

    def test_base_url_correct(self, scraper):
        assert "grailed.com" in scraper.base_url

    def test_rps_is_conservative(self, scraper):
        assert scraper.rps <= 0.5   # must be polite
