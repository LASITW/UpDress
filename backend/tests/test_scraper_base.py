"""
Unit tests for app.scrapers.base

Tests cover:
  - TokenBucket rate limiting: token acquisition, wait behaviour
  - listing_dedup_key: deterministic SHA-256
  - BaseScraper._is_allowed: robots.txt compliance
  - RawListing / RawOutfit dataclass defaults
"""
import asyncio
import hashlib
import time
from unittest.mock import AsyncMock, MagicMock, patch

import pytest

from app.scrapers.base import (
    TokenBucket,
    listing_dedup_key,
    RawListing,
    RawOutfit,
)


# ─── TokenBucket ─────────────────────────────────────────────────────────────

class TestTokenBucket:
    async def test_first_acquire_does_not_sleep(self):
        bucket = TokenBucket(rps=2.0)
        # Should not sleep when tokens are available
        start = time.monotonic()
        await bucket.acquire()
        elapsed = time.monotonic() - start
        assert elapsed < 0.5   # generous tolerance for CI

    async def test_tokens_refill_over_time(self):
        bucket = TokenBucket(rps=10.0)
        # Drain the bucket
        for _ in range(int(bucket.rps)):
            await bucket.acquire()
        # Now wait and check refill happens
        await asyncio.sleep(0.2)
        # Should have accumulated ≈ 2 tokens; next acquire should not sleep much
        start = time.monotonic()
        await bucket.acquire()
        elapsed = time.monotonic() - start
        assert elapsed < 0.2

    async def test_high_rps_allows_rapid_calls(self):
        bucket = TokenBucket(rps=100.0)
        start = time.monotonic()
        for _ in range(5):
            await bucket.acquire()
        elapsed = time.monotonic() - start
        assert elapsed < 1.0


# ─── listing_dedup_key ────────────────────────────────────────────────────────

class TestListingDedupKey:
    def test_deterministic(self):
        key1 = listing_dedup_key("grailed", "12345")
        key2 = listing_dedup_key("grailed", "12345")
        assert key1 == key2

    def test_different_sources_differ(self):
        assert listing_dedup_key("grailed", "12345") != listing_dedup_key("depop", "12345")

    def test_different_ids_differ(self):
        assert listing_dedup_key("grailed", "12345") != listing_dedup_key("grailed", "99999")

    def test_sha256_format(self):
        key = listing_dedup_key("grailed", "12345")
        # SHA-256 hex digest is 64 characters
        assert len(key) == 64
        assert all(c in "0123456789abcdef" for c in key)

    def test_matches_manual_sha256(self):
        source, source_id = "vinted", "abc123"
        expected = hashlib.sha256(f"{source}:{source_id}".encode()).hexdigest()
        assert listing_dedup_key(source, source_id) == expected


# ─── RawListing defaults ─────────────────────────────────────────────────────

class TestRawListing:
    def test_default_currency_is_usd(self):
        listing = RawListing(source="grailed", source_id="1", url="http://x.com", title="tee")
        assert listing.currency == "USD"

    def test_default_images_is_empty_list(self):
        listing = RawListing(source="grailed", source_id="1", url="http://x.com", title="tee")
        assert listing.images == []

    def test_default_extra_is_empty_dict(self):
        listing = RawListing(source="grailed", source_id="1", url="http://x.com", title="tee")
        assert listing.extra == {}

    def test_scraped_at_is_set_automatically(self):
        listing = RawListing(source="grailed", source_id="1", url="http://x.com", title="tee")
        assert listing.scraped_at is not None


# ─── RawOutfit defaults ───────────────────────────────────────────────────────

class TestRawOutfit:
    def test_default_product_urls_empty(self):
        outfit = RawOutfit(
            source_url="https://highsnobiety.com/x",
            source_type="editorial",
            image_url="https://example.com/img.jpg",
        )
        assert outfit.product_urls == []

    def test_default_extra_empty(self):
        outfit = RawOutfit(
            source_url="https://highsnobiety.com/x",
            source_type="editorial",
            image_url="https://example.com/img.jpg",
        )
        assert outfit.extra == {}


# ─── BaseScraper._is_allowed ──────────────────────────────────────────────────

class TestBaseScraper:
    def test_allowed_when_no_robots_fetched(self):
        """When robots.txt has not been fetched yet, default to allow."""
        from app.scrapers.base import BaseScraper

        class DummyScraper(BaseScraper):
            source = "test"
            base_url = "https://example.com"

            async def scrape_listings(self): return []
            async def scrape_outfits(self): return []

        scraper = DummyScraper()
        # _robots is None → always allowed
        assert scraper._is_allowed("https://example.com/page") is True

    def test_disallowed_url_returns_false(self):
        from app.scrapers.base import BaseScraper
        from robotexclusionrulesparser import RobotExclusionRulesParser

        class DummyScraper(BaseScraper):
            source = "test"
            base_url = "https://example.com"
            async def scrape_listings(self): return []
            async def scrape_outfits(self): return []

        scraper = DummyScraper()
        parser = RobotExclusionRulesParser()
        parser.parse("User-agent: *\nDisallow: /admin/\n")
        scraper._robots = parser
        scraper._robots_fetched = True

        assert scraper._is_allowed("https://example.com/admin/page") is False
        assert scraper._is_allowed("https://example.com/public") is True
