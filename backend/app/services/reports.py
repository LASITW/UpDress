"""
Answer reports, and take a brand down.

  python -m app.services.reports                  list reports waiting
  python -m app.services.reports done <id>        mark one as dealt with
  python -m app.services.reports hide <brand>     hide a brand everywhere, within a minute
  python -m app.services.reports show <brand>     allow it again from the next import
"""
import asyncio
import sys
import uuid

from sqlalchemy import delete, func, select, update
from sqlalchemy.dialects.postgresql import insert

from app.db.base import AsyncSessionLocal
from app.models.listing import Listing
from app.models.outfit import Outfit, OutfitItem
from app.models.submission import HiddenBrand, Report


async def hide_brand(name: str) -> int:
    """Returns how many products were hidden."""
    async with AsyncSessionLocal() as db:
        await db.execute(insert(HiddenBrand).values(name=name).on_conflict_do_nothing())
        theirs = select(Listing.id).where(func.lower(Listing.brand) == name.lower())
        await db.execute(
            update(Outfit)
            .where(Outfit.id.in_(select(OutfitItem.outfit_id).where(OutfitItem.listing_id.in_(theirs))))
            .values(available=False).execution_options(synchronize_session=False)
        )
        hidden = await db.execute(
            update(Listing).where(func.lower(Listing.brand) == name.lower())
            .values(available=False).execution_options(synchronize_session=False)
        )
        await db.commit()
    return hidden.rowcount


async def show_brand(name: str) -> None:
    async with AsyncSessionLocal() as db:
        await db.execute(delete(HiddenBrand).where(func.lower(HiddenBrand.name) == name.lower()))
        await db.commit()


async def _list() -> None:
    async with AsyncSessionLocal() as db:
        waiting = (await db.scalars(
            select(Report).where(Report.status == "pending").order_by(Report.created_at))).all()
    print(f"{len(waiting)} waiting")
    for r in waiting:
        print(f"\n{r.id}  {r.created_at:%Y-%m-%d}  {r.kind}\n  brand {r.brand!r}  contact {r.contact_email!r}\n  {r.message!r}")


async def _done(report_id: uuid.UUID) -> bool:
    async with AsyncSessionLocal() as db:
        result = await db.execute(update(Report).where(Report.id == report_id).values(status="done"))
        await db.commit()
    return bool(result.rowcount)


if __name__ == "__main__":
    match sys.argv[1:]:
        case []:
            asyncio.run(_list())
        case ["done", report_id]:
            print("Marked as done" if asyncio.run(_done(uuid.UUID(report_id))) else "No report has that ID")
        case ["hide", name]:
            print(f"Hid {asyncio.run(hide_brand(name))} products")
        case ["show", name]:
            asyncio.run(show_brand(name))
            print("Back from the next import")
        case _:
            sys.exit(__doc__)
