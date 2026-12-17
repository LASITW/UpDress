"""Product feeds: the formats networks export, and what is kept from them."""
import gzip
import json
import zipfile

import httpx
import pytest

from app.core.config import settings
from app.scrapers import product_feed
from app.scrapers.product_feed import Feed, FeedError, fetch_feed, load_feeds, parse_price, parse_rows, read_rows

FEED = Feed(slug="net", url="feed.csv")

GOOGLE_XML = """<?xml version="1.0"?>
<rss version="2.0" xmlns:g="http://base.google.com/ns/1.0"><channel>
<item><g:id>A1</g:id><g:title>Linen Camp Shirt</g:title><g:link>https://shop.test/a1</g:link>
<g:image_link>https://img.test/a1.jpg</g:image_link>
<g:additional_image_link>https://img.test/a1-b.jpg</g:additional_image_link>
<g:additional_image_link>https://img.test/a1-c.jpg</g:additional_image_link>
<g:price>80.00 USD</g:price><g:sale_price>60.00 USD</g:sale_price><g:brand>Acme</g:brand>
<g:gender>male</g:gender><g:color>Navy</g:color><g:availability>in stock</g:availability></item>
</channel></rss>"""

AWIN_CSV = (
    "aw_product_id,product_name,aw_deep_link,merchant_image_url,search_price,currency,brand_name,merchant_category,Fashion:suitable_for,in_stock\n"
    '77,"Wool Coat, Long",https://awin.test/77,https://img.test/77.jpg,240.00,USD,Beta,Women > Outerwear > Coats,Female,1\n'
)


def row(**changes):
    return {
        "id": "1", "title": "Cotton Tee", "link": "https://shop.test/1", "image_link": "https://img.test/1.jpg",
        "price": "30.00 USD", "brand": "Acme", "gender": "female", **changes,
    }


def test_google_xml(tmp_path):
    path = tmp_path / "feed.xml"
    path.write_text(GOOGLE_XML)
    [item] = parse_rows(read_rows(path), FEED)
    assert (item.source, item.brand, item.price, item.category) == ("feed:net", "Acme", 60.0, "shirt")
    assert item.extra["gender"] == "men"
    assert item.extra["tags"]["color_primary"] == "navy"
    assert item.images == ["https://img.test/a1.jpg", "https://img.test/a1-b.jpg", "https://img.test/a1-c.jpg"]


@pytest.mark.parametrize("pack", ["plain", "gzip", "zip"])
def test_awin_csv_plain_or_compressed(tmp_path, pack):
    path = tmp_path / "feed"
    if pack == "plain":
        path.write_text(AWIN_CSV)
    elif pack == "gzip":
        path.write_bytes(gzip.compress(AWIN_CSV.encode()))
    else:
        with zipfile.ZipFile(path, "w") as z:
            z.writestr("feed.csv", AWIN_CSV)
    [item] = parse_rows(read_rows(path), FEED)
    assert (item.title, item.category, item.extra["gender"]) == ("Wool Coat, Long", "coat", "women")


def test_tab_and_pipe_files(tmp_path):
    for delimiter in "\t|":
        path = tmp_path / "feed.txt"
        path.write_text("\n".join(delimiter.join(line) for line in (row().keys(), row().values())))
        assert len(parse_rows(read_rows(path), FEED)) == 1


@pytest.mark.parametrize("changes", [
    {"availability": "out of stock"}, {"in_stock": "0"}, {"age_group": "kids"}, {"image_link": ""},
    {"link": "javascript:alert(1)"}, {"price": "30.00 EUR"}, {"price": ""}, {"title": "Scented Candle"}, {"brand": ""},
])
def test_unusable_rows_are_dropped(changes):
    assert parse_rows([row(**changes)], FEED) == []


def test_sizes_and_colours_become_one_listing():
    rows = [row(id=str(n), item_group_id="g1", title=f"Cotton Tee - {c}") for n, c in enumerate(["Red", "Blue", "Red"])]
    assert len(parse_rows(rows, FEED)) == 1


def test_one_brand_cannot_fill_a_feed(monkeypatch):
    monkeypatch.setattr(product_feed, "MAX_PER_BRAND_TYPE", 3)
    rows = [row(id=str(n), title=f"Tee {n}") for n in range(10)]
    rows += [row(id="x", title="Other Tee", brand="Beta")]
    assert [i.brand for i in parse_rows(rows, FEED)] == ["Acme"] * 3 + ["Beta"]


def test_item_limit():
    rows = [row(id=str(n), title=f"Tee {n}", brand=f"B{n}") for n in range(10)]
    assert len(parse_rows(rows, Feed(slug="net", url="x", max_items=4))) == 4


@pytest.mark.parametrize("text,expected", [
    ("1,299.00 USD", (1299.0, "USD")), ("USD 49.99", (49.99, "USD")), ("1.299,00 EUR", (1299.0, "EUR")),
    ("$1,299", (1299.0, None)), ("", (None, None)),
])
def test_prices(text, expected):
    assert parse_price(text) == expected


def test_feed_list(tmp_path, monkeypatch):
    path = tmp_path / "feeds.json"
    monkeypatch.setattr(settings, "FEEDS_FILE", str(path))
    assert load_feeds() == []
    path.write_text(json.dumps([{"slug": "a", "url": "x"}, {"slug": "a", "url": "y"}]))
    with pytest.raises(FeedError):
        load_feeds()


async def test_errors_never_reveal_the_link(monkeypatch):
    secret = "https://network.test/feed?apikey=SECRET"
    real = httpx.AsyncClient
    for handler in (lambda r: httpx.Response(403), lambda r: (_ for _ in ()).throw(httpx.ConnectError("SECRET", request=r))):
        monkeypatch.setattr(httpx, "AsyncClient", lambda h=handler, **kw: real(transport=httpx.MockTransport(h)))
        with pytest.raises(FeedError) as error:
            await fetch_feed(Feed(slug="net", url=secret))
        assert "SECRET" not in str(error.value) and error.value.__cause__ is None
