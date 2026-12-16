import uuid
from typing import Literal

import numpy as np
from fastapi import APIRouter, Depends, Query, Request
from pydantic import BaseModel, Field
from sqlalchemy import select, update
from sqlalchemy.ext.asyncio import AsyncSession

from app.core.dependencies import get_db, get_session_id
from app.core.rate_limit import limiter
from app.ml.classifier_client import AESTHETICS
from app.models.outfit import Outfit
from app.models.session import Session
from app.services.catalog_index import outfit_index

router = APIRouter(tags=["profile"])

ShopFor = Literal["men", "women", "all"]
Vibe = Literal[tuple(AESTHETICS)]

VIBE_PHOTOS = 3
LEARNED = 0.1    # weight at which a tag counts as a preference


class ProfileIn(BaseModel):
    shop_for: ShopFor
    vibes: list[Vibe] = Field(default=[], max_length=5)


class ProfileOut(BaseModel):
    shop_for: ShopFor | None
    vibes: list[str]
    total_swipes: int
    leaning: dict[str, list[str]]   # what swipes suggest: aesthetic / color / type


class VibeOut(BaseModel):
    name: str
    count: int
    images: list[str]


def _leaning(weights: dict) -> dict[str, list[str]]:
    def top(dim: str, n: int) -> list[str]:
        ranked = sorted((weights.get(dim) or {}).items(), key=lambda kv: -kv[1])
        return [name for name, weight in ranked[:n] if weight >= LEARNED]

    return {"aesthetic": top("aesthetic", 3), "color": top("color", 2), "type": top("type", 2)}


async def _profile(db: AsyncSession, session_id: uuid.UUID) -> ProfileOut:
    session = (await db.execute(
        select(Session).where(Session.session_id == session_id)
    )).scalar_one()
    return ProfileOut(
        shop_for=session.shop_for,
        vibes=session.vibes or [],
        total_swipes=session.total_swipes or 0,
        leaning=_leaning(session.preference_vector or {}),
    )


@router.get("/profile", response_model=ProfileOut)
@limiter.limit("120/minute")
async def get_profile(
    request: Request,
    session_id: uuid.UUID = Depends(get_session_id),
    db: AsyncSession = Depends(get_db),
):
    """What this session shops for, its chosen vibes, and what its swipes suggest."""
    return await _profile(db, session_id)


@router.put("/profile", response_model=ProfileOut)
@limiter.limit("30/minute")
async def set_profile(
    request: Request,
    payload: ProfileIn,
    session_id: uuid.UUID = Depends(get_session_id),
    db: AsyncSession = Depends(get_db),
):
    await db.execute(
        update(Session)
        .where(Session.session_id == session_id)
        .values(shop_for=payload.shop_for, vibes=payload.vibes)
    )
    await db.commit()
    return await _profile(db, session_id)


@router.get("/vibes", response_model=list[VibeOut])
@limiter.limit("60/minute")
async def list_vibes(
    request: Request,
    shop_for: ShopFor = Query(default="all"),
    db: AsyncSession = Depends(get_db),
):
    """Aesthetics to choose from, each with its most representative looks."""
    index = await outfit_index(db)
    serves = index.serves(shop_for)
    picks: dict[str, list[uuid.UUID]] = {}
    counts: dict[str, int] = {}
    for name in AESTHETICS:
        rows = np.flatnonzero(serves & (index.aesthetic == name))
        if not len(rows):
            continue
        strength = [(index.tags[i].get("aesthetic_blend") or {}).get(name, 0) for i in rows]
        counts[name] = len(rows)
        best: list[int] = []
        for i in rows[np.argsort(strength)[::-1]]:   # one photo per brand where possible
            if index.brand[i] not in {index.brand[b] for b in best}:
                best.append(i)
            if len(best) == VIBE_PHOTOS:
                break
        picks[name] = [index.ids[i] for i in best]

    wanted = [i for ids in picks.values() for i in ids]
    urls = dict((await db.execute(
        select(Outfit.id, Outfit.image_url).where(Outfit.id.in_(wanted))
    )).tuples().all()) if wanted else {}
    return [
        VibeOut(name=name, count=counts[name], images=[urls[i] for i in ids if i in urls])
        for name, ids in picks.items()
    ]
