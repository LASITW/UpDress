"""
BaseScraper — shared behaviour for all scrapers:
- Token-bucket rate limiting (per domain)
- Retry with exponential backoff (max 3 attempts)
- robots.txt compliance
- SHA-256 deduplication check against DB
- Structured logging
"""
import asyncio
import hashlib
import time
import logging
from abc import ABC, abstractmethod
from dataclasses import dataclass, field
from datetime import datetime, timezone
from typing import Any

import httpx
from tenacity import retry, stop_after_attempt, wait_exponential, retry_if_exception_type
from robotexclusionrulesparser import RobotExclusionRulesParser

from app.core.config import settings

logger = logging.getLogger(__name__)


@dataclass
class RawListing:
    source: str
    source_id: str
    url: str
    title: str
    description: str | None = None
    price: float | None = None
    currency: str = "USD"
    brand: str | None = None
    category: str | None = None
    condition: str | None = None
    images: list[str] = field(default_factory=list)
    seller_id: str | None = None
    listed_at: datetime | None = None
    scraped_at: datetime = field(default_factory=lambda: datetime.now(timezone.utc))
    extra: dict[str, Any] = field(default_factory=dict)


@dataclass
class RawOutfit:
    source_url: str
    source_type: str
    image_url: str
    product_urls: list[str] = field(default_factory=list)
    caption: str | None = None
    extra: dict[str, Any] = field(default_factory=dict)


class TokenBucket:
    """Simple token-bucket rate limiter."""
    def __init__(self, rps: float):
        self.rps = rps
        self._tokens = rps
        self._last = time.monotonic()

    async def acquire(self):
        now = time.monotonic()
        elapsed = now - self._last
        self._tokens = min(self.rps, self._tokens + elapsed * self.rps)
        self._last = now
        if self._tokens >= 1:
            self._tokens -= 1
        else:
            wait = (1 - self._tokens) / self.rps
            await asyncio.sleep(wait)
            self._tokens = 0


def listing_dedup_key(source: str, source_id: str) -> str:
    return hashlib.sha256(f"{source}:{source_id}".encode()).hexdigest()


class BaseScraper(ABC):
    source: str = ""
    base_url: str = ""
    rps: float = settings.DEFAULT_RPS
    user_agent: str = "UpDressBot/1.0 (+https://github.com/LASITW/UpDress)"

    def __init__(self):
        self._bucket = TokenBucket(self.rps)
        self._robots: RobotExclusionRulesParser | None = None
        self._robots_fetched = False

    async def _fetch_robots(self):
        if self._robots_fetched:
            return
        self._robots_fetched = True
        robots_url = f"{self.base_url}/robots.txt"
        try:
            async with httpx.AsyncClient(timeout=10.0) as client:
                resp = await client.get(robots_url, headers={"User-Agent": self.user_agent})
                parser = RobotExclusionRulesParser()
                parser.parse(resp.text)
                self._robots = parser
        except Exception:
            self._robots = None

    def _is_allowed(self, url: str) -> bool:
        if self._robots is None:
            return True
        return self._robots.is_allowed(self.user_agent, url)

    @retry(
        stop=stop_after_attempt(settings.MAX_RETRIES),
        wait=wait_exponential(multiplier=1, min=2, max=30),
        retry=retry_if_exception_type((httpx.HTTPError, httpx.TimeoutException)),
    )
    async def _get(self, url: str, **kwargs) -> httpx.Response:
        await self._fetch_robots()
        if not self._is_allowed(url):
            logger.warning(f"robots.txt disallows {url}, skipping")
            raise PermissionError(f"robots.txt disallows {url}")
        await self._bucket.acquire()
        async with httpx.AsyncClient(timeout=20.0) as client:
            resp = await client.get(
                url,
                headers={"User-Agent": self.user_agent},
                **kwargs,
            )
            resp.raise_for_status()
            return resp

    @abstractmethod
    async def scrape_listings(self) -> list[RawListing]:
        """Scrape and return raw listing records."""

    @abstractmethod
    async def scrape_outfits(self) -> list[RawOutfit]:
        """Scrape and return raw outfit records."""
