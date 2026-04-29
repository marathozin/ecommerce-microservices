from datetime import datetime
from typing import Any

from pydantic import BaseModel


class ProductImageCreate(BaseModel):
    url: str
    is_main: bool = False
    alt_text: str | None = None


class ProductImageResponse(BaseModel):
    id: int
    url: str
    is_main: bool
    alt_text: str | None = None

    model_config = {"from_attributes": True}


class ProductCreate(BaseModel):
    title: str
    slug: str
    description: str | None = None
    price: float
    sku: str
    category_id: int | None = None
    is_active: bool = True
    quantity: int = 0
    attributes: dict[str, Any] | None = None
    images: list[ProductImageCreate] = []


class ProductUpdate(BaseModel):
    title: str | None = None
    slug: str | None = None
    description: str | None = None
    price: float | None = None
    sku: str | None = None
    category_id: int | None = None
    is_active: bool | None = None
    quantity: int | None = None
    attributes: dict[str, Any] | None = None


class ProductResponse(BaseModel):
    id: int
    title: str
    slug: str
    description: str | None = None
    price: float
    sku: str
    category_id: int | None = None
    is_active: bool
    quantity: int
    attributes: dict[str, Any] | None = None
    created_at: datetime
    updated_at: datetime
    images: list[ProductImageResponse] = []

    model_config = {"from_attributes": True}
