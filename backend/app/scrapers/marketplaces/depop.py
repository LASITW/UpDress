"""
Depop marketplace scraper — listing ingestion.
Depop is heavily JS-rendered; Playwright handles it.
"""
import logging
import re
from playwright.async_api import async_playwright

from app.scrapers.base import BaseScraper, RawListing, RawOutfit

logger = logging.getLogger(__name__)


class DepopScraper(BaseScraper):
    source = "depop"
    base_url = "https://www.depop.com"
    rps = 0.4

    async def scrape_listings(self) -> list[RawListing]:
        listings: list[RawListing] = []

        async with async_playwright() as p:
            browser = await p.chromium.launch(headless=True)
            page = await browser.new_page(user_agent=self.user_agent)

            explore_url = "https://www.depop.com/explore/"
            try:
                await page.goto(explore_url, wait_until="domcontentloaded", timeout=30000)
                await page.wait_for_timeout(3000)

                # Scroll to load items
                for _ in range(4):
                    await page.keyboard.press("End")
                    await page.wait_for_timeout(1500)

                listing_links = await page.eval_on_selector_all(
                    "a[href*='/products/']",
                    "els => [...new Set(els.map(el => el.href))]",
                )
                listing_links = [l for l in listing_links if "/products/" in l]

                for url in listing_links[:50]:
                    try:
                        listing = await self._scrape_listing(page, url)
                        if listing:
                            listings.append(listing)
                    except Exception as e:
                        logger.warning(f"Failed Depop listing {url}: {e}")

            except Exception as e:
                logger.error(f"Depop explore error: {e}")
            finally:
                await browser.close()

        logger.info(f"Depop: scraped {len(listings)} listings")
        return listings

    async def scrape_outfits(self) -> list[RawOutfit]:
        return []

    async def _scrape_listing(self, page, url: str) -> RawListing | None:
        await page.goto(url, wait_until="domcontentloaded", timeout=25000)
        await page.wait_for_timeout(1000)

        match = re.search(r"/products/([^/]+)/", url)
        if not match:
            return None
        source_id = match.group(1)

        title = await self._text(page, "h1, [data-testid='product-name']")
        if not title:
            return None

        price_raw = await self._text(page, "[data-testid='product-price'], .sc-pGTqk")
        price = self._parse_price(price_raw)

        description = await self._text(page, "[data-testid='product-description'], .sc-gFqAkR")
        brand = await self._text(page, "[data-testid='product-brand'], .sc-bcXHqe")
        condition = await self._text(page, "[data-testid='product-condition']")
        category = await self._text(page, "[data-testid='product-category']")

        images = await page.eval_on_selector_all(
            "img[src*='depop'], img[src*='cloudfront'], [data-testid='product-image'] img",
            "els => els.map(el => el.src).filter(s => s && s.startsWith('http'))",
        )

        seller = await self._text(page, "[data-testid='seller-username'], a[href*='/@']")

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
        r = raw.lower()
        if "like new" in r or "excellent" in r:
            return "like_new"
        if "new" in r:
            return "new"
        if "good" in r:
            return "good"
        if "fair" in r:
            return "fair"
        if "poor" in r:
            return "poor"
        return None
