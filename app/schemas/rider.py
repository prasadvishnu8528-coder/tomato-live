from pydantic import BaseModel, ConfigDict

from app.models.enums import RiderStatus


class RiderResponse(BaseModel):
    model_config = ConfigDict(from_attributes=True)

    id: int
    user_id: int
    status: RiderStatus
    capacity: int
    active_orders: int
