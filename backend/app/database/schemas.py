from datetime import datetime

from pydantic import BaseModel


class CartOut(BaseModel):
    cart_id: str
    beacon_id: str
    x: float
    y: float
    current_zone: str
    speed: float
    confidence_score: float
    signal_quality: float
    gateway_assignment: str
    updated_at: datetime | None = None

    class Config:
        from_attributes = True

