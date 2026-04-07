import uuid
from pydantic import BaseModel


class BrandOut(BaseModel):
    id: uuid.UUID
    name: str
    tier: str | None
    aesthetic_tags: list[str]
    price_range: str | None
    logo_url: str | None
    score: float | None = None         # personalised recommendation score
    is_followed: bool = False

    model_config = {"from_attributes": True}
