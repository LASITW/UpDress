"""
Unit tests for app.scrapers.marketplaces.depop.DepopScraper

Tests cover:
  - _parse_price: various formats
  - _normalize_condition: all Depop condition strings
  - scrape_outfits returns empty list
"""
import pytest

from app.scrapers.marketplaces.depop import DepopScraper


@pytest.fixture
def scraper():
    return DepopScraper()


class TestParsePrice:
    def test_numeric_string(self, scraper):
        assert scraper._parse_price("35") == pytest.approx(35.0)

    def test_pound_sign(self, scraper):
        assert scraper._parse_price("£22.00") == pytest.approx(22.0)

    def test_dollar_sign(self, scraper):
        assert scraper._parse_price("$75.99") == pytest.approx(75.99)

    def test_none_returns_none(self, scraper):
        assert scraper._parse_price(None) is None

    def test_empty_returns_none(self, scraper):
        assert scraper._parse_price("") is None

    def test_letters_only_returns_none(self, scraper):
        assert scraper._parse_price("free") is None


class TestNormalizeCondition:
    def test_new(self, scraper):
        assert scraper._normalize_condition("New") == "new"

    def test_like_new(self, scraper):
        assert scraper._normalize_condition("Like new") == "like_new"

    def test_excellent(self, scraper):
        assert scraper._normalize_condition("Excellent") == "like_new"

    def test_good(self, scraper):
        assert scraper._normalize_condition("Good") == "good"

    def test_fair(self, scraper):
        assert scraper._normalize_condition("Fair") == "fair"

    def test_poor(self, scraper):
        assert scraper._normalize_condition("Poor") == "poor"

    def test_none_returns_none(self, scraper):
        assert scraper._normalize_condition(None) is None

    def test_unrecognised_returns_none(self, scraper):
        assert scraper._normalize_condition("Custom") is None


class TestScrapeOutfits:
    async def test_returns_empty_list(self, scraper):
        result = await scraper.scrape_outfits()
        assert result == []


class TestScraperAttributes:
    def test_source(self, scraper):
        assert scraper.source == "depop"

    def test_base_url(self, scraper):
        assert "depop.com" in scraper.base_url

    def test_rps_is_conservative(self, scraper):
        assert scraper.rps <= 0.5
