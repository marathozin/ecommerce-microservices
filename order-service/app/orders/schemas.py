from datetime import datetime
from pydantic import BaseModel
from app.orders.models import OrderStatus


class OrderItemCreate(BaseModel):
    product_id: int
    quantity: int
    price_at_purchase: float


class OrderCreate(BaseModel):
    shipping_address: str
    items: list[OrderItemCreate]


class OrderStatusUpdate(BaseModel):
    status: OrderStatus


class OrderProductResponse(BaseModel):
    id: int
    product_id: int
    quantity: int
    price_at_purchase: float

    model_config = {"from_attributes": True}


class OrderResponse(BaseModel):
    id: int
    user_id: int
    status: OrderStatus
    shipping_address: str
    rejection_reason: str | None
    created_at: datetime
    updated_at: datetime
    order_products: list[OrderProductResponse] = []

    model_config = {"from_attributes": True}
