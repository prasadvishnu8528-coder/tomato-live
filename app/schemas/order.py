from pydantic import BaseModel, ConfigDict, Field

from app.models.enums import OrderStatus


class OrderItemRequest(BaseModel):
    menu_item_id: int = Field(gt=0)
    quantity: int = Field(gt=0, le=20)


class OrderCreate(BaseModel):
    restaurant_id: int = Field(gt=0)
    items: list[OrderItemRequest] = Field(min_length=1, max_length=30)
    delivery_address: str = Field(min_length=5, max_length=500)
    delivery_latitude: float = Field(ge=-90, le=90)
    delivery_longitude: float = Field(ge=-180, le=180)


class OrderStatusUpdate(BaseModel):
    status: OrderStatus


class OrderStatusResponse(BaseModel):
    model_config = ConfigDict(from_attributes=True)

    id: int
    status: OrderStatus
    total: int


class OrderCreateResponse(BaseModel):
    model_config = ConfigDict(from_attributes=True)

    id: int
    customer_id: int
    restaurant_id: int
    status: OrderStatus
    total_amount_paise: int
    delivery_address: str


class OrderItemDetailResponse(BaseModel):
    id: int
    menu_item_id: int
    item_name: str
    quantity: int
    unit_price_paise: int


class OrderDetailResponse(BaseModel):
    id: int
    restaurant_id: int
    status: OrderStatus
    total_amount_paise: int
    delivery_address: str
    items: list[OrderItemDetailResponse]
