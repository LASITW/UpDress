"""
Grailed marketplace scraper — listing ingestion.
Uses Playwright to handle JS rendering + infinite scroll.
"""
import logging
import re
from datetime import datetime, timezone
from playwright.async_api import async_playwright

from app.scrapers.base import BaseScraper, RawListing, RawOutfit

logger = logging.getLogger(__name__)

GRAILED_FEEDS = [
    "https://www.grailed.com/feed",
    "https://www.grailed.com/designers",
]


class GrailedScraper(BaseScraper):
    source = "grailed"
    base_url = "https://www.grailed.com"
    rps = 0.4

    async def scrape_listings(self) -> list[RawListing]:
        listings: list[RawListing] = []

        async with async_playwright() as p:
            browser = await p.chromium.launch(headless=True)
            page = await browser.new_page(user_agent=self.user_agent)

            try:
                await page.goto("https://www.grailed.com/feed", wait_until="domcontentloaded", timeout=30000)
                await page.wait_for_timeout(3000)

                # Scroll to load more
                for _ in range(5):
                    await page.keyboard.press("End")
                    await page.wait_for_timeout(1500)

                listing_links = await page.eval_on_selector_all(
                    "a[href*='/listings/']",
                    "els => [...new Set(els.map(el => el.href))]",
                )
                listing_links = [l for l in listing_links if re.search(r"/listings/\d+", l)]

                for url in listing_links[:50]:
                    try:
                        listing = await self._scrape_listing(page, url)
                        if listing:
                            listings.append(listing)
                    except Exception as e:
                        logger.warning(f"Failed listing {url}: {e}")

            except Exception as e:
                logger.error(f"Grailed feed error: {e}")
            finally:
                await browser.close()

        logger.info(f"Grailed: scraped {len(listings)} listings")
        return listings

    async def scrape_outfits(self) -> list[RawOutfit]:
        return []

    async def _scrape_listing(self, page, url: str) -> RawListing | None:
        await page.goto(url, wait_until="domcontentloaded", timeout=25000)
        await page.wait_for_timeout(1000)

        # Extract listing ID from URL
        match = re.search(r"/listings/(\d+)", url)
        if not match:
            return None
        source_id = match.group(1)

        title = await self._text(page, "h1, .listing-title, [data-testid='listing-title']")
        if not title:
            return None

        price_raw = await self._text(page, ".price, [data-testid='price'], .listing-price")
        price = self._parse_price(price_raw)

        brand = await self._text(page, ".designer, [data-testid='designer'], .brand-name")
        description = await self._text(page, ".description, [data-testid='description']")
        condition = await self._text(page, ".condition, [data-testid='condition']")
        category = await self._text(page, ".category, [data-testid='category']")

        images = await page.eval_on_selector_all(
            "img[src*='grailed'], img[src*='cloudfront'], .gallery img",
            "els => els.map(el => el.src).filter(s => s && s.startsWith('http'))",
        )

        seller = await self._text(page, ".seller-username, [data-testid='seller']")

        return RawListing(
            source=self.source,
            source_id=source_id,
            url=url,
            title=title,
            description=description,
            price=price,
            brand=brand,
            category=category,
            condition=self._normalize_condition(condition),
            images=images[:6],
            seller_id=seller,
        )

    async def _text(self, page, selector: str) -> str | None:
        el = await page.query_selector(selector)
        if not el:
            return None
        text = await el.inner_text()
        return text.strip() or None

    def _parse_price(self, raw: str | None) -> float | None:
        if not raw:
            return None
        cleaned = re.sub(r"[^\d.]", "", raw)
        try:
            return float(cleaned)
        except ValueError:
            return None

    def _normalize_condition(self, raw: str | None) -> str | None:
        if not raw:
            return None
        raw_lower = raw.lower()
        if "like new" in raw_lower or "excellent" in raw_lower:
            return "like_new"
        if "new" in raw_lower:
            return "new"
        if "good" in raw_lower:
            return "good"
        if "fair" in raw_lower or "used" in raw_lower:
            return "fair"
        if "poor" in raw_lower:
            return "poor"
        return None
