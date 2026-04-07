"""
END Clothing lookbook scraper — Tier 1 outfit source.
Product items are explicitly tagged on the page alongside outfit images.
"""
import logging
from playwright.async_api import async_playwright

from app.scrapers.base import BaseScraper, RawListing, RawOutfit

logger = logging.getLogger(__name__)

LOOKBOOK_URLS = [
    "https://www.endclothing.com/gb/editorial",
    "https://www.endclothing.com/gb/editorial/mens-style",
]


class ENDClothingScraper(BaseScraper):
    source = "end_clothing"
    base_url = "https://www.endclothing.com"
    rps = 0.3

    async def scrape_outfits(self) -> list[RawOutfit]:
        outfits: list[RawOutfit] = []

        async with async_playwright() as p:
            browser = await p.chromium.launch(headless=True)
            page = await browser.new_page(user_agent=self.user_agent)

            for section_url in LOOKBOOK_URLS:
                try:
                    article_urls = await self._get_article_urls(page, section_url)
                    for url in article_urls[:15]:
                        try:
                            found = await self._scrape_lookbook(page, url)
                            outfits.extend(found)
                        except Exception as e:
                            logger.warning(f"Failed {url}: {e}")
                except Exception as e:
                    logger.error(f"Failed section {section_url}: {e}")

            await browser.close()

        logger.info(f"END Clothing: scraped {len(outfits)} outfits")
        return outfits

    async def scrape_listings(self) -> list[RawListing]:
        return []

    async def _get_article_urls(self, page, section_url: str) -> list[str]:
        await page.goto(section_url, wait_until="domcontentloaded", timeout=30000)
        await page.wait_for_timeout(2000)
        links = await page.eval_on_selector_all(
            "a[href*='/editorial/']",
            "els => els.map(el => el.href)",
        )
        return list(dict.fromkeys([
            l for l in links
            if l.startswith("https://www.endclothing.com")
            and len(l) > len("https://www.endclothing.com/gb/editorial/") + 3
        ]))

    async def _scrape_lookbook(self, page, url: str) -> list[RawOutfit]:
        await page.goto(url, wait_until="domcontentloaded", timeout=30000)
        await page.wait_for_timeout(2000)

        # END lookbooks often have multiple outfit shots per article
        images = await page.eval_on_selector_all(
            "figure img, .editorial-image img, .lookbook img",
            "els => els.map(el => el.src)",
        )
        images = [i for i in images if i and i.startswith("http") and "logo" not in i.lower()]

        # Product links are usually in the sidebar or inline product cards
        product_links = await page.eval_on_selector_all(
            "a[href*='/gb/p/'], a[href*='/us/p/']",
            "els => els.map(el => el.href)",
        )
        product_links = list(dict.fromkeys(product_links))

        outfits = []
        for img in images[:5]:  # up to 5 outfit shots per article
            outfits.append(RawOutfit(
                source_url=url,
                source_type="editorial",
                image_url=img,
                product_urls=product_links[:8],
            ))

        return outfits
