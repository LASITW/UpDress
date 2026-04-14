"""
Nike scraper — new release and sale listings.
Nike's product API is well-documented and returns structured JSON.
We target the public /product_feed/rollup_threads endpoint which powers their
web storefront and requires no authentication.
"""
import logging
import re

from app.scrapers.base import BaseScraper, RawListing, RawOutfit

logger = logging.getLogger(__name__)

# Nike product wall API — paginates via anchor/count parameters
NIKE_API_URL = "https://api.nike.com/crt/products/v1/nike/us/en/web/products"

# Sections to scrape
NIKE_SECTIONS = [
    {"label": "new_releases", "params": {"filter": "lifestyleInstock", "count": 60}},
    {"label": "sale",         "params": {"filter": "salePercent", "count": 60}},
]

# Price tier lookup by full retail price (USD)
def _price_tier(price: float | None) -> str | None:
    if price is None:
        return None
    if price < 60:
        return "$"
    if price < 130:
        return "$$"
    if price < 250:
        return "$$$"
    return "$$$$"


class NikeScraper(BaseScraper):
    source = "nike"
    base_url = "https://api.nike.com"
    rps = 0.8   # Nike API is robust but we stay polite

    async def scrape_listings(self) -> list[RawListing]:
        listings: list[RawListing] = []

        for section in NIKE_SECTIONS:
            try:
                items = await self._fetch_section(section["label"], section["params"])
                listings.extend(items)
            except Exception as e:
                logger.error("Nike section %s error: %s", section["label"], e)

        # Deduplicate by source_id (same product may appear in multiple sections)
        seen: set[str] = set()
        unique: list[RawListing] = []
        for listing in listings:
            if listing.source_id not in seen:
                seen.add(listing.source_id)
                unique.append(listing)

        logger.info("Nike: scraped %d listings", len(unique))
        return unique

    async def scrape_outfits(self) -> list[RawOutfit]:
        return []

    async def _fetch_section(self, label: str, params: dict) -> list[RawListing]:
        results: list[RawListing] = []
        anchor = 0

        for _ in range(3):   # up to 3 pages
            page_params = {**params, "anchor": anchor}
            try:
                resp = await self._get(NIKE_API_URL, params=page_params)
                data = resp.json()
            except Exception as e:
                logger.warning("Nike %s page anchor=%d error: %s", label, anchor, e)
                break

            products = data.get("data", {}).get("products", {}).get("products", [])
            if not products:
                break

            for product in products:
                listing = self._parse_product(product)
                if listing:
                    results.append(listing)

            pagination = data.get("data", {}).get("products", {}).get("pages", {})
            next_anchor = pagination.get("next")
            if not next_anchor:
                break
            anchor = next_anchor

        return results

    def _parse_product(self, product: dict) -> RawListing | None:
        source_id = product.get("id") or product.get("styleColor", "")
        if not source_id:
            return None

        title = (product.get("copy", {}) or {}).get("title") or product.get("title", "")
        title = title.strip()
        if not title:
            return None

        # URL — construct from slug
        slug = product.get("slug") or re.sub(r"\s+", "-", title.lower())
        url = f"https://www.nike.com/t/{slug}/{source_id}"

        # Price
        price: float | None = None
        price_info = (product.get("prices") or {})
        current_price = (
            price_info.get("currentPrice")
            or price_info.get("retailPrice")
            or price_info.get("employeePrice")
        )
        if current_price is not None:
            try:
                price = float(current_price)
            except (ValueError, TypeError):
                pass

        # Images
        images: list[str] = []
        for node in (product.get("nodes") or []):
            for asset in node.get("assets", []):
                src = asset.get("src") or asset.get("url", "")
                if src and src.startswith("http") and src not in images:
                    images.append(src)
                    if len(images) >= 6:
                        break
            if len(images) >= 6:
                break

        # Fallback image
        if not images:
            hero = (product.get("images") or {}).get("portraitURL")
            if hero:
                images = [hero]

        # Category / type
        category = (
            (product.get("classification") or {}).get("category")
            or product.get("type")
        )

        return RawListing(
            source=self.source,
            source_id=source_id,
            url=url,
            title=title,
            price=price,
            currency="USD",
            brand="Nike",
            category=category,
            condition="new",     # Nike only sells new product
            images=images,
            extra={
                "price_tier": _price_tier(price),
                "style_color": product.get("styleColor"),
            },
        )
