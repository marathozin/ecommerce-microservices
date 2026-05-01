"""
get /orders: limit, offset, current_user -> PaginatedResponse[OrderResponse]
get /orders/{order_id}: order_id, current_user -> OrderResponse
post /orders body: OrderCreate, current_user -> OrderResponse
patch /orders/{order_id}/status order_id, body: OrderStatusUpdate, current_user
delete /orders/{order_id}
"""

from fastapi import APIRouter, Query, Depends

from app.orders.schemas import OrderResponse, OrderCreate, OrderStatusUpdate
from app.users.models import User
from app.auth.dependecies import get_current_user, require_admin
from app.common.pagination import PaginatedResponse
from app.database import get_async_session
from app.orders import service

from sqlalchemy.ext.asyncio import AsyncSession

router = APIRouter(prefix="/orders", tags=["Orders"])


@router.get("/", response_model=PaginatedResponse[OrderResponse])
async def get_orders(
    limit: int = Query(10, ge=0, le=100),
    offset: int = Query(0, ge=0),
    current_user: User = Depends(get_current_user),
    session: AsyncSession = Depends(get_async_session),
):
    orders, total = await service.get_orders(session, current_user, limit, offset)
    return PaginatedResponse(items=orders, total=total, limit=limit, offset=offset)


@router.get("/{order_id}", response_model=OrderResponse)
async def get_order(
    order_id: int,
    current_user: User = Depends(get_current_user),
    session: AsyncSession = Depends(get_async_session),
):
    return await service.get_order_by_id(session, current_user, order_id)


@router.post("/", response_model=OrderResponse, status_code=201)
async def create_order(
    body: OrderCreate,
    current_user: User = Depends(get_current_user),
    session: AsyncSession = Depends(get_async_session),
):
    return await service.create_order(session, body, current_user)


@router.patch("/{order_id}/status", response_model=OrderResponse)
async def change_status(
    order_id: int,
    body: OrderStatusUpdate,
    _: User = Depends(require_admin),
    current_user: User = Depends(get_current_user),
    session: AsyncSession = Depends(get_async_session),
):
    return await service.update_order_status(session, order_id, body, current_user)


@router.delete("/{order_id}", status_code=204)
async def cancel_order(
    order_id: int,
    current_user: User = Depends(get_current_user),
    session: AsyncSession = Depends(get_async_session),
):
    await service.cancel_order(session, order_id, current_user)
