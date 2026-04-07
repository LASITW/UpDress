from datetime import datetime
from pydantic import BaseModel


class PreferenceVector(BaseModel):
    aesthetic: dict[str, float] = {}
    color: dict[str, float] = {}
    fit: dict[str, float] = {}
    type: dict[str, float] = {}
    brand_tier: dict[str, float] = {}
    total_swipes: int = 0
    last_updated: datetime | None = None
