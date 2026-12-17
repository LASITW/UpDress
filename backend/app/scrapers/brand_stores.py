"""
Brand store catalogue — current products straight from brands' own shops.

These stores run on Shopify, which serves a public, unauthenticated
/products.json feed (newest first). One request per store gives live titles,
prices, stock and photos; BaseScraper enforces robots.txt. Requests are slow on
purpose: Shopify counts them per visitor across every store it hosts.

Men's and women's come from the stores' own labelling: the product's title,
category and tags, the collection it is sold in, then its description.
"""
import asyncio
import logging
import re
from dataclasses import dataclass
from datetime import datetime

import httpx

from app.scrapers.base import BaseScraper, RawListing, RawOutfit

logger = logging.getLogger(__name__)

PAGES_PER_FEED = 2         # 250 products each
SMALL_PAGES = 4            # 30 each, for shops whose robots.txt rules out asking for more
REQUEST_GAP = 3.0          # seconds
MAX_LISTINGS_PER_STORE = 300
MAX_PER_TYPE = 60   # keep one category from dominating a store's share
IMAGE_WIDTH = 900


@dataclass(frozen=True)
class Store:
    slug: str
    host: str
    brand: str
    tier: str
    aesthetics: tuple[str, ...]      # strongest first
    sells: str                       # men | women | unisex, when a product doesn't say
    collections: tuple[tuple[str, str], ...] = ()   # (handle, section) to read instead


class RateLimited(Exception):
    pass


_MENS_WOMENS = (("mens", "men"), ("womens", "women"))

STORES = [
    Store("stussy", "www.stussy.com", "Stüssy", "streetwear", ("streetwear",), "unisex"),
    Store("everlane", "www.everlane.com", "Everlane", "contemporary", ("minimalist",), "women"),
    Store("taylor-stitch", "www.taylorstitch.com", "Taylor Stitch", "contemporary", ("workwear", "vintage"), "men"),
    Store("princess-polly", "us.princesspolly.com", "Princess Polly", "fast-fashion", ("y2k",), "women"),
    Store("kith", "kith.com", "Kith", "streetwear", ("streetwear",), "men"),
    Store("frankie-shop", "thefrankieshop.com", "The Frankie Shop", "designer", ("luxury-casual", "minimalist"), "women"),
    Store("rowing-blazers", "www.rowingblazers.com", "Rowing Blazers", "contemporary", ("preppy", "old-money"), "unisex", _MENS_WOMENS),
    Store("filson", "www.filson.com", "Filson", "contemporary", ("workwear", "gorpcore"), "men", _MENS_WOMENS),
    Store("lisa-says-gah", "www.lisasaysgah.com", "Lisa Says Gah", "contemporary", ("cottagecore", "vintage"), "women"),
    Store("corridor", "corridornyc.com", "Corridor", "contemporary", ("vintage", "workwear"), "men"),
    Store("alex-mill", "www.alexmill.com", "Alex Mill", "contemporary", ("old-money", "preppy"), "unisex"),
    Store("aime-leon-dore", "www.aimeleondore.com", "Aimé Leon Dore", "designer", ("old-money", "streetwear"), "men"),
    Store("tibi", "www.tibi.com", "Tibi", "designer", ("avant-garde", "luxury-casual"), "women"),
    Store("noah", "noahny.com", "Noah", "streetwear", ("preppy", "streetwear"), "men"),
    Store("cotopaxi", "www.cotopaxi.com", "Cotopaxi", "sportswear", ("gorpcore", "sport"), "unisex"),
    Store("fear-of-god", "www.fearofgod.com", "Fear of God", "luxury", ("luxury-casual", "streetwear"), "unisex",
          (("mens-all", "men"), ("womens-all", "women"))),
    Store("3sixteen", "www.3sixteen.com", "3sixteen", "contemporary", ("workwear", "minimalist"), "men"),
    Store("mother-denim", "www.motherdenim.com", "Mother", "designer", ("vintage", "luxury-casual"), "women"),
    Store("satisfy", "www.satisfyrunning.com", "Satisfy", "sportswear", ("sport", "techwear"), "men"),
    Store("outerknown", "www.outerknown.com", "Outerknown", "contemporary", ("vintage", "minimalist"), "unisex"),
    Store("marine-layer", "www.marinelayer.com", "Marine Layer", "contemporary", ("vintage", "preppy"), "unisex"),
    Store("topo-designs", "topodesigns.com", "Topo Designs", "sportswear", ("gorpcore", "workwear"), "unisex",
          (("all-mens", "men"), ("all-womens", "women"))),
    Store("only-ny", "www.onlyny.com", "Only NY", "streetwear", ("streetwear", "vintage"), "unisex"),
    Store("awake-ny", "www.awakenyclothing.com", "Awake NY", "streetwear", ("streetwear", "y2k"), "unisex"),
    Store("knickerbocker", "www.knickerbocker.nyc", "Knickerbocker", "contemporary", ("workwear", "vintage"), "men"),
]

# First match wins. Labels match the Browse page's type filter where it has one.
_TYPE_WORDS = [
    ("hat", r"hats?|caps?(?! sleeve)|beanies?|skullcap"),
    ("bag", r"bags?|totes?|backpacks?"),
    ("boots", r"boots?"),
    ("sneakers", r"sneakers?|trainers?|runners?"),
    ("hoodie", r"hoodies?|hooded sweatshirt|hood"),
    ("t-shirt", r"t-?shirts?|tees?|tank"),
    ("jacket", r"jackets?|bomber|blazers?|vest|gilet|overshirt|shacket|puffer|fleece"),
    ("coat", r"coats?|parka|trench"),
    ("sweater", r"sweaters?|sweatshirts?|cardigans?|crewneck|crew|knit|(?:quarter|half)[- ]zip|pullover|turtleneck"),
    ("dress", r"dress(?:es)?(?![- ](?:shirt|pant|trouser|shoe|boot)s?)"),
    ("skirt", r"skirts?"),
    ("jeans", r"jeans?|denim"),
    ("shorts", r"shorts?"),
    ("trousers", r"trousers?|pants?|chinos?|sweatpants?|joggers?|slacks"),
    ("shirt", r"shirts?|polo|henley|button[- ]down|blouse|rugby|tops?"),
]
_TYPES = [(label, re.compile(rf"\b(?:{words})\b", re.I)) for label, words in _TYPE_WORDS]

NOT_A_LOOK = {"hat", "bag", "boots", "sneakers"}

_EXCLUDE = re.compile(
    r"\b(kids?|baby|toddlers?|youth|boys?|girls?|infants?|dogs?|pets?|gift cards?|"
    r"bikinis?|swim\w*|underwear|briefs?|boxers?|bras?|bralettes?|thongs?|lingerie|"
    r"pajamas?|pyjamas?|socks?|sunglasses|eyewear|tree|ornaments?|charms?|blind box|"
    r"books?|magazine|candle|towel|blanket|drawing|garment bag)\b",
    re.I,
)

_COLOR_WORDS = {
    "black": "black|jet|onyx",
    "white": "white|ivory|ecru|cream|bone",
    "grey": "grey|gray|charcoal|heather|slate",
    "navy": "navy|midnight",
    "blue": "blue|indigo|sky",
    "green": "green|olive|sage|forest|moss",
    "brown": "brown|chocolate|tobacco|espresso|camel|rust",
    "beige": "beige|tan|khaki|sand|oat|oatmeal|natural|stone|taupe",
    "red": "red|burgundy|maroon|crimson|wine",
    "pink": "pink|rose",
    "yellow": "yellow|gold|butter|mustard",
    "orange": "orange",
    "purple": "purple|lavender|plum",
}
_COLORS = {c: re.compile(rf"\b(?:{words})\b", re.I) for c, words in _COLOR_WORDS.items()}

_FITS = re.compile(r"\b(oversized|relaxed|slim|cropped|regular|wide)\b", re.I)


def classify_type(title: str, product_type: str = "") -> str | None:
    """Garment type from the title, falling back to the store's own category."""
    for text in (title, product_type):
        for label, pattern in _TYPES:
            if pattern.search(text or ""):
                return label
    return None


def is_excluded(text: str) -> bool:
    """Kids' items, underwear, swimwear, and things that aren't clothing."""
    return bool(_EXCLUDE.search(text or ""))


def bottoms_from_tags(tags: list[str]) -> str | None:
    """Some denim brands name jeans like candy bars and only say what they are in tags."""
    named = {re.sub(r"[\s_]+", "", t.lower()) for t in tags}
    if "class:bottoms" not in named:
        return None
    return "jeans" if "fabric:denim" in named else "trousers"


def detect_color(*texts: str) -> str | None:
    for text in texts:
        for color, pattern in _COLORS.items():
            if pattern.search(text or ""):
                return color
    return None


# Not the singular "woman": that is usually a graphic ("Invisible Woman Tee")
_WOMEN = re.compile(r"\b(women'?s?|woman's|ladies|female|wmns)\b", re.I)
_MEN = re.compile(r"\b(men'?s?|man's|male|mns)\b", re.I)


def detect_gender(product: dict, section: str | None, default: str) -> str:
    """Most specific label wins; a product labelled for both is unisex."""
    tags = product.get("tags") or []
    tag_text = " ".join(tags) if isinstance(tags, list) else tags
    names = f"{product.get('title')} {product.get('product_type')} {product.get('handle')}"
    for text in (names, tag_text):
        text = re.sub(r"[-_:/]", " ", text.replace("’", "'"))
        women, men = bool(_WOMEN.search(text)), bool(_MEN.search(text))
        if women or men or re.search(r"\bunisex\b", text, re.I):
            return "women" if women and not men else "men" if men and not women else "unisex"
    if section:
        return section
    body = (product.get("body_html") or "").replace("’", "'")
    women, men = bool(_WOMEN.search(body)), bool(_MEN.search(body))
    if women and not men:
        return "women"
    if men and not women and default != "women":   # womenswear copy often cites "men's" tailoring
        return "men"
    return default


def resized(url: str, width: int = IMAGE_WIDTH) -> str:
    """Ask Shopify's CDN for a given width instead of the original. Other hosts are left alone."""
    if "cdn.shopify.com" not in url and "/cdn/shop/" not in url:
        return url
    url = re.sub(r"[?&]width=\d+", "", url)
    return f"{url}{'&' if '?' in url else '?'}width={width}"


def _price_tier(price: float) -> str:
    if price < 60:
        return "$"
    if price < 130:
        return "$$"
    if price < 250:
        return "$$$"
    return "$$$$"


class BrandStoreScraper(BaseScraper):
    rps = 1.0

    def __init__(self, store: Store):
        self.store = store
        self.source = store.slug
        self.base_url = f"https://{store.host}"
        super().__init__()

    async def scrape_listings(self) -> list[RawListing]:
        products: dict[int, dict] = {}
        sections: dict[int, str | None] = {}
        for handle, section in self.store.collections or (("", None),):
            path = f"/collections/{handle}/products.json" if handle else "/products.json"
            await self._fetch_robots()
            size = 250 if self._is_allowed(self._page_url(path, 1, 250)) else 30
            for page in range(1, (PAGES_PER_FEED if size == 250 else SMALL_PAGES) + 1):
                batch = await self._fetch_page(path, page, size)
                for p in batch:
                    both = p["id"] in products and sections[p["id"]] != section
                    sections[p["id"]] = "unisex" if both else section
                    products[p["id"]] = p
                if len(batch) < size:
                    break
        listings = self.parse_products(list(products.values()), sections)
        logger.info("%s: scraped %d listings", self.store.brand, len(listings))
        return listings

    async def scrape_outfits(self) -> list[RawOutfit]:
        return []   # looks are derived from listings, see services/catalog.py

    def _page_url(self, path: str, page: int, size: int) -> str:
        query = f"limit={size}&page={page}" if size != 30 else f"page={page}"   # 30 is the shops' default
        return f"{self.base_url}{path}?{query}"

    async def _fetch_page(self, path: str, page: int, size: int) -> list[dict]:
        await asyncio.sleep(REQUEST_GAP)
        url = self._page_url(path, page, size)   # rules can depend on the part after "?"
        await self._fetch_robots()
        if not self._is_allowed(url):
            raise PermissionError(f"robots.txt disallows {url}")
        for wait in (60, None):
            async with httpx.AsyncClient(timeout=30.0, follow_redirects=True) as client:
                resp = await client.get(url, headers={"User-Agent": self.user_agent})
            if resp.status_code != 429:
                resp.raise_for_status()
                return resp.json().get("products", [])
            retry_after = resp.headers.get("Retry-After", "")
            if retry_after.isdigit() and int(retry_after) > 60:
                break   # asked to stay away longer than a run lasts
            if wait:
                await asyncio.sleep(int(retry_after) if retry_after.isdigit() else wait)
        raise RateLimited(url)

    def parse_products(
        self, products: list[dict], sections: dict[int, str | None] | None = None
    ) -> list[RawListing]:
        listings: list[RawListing] = []
        seen_names: set[str] = set()
        per_type: dict[str, int] = {}

        for product in products:
            section = (sections or {}).get(product["id"])
            listing = self._parse_product(product, section)
            if not listing:
                continue
            # Colourways are separate products ("Crew - Navy", "Crew | Rose")
            name = re.split(r"\s+[-–—|~/]\s+|\s+in\s+", listing.title)[0].lower()
            garment = listing.extra["tags"]["type"]
            name = f"{listing.extra['gender']}:{name}"
            if name in seen_names or per_type.get(garment, 0) >= MAX_PER_TYPE:
                continue
            seen_names.add(name)
            per_type[garment] = per_type.get(garment, 0) + 1
            listings.append(listing)
            if len(listings) >= MAX_LISTINGS_PER_STORE:
                break
        return listings

    def _parse_product(self, product: dict, section: str | None = None) -> RawListing | None:
        title = (product.get("title") or "").strip()
        product_type = product.get("product_type") or ""
        images = [i for i in product.get("images") or [] if i.get("src")]
        variants = [v for v in product.get("variants") or [] if v.get("available")]
        if not title or not images or not variants:
            return None
        if is_excluded(f"{title} {product_type}"):
            return None
        garment = classify_type(title, product_type)
        if garment in (None, "shirt"):   # "Tippy Top" jeans read as a top
            tags = product.get("tags") or []
            tags = tags.split(",") if isinstance(tags, str) else tags
            garment = bottoms_from_tags(tags) or garment
        if not garment:
            return None
        try:
            price = float(variants[0]["price"])
        except (KeyError, TypeError, ValueError):
            return None
        if price <= 0:
            return None

        options = " ".join(str(variants[0].get(f"option{n}") or "") for n in (1, 2, 3))
        fit = _FITS.search(title)
        published = product.get("published_at")

        return RawListing(
            source=self.source,
            source_id=str(product["id"]),
            url=f"{self.base_url}/products/{product['handle']}",
            title=title,
            price=price,
            currency="USD",
            brand=self.store.brand,
            category=garment,
            condition="new",
            images=[resized(i["src"]) for i in images[:6]],
            listed_at=datetime.fromisoformat(published) if published else None,
            extra={
                "gender": detect_gender(product, section, self.store.sells),
                "tags": {
                    "type": garment,
                    "aesthetic": list(self.store.aesthetics),
                    "color_primary": detect_color(title, options),
                    "brand_tier": self.store.tier,
                    "fit": fit.group(1).lower() if fit else None,
                },
            },
        )


def look_fields(listing: RawListing, quality: float) -> dict:
    """Swipe-deck fields shared by every look built from a listing."""
    tags = listing.extra["tags"]
    # Feeds leave the style to be worked out from photos at the end of the import
    primary, *secondary = tags["aesthetic"] or [None]
    return {
        "source_url": listing.url,
        "source_type": "brand_store",
        "completeness_score": 1.0,
        "tags": {
            "aesthetic_primary": primary,
            "aesthetic_secondary": secondary,
            "aesthetic_blend": {primary: 0.9, **{a: 0.4 for a in secondary}} if primary else {},
            "color_palette": [tags["color_primary"]] if tags["color_primary"] else [],
            "fits": [tags["fit"]] if tags["fit"] else [],
            "item_types": [tags["type"]],
            "brand_tier_dominant": tags["brand_tier"],
            "brands": [listing.brand],
            "price_tier": _price_tier(listing.price),
            "image_quality_score": round(quality, 3),
        },
    }
