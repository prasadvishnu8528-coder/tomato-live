from pydantic import BaseModel, ConfigDict

from app.models.enums import RiderStatus


class RiderResponse(BaseModel):
    model_config = ConfigDict(from_attributes=True)

    id: int
    user_id: int
    status: RiderStatus
    capacity: int
    active_orders: int
from datetime import datetime

# Existing imports ko rehne do.

class RiderPendingOfferResponse(BaseModel):
    offer_id: int
    order_id: int
    expires_at: datetime
    total_amount_paise: int
    delivery_address: str
    delivery_latitude: float
    delivery_longitude: float
    restaurant_name: str
    restaurant_address: str