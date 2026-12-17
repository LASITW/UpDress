from typing import Annotated, Literal

from fastapi import APIRouter, Depends, Request
from pydantic import BaseModel, StringConstraints, model_validator
from sqlalchemy.ext.asyncio import AsyncSession

from app.api.routes.submissions import EmailAddress
from app.core.dependencies import get_db
from app.core.rate_limit import limiter
from app.models.submission import Report

router = APIRouter(prefix="/reports", tags=["reports"])


class ReportIn(BaseModel):
    kind: Literal["remove_photos", "wrong_label", "other"]
    brand: Annotated[str, StringConstraints(strip_whitespace=True, max_length=255)] | None = None
    message: Annotated[str, StringConstraints(strip_whitespace=True, min_length=1, max_length=1000)]
    contact_email: EmailAddress | None = None

    @model_validator(mode="after")
    def _removals_need_details(self):
        if self.kind == "remove_photos" and not (self.brand and self.contact_email):
            raise ValueError("a removal request needs the brand and an email address")
        return self


@router.post("", status_code=201)
@limiter.limit("5/hour")
async def send_report(request: Request, payload: ReportIn, db: AsyncSession = Depends(get_db)) -> dict[str, str]:
    """Record a removal request or a mistake. A person acts on it: see app/services/reports.py."""
    db.add(Report(**payload.model_dump()))
    await db.commit()
    return {"status": "received"}
