import uuid
from datetime import datetime
from typing import Literal

from pydantic import BaseModel

from app.schemas.outfit import OutfitOut


SwipeDirection = Literal["right", "left"]
SwipeEventType = Literal["swipe", "save", "tap", "buy", "share", "swipe_after_detail"]


class SwipeIn(BaseModel):
    outfit_id: uuid.UUID
    direction: SwipeDirection
    event_type: SwipeEventType = "swipe"


class SwipeOut(BaseModel):
    id: uuid.UUID
    outfit_id: uuid.UUID
    direction: str
    event_type: str
    timestamp: datetime
    next_card: OutfitOut | None = None

    model_config = {"from_attributes": True}
