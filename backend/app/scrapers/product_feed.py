"""
Product feeds — catalogues that brands and affiliate networks supply to partners.

Reads the formats networks such as Awin, CJ, Rakuten and Impact export, and the
Google Shopping format most shops can produce: CSV, TSV, pipe-delimited or XML,
plain or compressed. Feeds are listed in FEEDS_FILE (see feeds.example.json).

Feed links usually contain a private key, so they are never logged.
"""
import csv
import gzip
import io
import json
import logging
import re
import tempfile
import zipfile
from collections import Counter
from collections.abc import Iterator
from dataclasses import dataclass
from datetime import datetime, timezone
from pathlib import Path
from xml.etree import ElementTree

import httpx

from app.core.config import settings
from app.scrapers.base import RawListing
from app.scrapers.brand_stores import (
    _FITS,
    classify_type,
    detect_color,
    detect_gender,
    is_excluded,
)

logger = logging.getLogger(__name__)
logging.getLogger("httpx").setLevel(logging.WARNING)   # it logs full URLs, keys included

MAX_DOWNLOAD = 1_000_000_000     # bytes
MAX_PER_BRAND_TYPE = 80          # keeps one brand's T-shirts from filling a feed's share
SOURCE_PREFIX = "feed:"

# Column names differ by network; first one present wins
_COLUMNS = {
    "id": ("aw_product_id", "id", "catalog_item_id", "product_id", "merchant_product_id", "sku"),
    "group": ("item_group_id", "parent_product_id", "parent_sku", "merchant_product_parent_id"),
    "title": ("product_name", "title", "name"),
    "link": ("aw_deep_link", "link", "buy_url", "click_url", "product_url", "url"),
    "image": ("merchant_image_url", "image_link", "large_image", "image_url", "imageurl", "aw_image_url"),
    "more_images": ("additional_image_link", "alternate_image", "alternate_image_urls"),
    "sale_price": ("sale_price", "saleprice"),
    "price": ("search_price", "current_price", "price", "store_price"),
    "currency": ("currency", "currency_code"),
    "brand": ("brand_name", "brand", "manufacturer", "manufacturer_name"),
    "type": ("product_type", "merchant_category", "merchant_product_category_path", "category_name",
             "category", "google_product_category"),
    "gender": ("gender", "fashion:suitable_for", "suitable_for"),
    "age": ("age_group",),
    "color": ("color", "colour", "fashion:colour"),
    "stock": ("availability", "in_stock", "stock_status", "stock_availability"),
    "description": ("description", "product_short_description"),
}
_OUT_OF_STOCK = {"0", "no", "false", "n", "out of stock", "out_of_stock", "outofstock", "discontinued"}
_KIDS = {"kids", "toddler", "infant", "newborn", "child", "children"}


@dataclass(frozen=True)
class Feed:
    slug: str
    url: str                         # link, or a file path relative to FEEDS_FILE
    sells: str = "unisex"            # men | women | unisex, when a product doesn't say
    tier: str = "contemporary"
    aesthetics: tuple[str, ...] = ()  # only for single-style brands; otherwise photos decide
    brand: str | None = None         # when the feed has no brand column
    max_items: int = 5000

    @property
    def source(self) -> str:
        return f"{SOURCE_PREFIX}{self.slug}"


class FeedError(Exception):
    """Message is safe to log: it never includes the feed's link."""


def load_feeds() -> list[Feed]:
    path = Path(settings.FEEDS_FILE)
    if not path.exists():
        return []
    feeds = []
    for entry in json.loads(path.read_text()):
        entry["aesthetics"] = tuple(entry.get("aesthetics", ()))
        feed = Feed(**entry)
        if not re.fullmatch(r"[a-z0-9-]{1,40}", feed.slug):
            raise FeedError(f"Feed slug {feed.slug!r} must be lowercase letters, digits and dashes")
        feeds.append(feed)
    if len({f.slug for f in feeds}) != len(feeds):
        raise FeedError("Two feeds share a slug")
    return feeds


# ── Reading ───────────────────────────────────────────────────────────────

def _key(name: str) -> str:
    name = re.sub(r"^\{.*\}|^g:", "", name.strip().lower())
    return re.sub(r"[\s-]+", "_", name)


def _open_text(path: Path) -> io.TextIOBase:
    with path.open("rb") as f:
        magic = f.read(2)
    if magic == b"\x1f\x8b":
        raw = gzip.open(path, "rb")
    elif magic == b"PK":
        archive = zipfile.ZipFile(path)
        files = [i for i in archive.infolist() if not i.is_dir()]
        if not files:
            raise FeedError("the zip file is empty")
        raw = archive.open(max(files, key=lambda i: i.file_size))
    else:
        raw = path.open("rb")
    return io.TextIOWrapper(raw, encoding="utf-8-sig", errors="replace", newline="")


def _read_xml(text: io.TextIOBase) -> Iterator[dict[str, str]]:
    for _, element in ElementTree.iterparse(text.buffer):
        if _key(element.tag) not in ("item", "entry", "product"):
            continue
        row: dict[str, str] = {}
        for child in element:
            value = (child.text or child.get("href") or "").strip()
            name = _key(child.tag)
            row[name] = f"{row[name]},{value}" if name in row else value   # repeated image tags
        element.clear()
        yield row


def _read_csv(text: io.TextIOBase) -> Iterator[dict[str, str]]:
    csv.field_size_limit(10_000_000)
    header = text.readline()
    delimiter = max("\t|,;", key=header.count)
    names = [_key(n) for n in next(csv.reader([header], delimiter=delimiter))]
    for values in csv.reader(text, delimiter=delimiter):
        yield dict(zip(names, values))


def read_rows(path: Path) -> Iterator[dict[str, str]]:
    with _open_text(path) as text:
        start = text.read(200).lstrip()
    with _open_text(path) as text:
        yield from _read_xml(text) if start.startswith("<") else _read_csv(text)


# ── Rows to listings ──────────────────────────────────────────────────────

def _get(row: dict[str, str], field: str) -> str:
    for name in _COLUMNS[field]:
        if value := (row.get(name) or "").strip():
            return value
    return ""


def parse_price(text: str) -> tuple[float | None, str | None]:
    """'1,299.00 USD' -> (1299.0, 'USD'). The currency is None when not stated."""
    currency = re.search(r"\b[A-Z]{3}\b", text)
    number = re.sub(r"[^\d.,]", "", text)
    if re.search(r",\d{1,2}$", number):          # 1.299,00
        number = number.replace(".", "").replace(",", ".")
    try:
        return float(number.replace(",", "")), currency.group() if currency else None
    except ValueError:
        return None, None


def _images(row: dict[str, str]) -> list[str]:
    found = [_get(row, "image")] + re.split(r"[,|]\s*(?=https?://)", _get(row, "more_images"))
    return list(dict.fromkeys(u.strip() for u in found if re.match(r"https?://", u.strip())))[:6]


def parse_row(row: dict[str, str], feed: Feed) -> RawListing | None:
    title, link, images = _get(row, "title"), _get(row, "link"), _images(row)
    source_id, brand = _get(row, "id"), feed.brand or _get(row, "brand")
    if not (title and images and source_id and brand and re.match(r"https?://", link)):
        return None
    if _get(row, "stock").lower() in _OUT_OF_STOCK or _get(row, "age").lower() in _KIDS:
        return None
    category = _get(row, "type")
    # Networks give a path; its last step is the specific part
    specific = re.split(r"\s*[>/|]\s*", category)[-1]
    if is_excluded(f"{title} {category}"):
        return None
    garment = classify_type(title, specific) or classify_type(category)
    if not garment:
        return None

    full, currency = parse_price(_get(row, "price"))
    sale, _ = parse_price(_get(row, "sale_price"))
    price = sale if sale else full
    currency = (_get(row, "currency") or currency or "USD").upper()
    if not price or currency != "USD":   # the site shows and filters by dollars
        return None

    fit = _FITS.search(title)
    return RawListing(
        source=feed.source,
        source_id=source_id[:255],
        url=link,
        title=title,
        price=price,
        currency=currency,
        brand=brand[:255],
        category=garment,
        condition="new",
        images=images,
        listed_at=datetime.now(timezone.utc),
        extra={
            "group": _get(row, "group"),
            "gender": detect_gender(
                {"title": title, "product_type": category, "handle": "", "tags": [_get(row, "gender")],
                 "body_html": _get(row, "description")},
                None, feed.sells,
            ),
            "tags": {
                "type": garment,
                "aesthetic": list(feed.aesthetics),
                "color_primary": detect_color(_get(row, "color"), title),
                "brand_tier": feed.tier,
                "fit": fit.group(1).lower() if fit else None,
            },
        },
    )


def parse_rows(rows: Iterator[dict[str, str]], feed: Feed) -> list[RawListing]:
    """One listing per product: feeds repeat a product for every size and colour."""
    listings: list[RawListing] = []
    seen: set = set()
    per_type: Counter = Counter()
    for row in rows:
        listing = parse_row(row, feed)
        if listing is None:
            continue
        brand, garment = listing.brand.lower(), listing.category
        name = re.split(r"\s+[-–—|~/]\s+|\s+in\s+|,", listing.title)[0].lower()
        keys = {(brand, listing.extra["gender"], name), listing.source_id}
        if group := listing.extra["group"]:
            keys.add((brand, group))
        if keys & seen or per_type[brand, garment] >= MAX_PER_BRAND_TYPE:
            continue
        seen |= keys
        per_type[brand, garment] += 1
        listings.append(listing)
        if len(listings) >= feed.max_items:
            break
    return listings


async def fetch_feed(feed: Feed) -> list[RawListing]:
    if "://" not in feed.url:
        return parse_rows(read_rows(Path(settings.FEEDS_FILE).parent / feed.url), feed)
    with tempfile.NamedTemporaryFile() as file:
        try:
            async with httpx.AsyncClient(timeout=120.0, follow_redirects=True) as client:
                async with client.stream("GET", feed.url) as resp:
                    if resp.status_code != 200:
                        raise FeedError(f"the network answered {resp.status_code}")
                    size = 0
                    async for chunk in resp.aiter_bytes():
                        size += len(chunk)
                        if size > MAX_DOWNLOAD:
                            raise FeedError("the file is larger than 1 GB")
                        file.write(chunk)
        except httpx.HTTPError as e:
            raise FeedError(f"download failed ({type(e).__name__})") from None
        file.flush()
        return parse_rows(read_rows(Path(file.name)), feed)
