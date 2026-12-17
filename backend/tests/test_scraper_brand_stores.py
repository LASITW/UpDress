"""Unit tests for the brand store catalogue and the block-page guard."""
from unittest.mock import AsyncMock

import httpx
import pytest
from protego import Protego

from app.scrapers.base import RawListing
from app.scrapers.brand_stores import (
    BrandStoreScraper,
    RateLimited,
    Store,
    classify_type,
    detect_gender,
    resized,
)
from app.scrapers.tasks import _ingest_listing

STORE = Store("acme", "acme.test", "Acme", "streetwear", ("streetwear", "vintage"), "unisex")


def make_product(**overrides) -> dict:
    return {
        "id": 1,
        "title": "Relaxed Hoodie - Navy",
        "handle": "relaxed-hoodie",
        "product_type": "Fleece",
        "published_at": "2026-12-01T10:00:00-05:00",
        "variants": [{"price": "120.00", "available": True, "option1": "M"}],
        "images": [
            {"src": "https://cdn.shopify.com/a.jpg?v=1", "width": 800, "height": 1000},
            {"src": "https://cdn.test/b.jpg?v=1", "width": 800, "height": 1000},
        ],
        **overrides,
    }


def parse(*products):
    return BrandStoreScraper(STORE).parse_products(list(products))


def test_parses_product():
    [listing] = parse(make_product())
    assert listing.url == "https://acme.test/products/relaxed-hoodie"
    assert listing.price == 120.0
    assert listing.images[0] == "https://cdn.shopify.com/a.jpg?v=1&width=900"
    assert listing.extra["tags"]["type"] == "hoodie"
    assert listing.extra["tags"]["color_primary"] == "navy"
    assert listing.extra["tags"]["fit"] == "relaxed"


@pytest.mark.parametrize("overrides", [
    {"images": []},
    {"variants": [{"price": "120.00", "available": False}]},
    {"title": "Kids Hoodie"},
    {"title": "Velvet Christmas Tree Skirt"},
    {"title": "Eye Jacket Redux Sunglasses"},
    {"title": "Soy Candle", "product_type": "Home"},
])
def test_skips_unsuitable_products(overrides):
    assert parse(make_product(**overrides)) == []


def test_collapses_colourways():
    assert len(parse(make_product(), make_product(id=2, title="Relaxed Hoodie - Red"))) == 1


@pytest.mark.parametrize("title,expected", [
    ("Oxford Shirt", "shirt"),
    ("Logo T-Shirt", "t-shirt"),
    ("Cap Sleeve Tee", "t-shirt"),
    ("Pleated Trouser", "trousers"),
    ("Shirt Dress", "dress"),
])
def test_classify_type(title, expected):
    assert classify_type(title) == expected


@pytest.mark.parametrize("overrides,section,expected", [
    ({"title": "Women's Hoodie"}, "men", "women"),
    ({"tags": ["Mens", "new"]}, None, "men"),
    ({"tags": ["male", "Grey"]}, None, "men"),
    ({"title": "Invisible Woman Hoodie"}, "men", "men"),
    ({"tags": ["mens", "womens"]}, None, "unisex"),
    ({}, "women", "women"),
    ({"body_html": "<p>Women\u2019s hoodie in navy</p>"}, None, "women"),
    ({"tags": ["menswear-edit"]}, None, "unisex"),
    ({}, None, "unisex"),
])
def test_detect_gender(overrides, section, expected):
    assert detect_gender(make_product(**overrides), section, "unisex") == expected


def test_same_name_kept_for_each_gender():
    listings = parse(
        make_product(title="Men's Hoodie - Navy"), make_product(id=2, title="Women's Hoodie - Navy")
    )
    assert [l.extra["gender"] for l in listings] == ["men", "women"]


def test_resized_replaces_existing_width():
    assert resized("https://cdn.shopify.com/a.jpg?v=1&width=900", 256) == "https://cdn.shopify.com/a.jpg?v=1&width=256"


@pytest.mark.parametrize("retry_after, waited", [("120", False), ("20", True)])
async def test_rate_limit_stops_the_scraper(monkeypatch, retry_after, waited):
    """A short wait is worth one retry; a long one is left for a later run."""
    scraper = BrandStoreScraper(STORE)
    scraper._robots_fetched = True
    waits = []

    async def sleep(seconds):
        waits.append(seconds)

    async def get(self, url, **kwargs):
        return httpx.Response(429, headers={"Retry-After": retry_after}, request=httpx.Request("GET", url))

    monkeypatch.setattr("app.scrapers.brand_stores.asyncio.sleep", sleep)
    monkeypatch.setattr(httpx.AsyncClient, "get", get)
    with pytest.raises(RateLimited):
        await scraper.scrape_listings()
    assert (int(retry_after) in waits) == waited


@pytest.mark.asyncio
@pytest.mark.parametrize("title,images", [
    ("Sorry, not authorized", ["https://x.test/a.jpg"]),
    ("www.grailed.com", []),
    ("Real Jacket", []),
])
async def test_ingest_rejects_block_pages(title, images):
    db = AsyncMock()
    raw = RawListing(source="depop", source_id="1", url="https://x.test", title=title, images=images)
    assert await _ingest_listing(db, raw) is None
    db.execute.assert_not_called()


@pytest.mark.parametrize("tags,expected", [
    (["Class: Bottoms", "Fabric: Denim"], "jeans"),
    (["Class: Bottoms", "Fabric: Twill"], "trousers"),
    (["Class: Tops", "Fabric: Denim"], None),
])
def test_bottoms_are_read_from_tags(tags, expected):
    from app.scrapers.brand_stores import bottoms_from_tags
    assert bottoms_from_tags(tags) == expected


@pytest.mark.parametrize("title,expected", [
    ("Poplin Dress Shirt", "shirt"),
    ("Wool Dress Pants", "trousers"),
    ("Coastal Merino Quarter Zip", "sweater"),
    ("Linen Mini Dress", "dress"),
])
def test_dress_shirts_are_not_dresses(title, expected):
    from app.scrapers.brand_stores import classify_type
    assert classify_type(title, "Dress Shirts") == expected


def test_womenswear_copy_citing_menswear_stays_womens():
    from app.scrapers.brand_stores import detect_gender
    skirt = {"title": "Maxi Skirt", "body_html": "Cut from a men's suiting wool."}
    assert detect_gender(skirt, None, "women") == "women"
    assert detect_gender(skirt, None, "unisex") == "men"


@pytest.mark.parametrize("rules, asked", [
    ("", ["limit=250&page=1"]),
    ("Disallow: *?limit*", ["page=1", "page=2"]),
    ("Disallow: /products.json", []),
])
async def test_robots_rules_apply_to_the_exact_address(monkeypatch, rules, asked):
    """Princess Polly allows /products.json but not /products.json?limit=..."""
    scraper = BrandStoreScraper(STORE)
    scraper._robots, scraper._robots_fetched = Protego.parse(f"User-agent: *\n{rules}\n"), True
    seen = []

    async def sleep(seconds):
        pass

    async def get(self, url, **kwargs):
        seen.append(url.split("?")[1])
        full = len(seen) == 1 and "limit" not in url
        products = [make_product(id=i, title=f"Hoodie {i}") for i in range(30 if full else 1)]
        return httpx.Response(200, json={"products": products}, request=httpx.Request("GET", url))

    monkeypatch.setattr("app.scrapers.brand_stores.asyncio.sleep", sleep)
    monkeypatch.setattr(httpx.AsyncClient, "get", get)
    if asked:
        await scraper.scrape_listings()
    else:
        with pytest.raises(PermissionError):
            await scraper.scrape_listings()
    assert seen == asked
