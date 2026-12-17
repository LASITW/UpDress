import re
from typing import Annotated, Literal

from fastapi import APIRouter, Depends, Request
from pydantic import AfterValidator, BaseModel, Field, StringConstraints
from sqlalchemy.ext.asyncio import AsyncSession

from app.core.dependencies import get_db
from app.core.rate_limit import limiter
from app.ml.classifier_client import AESTHETICS
from app.models.submission import BrandSubmission

router = APIRouter(prefix="/brand-submissions", tags=["brands"])

PERMISSION = (
    "I'm authorised to speak for this brand, and UpDress may show its product photos, "
    "names and prices with links to our shop until we ask it to stop."
)


def _web_address(value: str) -> str:
    if not re.fullmatch(r"https?://[^\s/]+\.[^\s/]+(/\S*)?", value):
        raise ValueError("must be a full web address starting with https://")
    return value


def _email(value: str) -> str:
    if not re.fullmatch(r"[^@\s]+@[^@\s]+\.[^@\s]+", value):
        raise ValueError("must be an email address")
    return value


Trimmed = StringConstraints(strip_whitespace=True, min_length=1, max_length=255)
EmailAddress = Annotated[str, StringConstraints(strip_whitespace=True, max_length=320), AfterValidator(_email)]
WebAddress = Annotated[str, StringConstraints(strip_whitespace=True, max_length=2000), AfterValidator(_web_address)]


class SubmissionIn(BaseModel):
    brand_name: Annotated[str, Trimmed]
    website: WebAddress
    contact_email: EmailAddress
    sells: Literal["men", "women", "unisex"]
    aesthetics: list[Literal[tuple(AESTHETICS)]] = Field(default=[], max_length=3)
    feed_url: WebAddress | None = None
    about: str | None = Field(default=None, max_length=1000)
    permission: Literal[True]


@router.get("/terms")
async def submission_terms() -> dict[str, str]:
    """The permission wording, so the form shows exactly what gets recorded."""
    return {"permission": PERMISSION}


@router.post("", status_code=201)
@limiter.limit("5/hour")
async def submit_brand(request: Request, payload: SubmissionIn, db: AsyncSession = Depends(get_db)) -> dict[str, str]:
    """Record a brand's request to be listed. Nothing is shown until it's reviewed."""
    db.add(BrandSubmission(**payload.model_dump(exclude={"permission"}), permission_text=PERMISSION))
    await db.commit()
    return {"status": "received"}
