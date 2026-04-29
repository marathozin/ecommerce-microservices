"""
/get products - limit offset
/get product - id
/post product - id, body
/patch product - id, body
/delete product - id
"""

from fastapi import APIRouter, Depends, Query
from sqlalchemy.ext.asyncio import AsyncSession

from app.common.pagination import PaginatedResponse
from app.products import service
from app.products.schemas import ProductResponse, ProductCreate, ProductUpdate
from app.database import get_async_session
from app.redis import get_redis
from app.users.models import User
from app.auth.dependecies import require_admin

router = APIRouter(prefix="/products", tags=["Products"])


@router.get("/", response_model=PaginatedResponse[ProductResponse])
async def list_products(
    limit: int = Query(20, ge=1, le=100),
    offset: int = Query(0, ge=0),
    category_id: int | None = Query(None),
    session: AsyncSession = Depends(get_async_session),
    redis=Depends(get_redis),
):
    products, total = await service.get_products(
        session, redis, limit, offset, category_id
    )
    return PaginatedResponse(items=products, total=total, limit=limit, offset=offset)


@router.get("/{product_id}", response_model=ProductResponse)
async def get_product(
    product_id: int,
    session: AsyncSession = Depends(get_async_session),
    redis=Depends(get_redis),
):
    return await service.get_product_by_id(session, redis, product_id)


@router.post("/", response_model=ProductResponse, status_code=201)
async def create_product(
    body: ProductCreate,
    session: AsyncSession = Depends(get_async_session),
    redis=Depends(get_redis),
    _: User = Depends(require_admin),
):
    return await service.create_product(session, redis, body)


@router.patch("/{product_id}", response_model=ProductResponse)
async def update_product(
    product_id: int,
    body: ProductUpdate,
    session: AsyncSession = Depends(get_async_session),
    redis=Depends(get_redis),
    _: User = Depends(require_admin),
):
    return await service.update_product(session, redis, product_id, body)


@router.delete("/{product_id}", status_code=204)
async def delete_product(
    product_id: int,
    session: AsyncSession = Depends(get_async_session),
    redis=Depends(get_redis),
    _: User = Depends(require_admin),
):
    await service.delete_product(session, redis, product_id)
