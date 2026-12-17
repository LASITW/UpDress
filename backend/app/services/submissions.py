"""
Review brands that asked to be listed.

  python -m app.services.submissions                   list those waiting
  python -m app.services.submissions approve <id>      mark as approved
  python -m app.services.submissions decline <id>      mark as declined

Approving records the decision; add the brand's feed to feeds.json to list it.
"""
import asyncio
import sys
import uuid

from sqlalchemy import select, update

from app.db.base import AsyncSessionLocal
from app.models.submission import BrandSubmission

DECISIONS = {"approve": "approved", "decline": "declined"}


async def _list() -> None:
    async with AsyncSessionLocal() as db:
        waiting = (await db.execute(
            select(BrandSubmission).where(BrandSubmission.status == "pending").order_by(BrandSubmission.created_at)
        )).scalars().all()
    print(f"{len(waiting)} waiting")
    for s in waiting:
        print(f"\n{s.id}  {s.created_at:%Y-%m-%d}\n  {s.brand_name!r} ({s.sells}) {s.website!r}\n"
              f"  contact {s.contact_email!r}  feed {s.feed_url!r}  vibes {', '.join(s.aesthetics) or '-'}\n  {s.about or ''!r}")


async def _decide(decision: str, submission_id: uuid.UUID) -> None:
    async with AsyncSessionLocal() as db:
        result = await db.execute(
            update(BrandSubmission).where(BrandSubmission.id == submission_id).values(status=DECISIONS[decision])
        )
        await db.commit()
    print("No submission has that ID" if not result.rowcount else f"Marked as {DECISIONS[decision]}")


if __name__ == "__main__":
    match sys.argv[1:]:
        case []:
            asyncio.run(_list())
        case [decision, submission_id] if decision in DECISIONS:
            asyncio.run(_decide(decision, uuid.UUID(submission_id)))
        case _:
            sys.exit(__doc__)
