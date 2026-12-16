import uuid
from datetime import datetime
from typing import Literal

from pydantic import BaseModel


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

    model_config = {"from_attributes": True}
