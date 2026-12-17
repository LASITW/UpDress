"""
Upkeep against a real, empty Postgres. Skipped unless TEST_DATABASE_URL is set:

  ./scripts/dev.sh test-db
"""
import os
import uuid
from datetime import datetime, timedelta, timezone
from types import SimpleNamespace

import numpy as np
import pytest
from sqlalchemy import func, select, text
from sqlalchemy.ext.asyncio import async_sessionmaker, create_async_engine
from sqlalchemy.pool import NullPool

from app.db.base import Base
from app.models.brand import ScrapeJob
from app.models.listing import Listing
from app.models.outfit import Outfit
from app.models.session import Session
from app.models.submission import Report
from app.models.swipe import Bookmark, Swipe
from app.scrapers.base import RawListing
from app.scrapers.brand_stores import RateLimited
from app.services import catalog, reports, upkeep

URL = os.environ.get("TEST_DATABASE_URL")
pytestmark = pytest.mark.skipif(not URL, reason="needs TEST_DATABASE_URL")
NOW = datetime.now(timezone.utc)


@pytest.fixture
async def db(monkeypatch):
    assert URL.rsplit("/", 1)[-1].endswith("_test"), "these tests empty the database they use"
    maker = async_sessionmaker(create_async_engine(URL, poolclass=NullPool), expire_on_commit=False)
    for module in (catalog, reports, upkeep):
        monkeypatch.setattr(module, "AsyncSessionLocal", maker)
    async with maker() as session:
        await session.execute(text("TRUNCATE " + ", ".join(f'"{t}"' for t in Base.metadata.tables) + " CASCADE"))
        await session.commit()
        yield session


def product(n: int, brand: str = "Acme", source: str = "acme") -> RawListing:
    return RawListing(
        source=source, source_id=str(n), url=f"https://acme.test/{n}", title=f"Wool coat {n}", price=90.0, brand=brand,
        category="coat", condition="new", images=[f"https://acme.test/{n}.jpg"], listed_at=NOW,
        extra={"gender": "women", "tags": {"type": "coat", "aesthetic": ["minimalist"], "color_primary": "black",
                                           "brand_tier": "designer", "fit": None}},
    )


async def fake_photos(raws):
    def vector(r):
        return catalog.local_clip.unit(np.random.default_rng(int(r.source_id)).normal(size=512))
    return {r.source_id: {"vector": vector(r), "look": {
        "image_url": r.images[0], "vector": vector(r), "quality": 0.8, "gender": "women"}} for r in raws}


@pytest.fixture
def shops(db, monkeypatch):
    """Set what each shop returns; an exception is raised instead."""
    shelves: dict[str, object] = {}
    visits: list[str] = []

    def source(slug):
        async def fetch():
            visits.append(slug)
            if isinstance(shelves[slug], Exception):
                raise shelves[slug]
            return shelves[slug]
        return slug, slug.title(), fetch

    monkeypatch.setattr(catalog, "_sources", lambda: [source(s) for s in shelves])
    monkeypatch.setattr(catalog, "_analyse_photos", fake_photos)
    return shelves, visits


async def count(db, model, *where) -> int:
    return await db.scalar(select(func.count()).select_from(model).where(*where))


# ── Importing in turns ────────────────────────────────────────────────────

async def test_a_refreshed_source_is_not_visited_again_the_same_day(db, shops):
    shelves, visits = shops
    shelves["acme"] = [product(1), product(2)]
    assert await catalog.refresh_catalog(only_due=True) == (2, 2)
    assert await catalog.refresh_catalog(only_due=True) == (0, 0)
    assert visits == ["acme"]


async def test_one_broken_source_is_recorded_retried_and_does_not_stop_the_rest(db, shops):
    shelves, visits = shops
    shelves["broken"] = RuntimeError("https://feed.test/?key=secret")
    shelves["acme"] = [product(1)]
    await catalog.refresh_catalog(only_due=True)
    job = await db.scalar(select(ScrapeJob).where(ScrapeJob.source == "broken"))
    assert job.status == "failed" and "secret" not in str(job.errors)

    shelves["broken"] = [product(9, "Broken", "broken")]
    await catalog.refresh_catalog(only_due=True)
    assert visits == ["broken", "acme", "broken"]
    assert await count(db, Listing) == 2


async def test_a_turn_stops_at_its_limit_and_the_next_one_finishes(db, shops, monkeypatch):
    shelves, _ = shops
    shelves["acme"] = [product(n) for n in range(5)]
    monkeypatch.setattr(catalog, "BATCH", 2)
    clock = iter([0, 1, 1, 99] + [99] * 20)   # start, source, first batch, then out of time
    monkeypatch.setattr(catalog, "time", SimpleNamespace(monotonic=lambda: next(clock)))
    await catalog.refresh_catalog(only_due=True, seconds=10)
    assert await count(db, Listing) == 2
    assert await count(db, ScrapeJob, ScrapeJob.status == "partial") == 1

    monkeypatch.setattr(catalog, "time", SimpleNamespace(monotonic=lambda: 0))
    await catalog.refresh_catalog(only_due=True, seconds=10)
    assert await count(db, Listing) == 5


async def test_a_source_that_kills_the_run_goes_to_the_back(db, shops):
    shelves, visits = shops
    shelves["hangs"], shelves["acme"] = [product(8, "Hangs", "hangs")], [product(1)]
    db.add(ScrapeJob(source="hangs", status="running", started_at=NOW - timedelta(minutes=30)))
    await db.commit()
    await catalog.refresh_catalog(only_due=True)
    assert visits == ["acme", "hangs"]


async def test_rate_limiting_ends_the_turn(db, shops):
    shelves, visits = shops
    shelves["limited"], shelves["acme"] = RateLimited("x"), [product(1)]
    with pytest.raises(RuntimeError):
        await catalog.refresh_catalog(only_due=True)
    assert visits == ["limited"]


async def test_two_refreshes_never_overlap(db, shops):
    shelves, visits = shops
    shelves["acme"] = [product(1)]
    await db.execute(text("SELECT pg_advisory_xact_lock(:id)"), {"id": catalog._LOCK_ID})
    assert await catalog.refresh_catalog() == (0, 0)
    assert visits == []


# ── Taking a brand down ───────────────────────────────────────────────────

async def test_a_hidden_brand_stays_hidden_after_the_next_import(db, shops):
    shelves, _ = shops
    shelves["acme"], shelves["other"] = [product(1)], [product(2, "Other", "other")]
    await catalog.refresh_catalog()
    assert await reports.hide_brand("ACME") == 1
    await catalog.refresh_catalog()
    assert (await db.scalars(select(Listing.brand).where(Listing.available.is_(True)))).all() == ["Other"]
    assert await count(db, Outfit, Outfit.available.is_(True)) == 1

    await reports.show_brand("acme")
    await catalog.refresh_catalog()
    assert await count(db, Listing, Listing.available.is_(True)) == 2


# ── Backup, tidying and checks ────────────────────────────────────────────

async def someone(db, idle_days: int = 0) -> Session:
    session = Session(session_id=uuid.uuid4(), preference_vector={"aesthetic": {"minimalist": 0.5}}, vibes=["y2k"],
                      last_active=NOW - timedelta(days=idle_days))
    db.add(session)
    await db.flush()
    db.add(Swipe(session_id=session.session_id, outfit_id=await db.scalar(select(Outfit.id).limit(1)),
                 direction="right", event_type="swipe"))
    db.add(Bookmark(session_id=session.session_id, listing_id=await db.scalar(select(Listing.id).limit(1))))
    await db.commit()
    return session


async def test_backup_restores_everything_and_the_next_import_rebuilds_vectors(db, shops):
    shelves, _ = shops
    shelves["acme"] = [product(1), product(2)]
    await catalog.refresh_catalog()
    person = await someone(db)
    tables = list(Base.metadata.tables)
    before = {t: await db.scalar(text(f'SELECT count(*) FROM "{t}"')) for t in tables}
    ids = set(await db.scalars(select(Listing.id)))
    await db.commit()
    data = await upkeep.make_backup()

    with pytest.raises(RuntimeError, match="already has data"):
        await upkeep.restore_backup(data)
    await db.execute(text("TRUNCATE " + ", ".join(f'"{t}"' for t in tables) + " CASCADE"))
    await db.commit()
    await upkeep.restore_backup(data)

    assert {t: await db.scalar(text(f'SELECT count(*) FROM "{t}"')) for t in tables} == before
    restored = await db.scalar(select(Session).where(Session.session_id == person.session_id)
                               .execution_options(populate_existing=True))
    assert restored.preference_vector == {"aesthetic": {"minimalist": 0.5}} and restored.vibes == ["y2k"]
    assert await count(db, Listing, Listing.clip_embedding.is_(None)) == 2
    await db.commit()

    await catalog.refresh_catalog()
    assert set(await db.scalars(select(Listing.id))) == ids   # so swipes and saves still point at them
    assert await count(db, Listing, Listing.clip_embedding.is_(None)) == 0
    assert await count(db, Outfit, Outfit.clip_embedding.is_(None)) == 0


async def test_only_long_idle_guests_are_removed(db, shops):
    shops[0]["acme"] = [product(1)]
    await catalog.refresh_catalog()
    recent = await someone(db, idle_days=89)
    await someone(db, idle_days=91)
    await upkeep.tidy()
    assert (await db.scalars(select(Session.session_id))).all() == [recent.session_id]
    assert await count(db, Swipe) == 1


async def test_problems_are_found_and_clear_when_fixed(db, shops):
    shops[0]["acme"] = [product(1)]
    assert await upkeep.find_problems() == [
        "No products have been updated for over a day", "The daily backup hasn't worked"]
    db.add(ScrapeJob(source="acme", status="ok", started_at=NOW))
    db.add(ScrapeJob(source="backup", status="ok", started_at=NOW))
    await db.commit()
    assert await upkeep.find_problems() == []

    shops[0]["quiet"] = []
    db.add(ScrapeJob(source="quiet", status="ok", started_at=NOW - timedelta(days=4)))
    await db.commit()
    assert await upkeep.find_problems() == ["Not updated for 3 days: Quiet"]


async def test_the_daily_run_alerts_and_carries_on_when_the_backup_fails(db, shops, monkeypatch):
    shops[0]["acme"] = [product(1)]
    await catalog.refresh_catalog()
    await someone(db, idle_days=91)
    db.add(Report(kind="other", message="hello"))
    await db.commit()

    async def broken():
        raise ConnectionError
    sent = []

    async def alert(lines):
        sent.extend(lines)
    monkeypatch.setattr(upkeep, "store_backup", broken)
    monkeypatch.setattr(upkeep, "alert", alert)
    with pytest.raises(RuntimeError, match="backup"):
        await upkeep.daily()
    assert sent == ["backup failed (ConnectionError)", "The daily backup hasn't worked",
                    "1 report(s) or removal requests waiting"]
    assert await count(db, Session) == 0


async def test_every_table_is_closed_to_the_internet(db):
    open_tables = await db.scalars(text(
        "SELECT tablename FROM pg_tables WHERE schemaname = 'public' AND NOT rowsecurity"))
    assert open_tables.all() == []
