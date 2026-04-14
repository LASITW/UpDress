"""
Vinted marketplace scraper — listing ingestion.
Vinted exposes a public-ish REST API used by their own web app.
We hit the /api/v2/catalog/items endpoint (no auth required) and then
scrape individual listing pages for full detail.
"""
import logging
import re
from datetime import datetime, timezone

import httpx

from app.scrapers.base import BaseScraper, RawListing, RawOutfit

logger = logging.getLogger(__name__)

# Vinted catalog search — returns JSON without authentication
CATALOG_URL = "https://www.vinted.com/api/v2/catalog/items"

# Map Vinted condition IDs to our internal condition labels
_CONDITION_MAP: dict[int, str] = {
    6: "new",        # New with tags
    1: "new",        # New without tags
    2: "like_new",   # Very good
    3: "good",       # Good
    4: "fair",       # Satisfactory
}


class VintedScraper(BaseScraper):
    source = "vinted"
    base_url = "https://www.vinted.com"
    rps = 0.5   # be conservative — Vinted has aggressive bot detection

    async def scrape_listings(self) -> list[RawListing]:
        listings: list[RawListing] = []

        # Fetch multiple pages from the catalog
        for page_num in range(1, 6):   # up to 5 pages × 96 items = 480 candidates
            page_items = await self._fetch_catalog_page(page_num)
            if not page_items:
                break

            for item in page_items[:50]:   # cap per page
                try:
                    listing = self._parse_item(item)
                    if listing:
                        listings.append(listing)
                except Exception as e:
                    logger.warning("Failed to parse Vinted item %s: %s", item.get("id"), e)

            if len(listings) >= 200:
                break

        logger.info("Vinted: scraped %d listings", len(listings))
        return listings

    async def scrape_outfits(self) -> list[RawOutfit]:
        return []

    async def _fetch_catalog_page(self, page: int) -> list[dict]:
        params = {
            "page": page,
            "per_page": 96,
            "order": "newest_first",
            "catalog_ids[]": [5, 1206, 4, 76],  # men's & women's clothing
        }
        try:
            resp = await self._get(CATALOG_URL, params=params)
            data = resp.json()
            return data.get("items", [])
        except Exception as e:
            logger.warning("Vinted catalog page %d error: %s", page, e)
            return []

    def _parse_item(self, item: dict) -> RawListing | None:
        source_id = str(item.get("id", ""))
        if not source_id:
            return None

        title = item.get("title", "").strip()
        if not title:
            return None

        url = item.get("url", "") or f"https://www.vinted.com/items/{source_id}"
        if not url.startswith("http"):
            url = f"https://www.vinted.com{url}"

        # Price
        price: float | None = None
        price_info = item.get("price_numeric") or item.get("price")
        if price_info is not None:
            try:
                price = float(str(price_info).replace(",", "."))
            except (ValueError, TypeError):
                pass

        # Images — Vinted returns a list of photo objects
        images: list[str] = []
        for photo in item.get("photos", [])[:6]:
            img_url = (
                photo.get("full_size_url")
                or photo.get("url")
                or photo.get("thumb_url", "")
            )
            if img_url and img_url.startswith("http"):
                images.append(img_url)

        # Condition
        status_id = item.get("status_id") or item.get("condition_id")
        condition = _CONDITION_MAP.get(int(status_id), None) if status_id else None

        # Brand
        brand_info = item.get("brand_dto") or {}
        brand = brand_info.get("title") or item.get("brand", None)

        # Category
        category = None
        cat_info = item.get("catalog_item") or {}
        if cat_info:
            category = cat_info.get("title")

        # Seller
        user_info = item.get("user") or {}
        seller_id = str(user_info.get("id", "")) or None

        # Listed-at timestamp
        listed_at: datetime | None = None
        ts = item.get("created_at_ts") or item.get("updated_at_ts")
        if ts:
            try:
                listed_at = datetime.fromtimestamp(int(ts), tz=timezone.utc)
            except Exception:
                pass

        return RawListing(
            source=self.source,
            source_id=source_id,
            url=url,
            title=title,
            price=price,
            currency="EUR",   # Vinted defaults to EUR; adapt per locale
            brand=brand,
            category=category,
            condition=condition,
            images=images,
            seller_id=seller_id,
            listed_at=listed_at,
        )
