"""
What runs by itself on the live site. Vercel reads the times from here when it
deploys; nothing in this file can be reached from the internet.

Times are UTC, and the free plan starts a run up to 15 minutes late.
"""
from datetime import timedelta

from vercel.schedules import schedule

from app.core.logging_config import configure_logging
from app.db.base import engine

configure_logging()

TURN = timedelta(seconds=300)   # the free plan's longest run


@schedule(cron="*/30 8-12 * * *", name="import-products", max_duration=TURN)
async def import_products() -> None:
    """Ten turns a morning. Most are spare: they pick up whatever an earlier turn missed."""
    from app.services.catalog import refresh_catalog
    try:
        await refresh_catalog(only_due=True, seconds=180)
    finally:
        await engine.dispose()   # each run has its own event loop


@schedule(cron="30 13 * * *", name="daily-upkeep", max_duration=TURN)
async def daily_upkeep() -> None:
    from app.services.upkeep import daily
    try:
        await daily()
    finally:
        await engine.dispose()
