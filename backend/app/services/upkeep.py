"""
Daily housekeeping for the live site: back up, tidy up, and say if something is wrong.

  python -m app.services.upkeep check              list current problems
  python -m app.services.upkeep backup <file>      back up to a file
  python -m app.services.upkeep restore <file>     load a backup into an EMPTY database
"""
import asyncio
import gzip
import json
import logging
import sys
import uuid
from datetime import datetime, timedelta, timezone
from pathlib import Path

import httpx
from sqlalchemy import delete, func, select, text

from app.core.config import settings
from app.db.base import AsyncSessionLocal, Base
from app.models import brand, listing, outfit, submission, swipe  # noqa: F401  (registers every table)
from app.models.brand import ScrapeJob
from app.models.session import Session
from app.models.submission import BrandSubmission, Report

logger = logging.getLogger(__name__)

BACKUPS_KEPT = 7
GUEST_IDLE_DAYS = 90
DATABASE_LIMIT_MB = 400      # the free plan stops at 500
IMPORT_OVERDUE = timedelta(hours=30)
SOURCE_OVERDUE = timedelta(days=3)
BACKUP_OVERDUE = timedelta(hours=36)

# Large, and worked out again from the photos by the next import
_REBUILT = ("clip_embedding", "vector")


# ── Backup ────────────────────────────────────────────────────────────────

async def make_backup() -> bytes:
    """Every table as compressed JSON lines, parents before children."""
    lines = []
    async with AsyncSessionLocal() as db:
        # One view of the data, however long this takes
        await db.execute(text("SET TRANSACTION ISOLATION LEVEL REPEATABLE READ"))
        for table in Base.metadata.sorted_tables:
            left_out = "".join(f" - '{c}'" for c in _REBUILT)
            for row in await db.scalars(text(f'SELECT (to_jsonb(t){left_out})::text FROM "{table.name}" t')):
                lines.append(f"{table.name}\t{row}")
    return gzip.compress("\n".join(lines).encode())


async def restore_backup(data: bytes) -> dict[str, int]:
    """Returns rows restored per table. Refuses to run on a database that has data."""
    tables = {t.name for t in Base.metadata.sorted_tables}
    rows: dict[str, list[dict]] = {}
    for line in gzip.decompress(data).decode().split("\n"):
        if not line:
            continue
        name, _, row = line.partition("\t")
        if name not in tables:
            raise ValueError(f"Unknown table in backup: {name!r}")
        rows.setdefault(name, []).append({"row": row})
    async with AsyncSessionLocal() as db:
        for name in tables:
            if await db.scalar(text(f'SELECT EXISTS (SELECT 1 FROM "{name}")')):
                raise RuntimeError(f"{name} already has data; restore into an empty database")
        for name, batch in rows.items():
            await db.execute(text(
                f'INSERT INTO "{name}" SELECT * FROM jsonb_populate_record(NULL::"{name}", CAST(:row AS jsonb))'
            ), batch)
        await db.commit()
    return {name: len(batch) for name, batch in rows.items()}


async def store_backup() -> None:
    """Keep the last few backups in private Vercel storage, away from the database."""
    from vercel import blob

    data = await make_backup()
    await blob.put_blob(
        f"backups/{datetime.now(timezone.utc):%Y-%m-%d}.jsonl.gz", data,
        access="private", allow_overwrite=True, content_type="application/gzip",
    )
    kept = sorted([b.pathname async for b in blob.query_blobs(prefix="backups/")], reverse=True)
    if kept[BACKUPS_KEPT:]:
        await blob.delete_blob(kept[BACKUPS_KEPT:])
    logger.info("Backed up %.1f MB", len(data) / 1e6)


# ── Tidying ───────────────────────────────────────────────────────────────

async def tidy() -> None:
    now = datetime.now(timezone.utc)
    async with AsyncSessionLocal() as db:
        # Their swipes and saves go with them
        guests = await db.execute(delete(Session).where(Session.last_active < now - timedelta(days=GUEST_IDLE_DAYS)))
        await db.execute(delete(ScrapeJob).where(ScrapeJob.started_at < now - timedelta(days=30)))
        await db.commit()
    logger.info("Removed %d guests idle for %d days", guests.rowcount, GUEST_IDLE_DAYS)


# ── Checks ────────────────────────────────────────────────────────────────

async def find_problems() -> list[str]:
    """What needs a person, in plain words. Empty when all is well."""
    from app.services.catalog import _sources

    now = datetime.now(timezone.utc)
    problems = []
    async with AsyncSessionLocal() as db:
        worked = dict((await db.execute(
            select(ScrapeJob.source, func.max(ScrapeJob.started_at))
            .where(ScrapeJob.status == "ok").group_by(ScrapeJob.source)
        )).all())
        sources = {source: name for source, name, _ in _sources()}
        last = max((worked[s] for s in sources if s in worked), default=None)
        if last is None or last < now - IMPORT_OVERDUE:
            problems.append("No products have been updated for over a day")
        else:
            late = [name for s, name in sources.items() if s not in worked or worked[s] < now - SOURCE_OVERDUE]
            if late:
                problems.append(f"Not updated for 3 days: {', '.join(late)}")
        if "backup" not in worked or worked["backup"] < now - BACKUP_OVERDUE:
            problems.append("The daily backup hasn't worked")
        size = await db.scalar(text("SELECT pg_database_size(current_database()) / 1000000"))
        if size > DATABASE_LIMIT_MB:
            problems.append(f"The database is {size} MB; the free plan stops at 500")
        open_tables = (await db.scalars(text(
            "SELECT c.relname FROM pg_class c JOIN pg_namespace n ON n.oid = c.relnamespace "
            "WHERE n.nspname = 'public' AND c.relkind = 'r' AND NOT c.relrowsecurity ORDER BY 1"
        ))).all()
        if open_tables:
            problems.append(f"Tables without row security: {', '.join(open_tables)}")
    return problems


async def find_waiting() -> list[str]:
    """Messages from people that need an answer."""
    async with AsyncSessionLocal() as db:
        reports = await db.scalar(select(func.count()).select_from(Report).where(Report.status == "pending"))
        brands = await db.scalar(
            select(func.count()).select_from(BrandSubmission).where(BrandSubmission.status == "pending"))
    return ([f"{reports} report(s) or removal requests waiting"] if reports else []) + (
        [f"{brands} brand(s) asking to be listed"] if brands else [])


async def alert(lines: list[str]) -> None:
    """Send to the webhook, if there is one. Discord reads `content`, Slack reads `text`."""
    message = "UpDress\n" + "\n".join(f"- {line}" for line in lines)
    logger.warning(message)
    if settings.ALERT_WEBHOOK_URL:
        key = "text" if "hooks.slack.com" in settings.ALERT_WEBHOOK_URL else "content"
        async with httpx.AsyncClient(timeout=15.0) as client:
            resp = await client.post(settings.ALERT_WEBHOOK_URL, json={key: message})
        if resp.is_error:   # not raise_for_status: its message contains the private link
            raise RuntimeError(f"The alert webhook answered {resp.status_code}")


# ── The daily run ─────────────────────────────────────────────────────────

async def _step(name: str, work) -> str | None:
    """Run one step and record it. A failure is returned, so the other steps still run."""
    started = datetime.now(timezone.utc)
    error = None
    try:
        await work()
    except Exception as e:
        logger.exception("Upkeep step %s failed", name)
        error = type(e).__name__
    async with AsyncSessionLocal() as db:
        db.add(ScrapeJob(
            id=uuid.uuid4(), source=name, status="failed" if error else "ok", started_at=started,
            completed_at=datetime.now(timezone.utc), errors={"error": error} if error else {},
        ))
        await db.commit()
    return f"{name} failed ({error})" if error else None


async def daily() -> None:
    """Raises if anything is wrong, so the run also shows as failed in Vercel."""
    failed = [await _step("backup", store_backup), await _step("tidy", tidy)]
    problems = [f for f in failed if f] + await find_problems()
    waiting = await find_waiting()
    if problems or waiting:
        await alert(problems + waiting)
    if problems:
        raise RuntimeError("; ".join(problems))


async def _check() -> str:
    return "\n".join(await find_problems() + await find_waiting()) or "All good"


if __name__ == "__main__":
    match sys.argv[1:]:
        case ["check"]:
            print(asyncio.run(_check()))
        case ["backup", path]:
            Path(path).write_bytes(asyncio.run(make_backup()))
        case ["restore", path]:
            print(asyncio.run(restore_backup(Path(path).read_bytes())))
        case _:
            sys.exit(__doc__)
