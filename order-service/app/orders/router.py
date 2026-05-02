"""
get /orders: limit, offset, current_user -> PaginatedResponse[OrderResponse]
get /orders/{order_id}: order_id, current_user -> OrderResponse
post /orders body: OrderCreate, current_user -> OrderResponse
patch /orders/{order_id}/status order_id, body: OrderStatusUpdate, current_user
delete /orders/{order_id}
"""

from fastapi import APIRouter, Query, Depends, Header, Query
from sqlalchemy.ext.asyncio import AsyncSession

from app.common.exceptions import UnauthorizedException, ForbiddenException
from app.common.pagination import PaginatedResponse
from app.database import get_async_session
from app.orders import service
from app.orders.schemas import OrderResponse, OrderCreate, OrderStatusUpdate


router = APIRouter(prefix="/orders", tags=["Orders"])


def _parse_user(
    x_user_id: int = Header(...),
    x_user_role: str = Header(...),
    x_user_active: bool = Header(...),
) -> tuple[int, str, bool]:
    """Extract user identity injected by the api-gateway."""
    if not x_user_active:
        raise UnauthorizedException("User is inactive")
    return x_user_id, x_user_role, x_user_active


@router.get("/", response_model=PaginatedResponse[OrderResponse])
async def get_orders(
    limit: int = Query(10, ge=0, le=100),
    offset: int = Query(0, ge=0),
    session: AsyncSession = Depends(get_async_session),
    user: tuple = Depends(_parse_user),
):
    user_id, role, _ = user
    orders, total = await service.get_orders(session, is_admin=(role == "admin"), limit=limit, offset=offset)
    return PaginatedResponse(items=orders, total=total, limit=limit, offset=offset)


@router.get("/{order_id}", response_model=OrderResponse)
async def get_order(
    order_id: int,
    session: AsyncSession = Depends(get_async_session),
    user: tuple = Depends(_parse_user),
):
    user_id, role, _ = user
    return await service.get_order_by_id(session, order_id, user_id, is_admin=(role == "admin"))


@router.post("/", response_model=OrderResponse, status_code=201)
async def create_order(
    body: OrderCreate,
    session: AsyncSession = Depends(get_async_session),
    user: tuple = Depends(_parse_user),
):
    user_id, role, _ = user
    return await service.create_order(session, body, user_id, is_admin=(role == 'admin'))


@router.patch("/{order_id}/status", response_model=OrderResponse)
async def change_status(
    order_id: int,
    body: OrderStatusUpdate,
    session: AsyncSession = Depends(get_async_session),
    user: tuple = Depends(_parse_user),

):
    _, role, _ = user
    if role != 'admin':
        raise ForbiddenException("Admin access required")
    return await service.update_order_status(session, order_id, body)


@router.delete("/{order_id}", status_code=204)
async def cancel_order(
    order_id: int,
    session: AsyncSession = Depends(get_async_session),
    user: tuple = Depends(_parse_user),
):
    user_id, role, _ = user
    await service.cancel_order(session, order_id, user_id, is_admin=(role == "admin"))
