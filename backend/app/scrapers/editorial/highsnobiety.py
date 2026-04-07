"""
Highsnobiety editorial scraper — Tier 1 outfit source.
Extracts outfit hero images + linked product items from style/fashion articles.
"""
import logging
import re
from urllib.parse import urljoin

from playwright.async_api import async_playwright

from app.scrapers.base import BaseScraper, RawListing, RawOutfit

logger = logging.getLogger(__name__)

STYLE_SECTIONS = [
    "https://www.highsnobiety.com/style/",
    "https://www.highsnobiety.com/tag/outfits/",
]


class HighsnobietyScraper(BaseScraper):
    source = "highsnobiety"
    base_url = "https://www.highsnobiety.com"
    rps = 0.3  # be gentle with editorial sites

    async def scrape_outfits(self) -> list[RawOutfit]:
        outfits: list[RawOutfit] = []

        async with async_playwright() as p:
            browser = await p.chromium.launch(headless=True)
            page = await browser.new_page(
                user_agent=self.user_agent,
                extra_http_headers={"Accept-Language": "en-US,en;q=0.9"},
            )

            for section_url in STYLE_SECTIONS:
                try:
                    article_urls = await self._get_article_urls(page, section_url)
                    for url in article_urls[:20]:  # cap per run
                        try:
                            outfit = await self._scrape_article(page, url)
                            if outfit:
                                outfits.append(outfit)
                        except Exception as e:
                            logger.warning(f"Failed to scrape article {url}: {e}")
                except Exception as e:
                    logger.error(f"Failed to scrape section {section_url}: {e}")

            await browser.close()

        logger.info(f"Highsnobiety: scraped {len(outfits)} outfits")
        return outfits

    async def scrape_listings(self) -> list[RawListing]:
        return []  # Editorial site — outfits only

    async def _get_article_urls(self, page, section_url: str) -> list[str]:
        await page.goto(section_url, wait_until="domcontentloaded", timeout=30000)
        await page.wait_for_timeout(2000)

        links = await page.eval_on_selector_all(
            "a[href]",
            "els => els.map(el => el.href)",
        )
        article_urls = [
            url for url in links
            if "/style/" in url or "/fashion/" in url or "/tag/outfits/" in url
            if url.startswith("https://www.highsnobiety.com")
            if len(url) > len("https://www.highsnobiety.com/style/") + 5
        ]
        return list(dict.fromkeys(article_urls))  # dedup, preserve order

    async def _scrape_article(self, page, url: str) -> RawOutfit | None:
        await page.goto(url, wait_until="domcontentloaded", timeout=30000)
        await page.wait_for_timeout(1500)

        # Extract hero/lead image
        hero_img = await page.eval_on_selector(
            "article img, .article-hero img, .post-hero img, picture img",
            "el => el.src",
        ) if await page.query_selector("article img, .article-hero img, .post-hero img, picture img") else None

        if not hero_img or not hero_img.startswith("http"):
            return None

        # Check minimum resolution hint from srcset
        srcset = await page.eval_on_selector(
            "article img, picture img",
            "el => el.srcset || ''",
        ) if await page.query_selector("article img, picture img") else ""

        # Extract product links (affiliate, brand shop links)
        all_links = await page.eval_on_selector_all(
            "a[href]",
            "els => els.map(el => ({href: el.href, text: el.innerText.trim()}))",
        )

        product_urls = [
            item["href"] for item in all_links
            if any(
                domain in item["href"]
                for domain in [
                    "endclothing.com", "mrporter.com", "ssense.com",
                    "farfetch.com", "grailed.com", "nike.com",
                    "hbx.com", "asos.com", "zara.com",
                ]
            )
        ]

        caption = await page.title()

        return RawOutfit(
            source_url=url,
            source_type="editorial",
            image_url=hero_img,
            product_urls=product_urls[:10],
            caption=caption,
        )
