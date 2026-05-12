"""
Shared event contracts between microservices.
All services import from this module to stay in sync.
"""
from datetime import datetime, timezone
from enum import Enum
from pydantic import BaseModel


class Exchange(str, Enum):
    ORDERS = "orders"
    CATALOG = "catalog"
    AUTH = "auth"


class RoutingKey(str, Enum):
    # order-service - catalog-service
    ORDER_CREATED   = "order.created"
    ORDER_CANCELLED = "order.cancelled"

    # catalog-service - order-service
    ORDER_CONFIRMED = "order.confirmed"
    ORDER_REJECTED  = "order.rejected"

    # auth-service - order-service
    USER_DEACTIVATED = "user.deactivated"


class OrderItem(BaseModel):
    product_id: int
    quantity: int


class OrderCreatedEvent(BaseModel):
    order_id: int
    user_id: int
    items: list[OrderItem]
    created_at: datetime = None

    def __init__(self, **data):
        if "created_at" not in data:
            data["created_at"] = datetime.now(timezone.utc)
        super().__init__(**data)


class OrderCancelledEvent(BaseModel):
    order_id: int
    items: list[OrderItem]


class OrderConfirmedEvent(BaseModel):
    order_id: int


class OrderRejectedEvent(BaseModel):
    order_id: int
    reason: str


class UserDeactivatedEvent(BaseModel):
    user_id: int
