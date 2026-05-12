"""
get_orders
get_order_by_id
create_order
update_order_status
cancel_order
"""

from sqlalchemy import func, select
from sqlalchemy.orm import selectinload
from sqlalchemy.ext.asyncio import AsyncSession

from app.orders.schemas import OrderCreate, OrderStatusUpdate
from app.orders.models import Order, OrderProduct, OrderStatus


from app.common.exceptions import (
    NotFoundException,
    ForbiddenException,
    BadRequestException,
)

from app.messaging import publish

from shared.events import RoutingKey, Exchange


async def _get_order(session: AsyncSession, order_id: int) -> Order | None:
    result = await session.execute(
        select(Order)
        .options(selectinload(Order.order_products))
        .where(Order.id == order_id)
    )
    return result.scalar_one_or_none()


async def get_orders(
    session: AsyncSession, user_id: int, is_admin: bool, limit: int, offset: int
) -> tuple[list[Order], int]:
    query = select(Order).options(selectinload(Order.order_products))
    count_query = select(func.count()).select_from(Order)

    if not is_admin:
        query = query.where(Order.user_id == user_id)
        count_query = count_query.where(Order.user_id == user_id)

    total = (await session.execute(count_query)).scalar_one()
    orders = list(
        (await session.execute(query.limit(limit).offset(offset)))
        .scalars()
        .unique()
    )

    return orders, total


async def get_order_by_id(
    session: AsyncSession, user_id: int, order_id: int, is_admin: bool
) -> Order:
    order = await _get_order(session, order_id)
    if not order:
        raise NotFoundException("Order not found")
    if not is_admin and order.user_id != user_id:
        raise ForbiddenException("Access denied")
    return order


async def create_order(
    session: AsyncSession, data: OrderCreate, user_id: int
) -> Order:
    if not data.items:
        raise BadRequestException("Order must contain at least one item")

    order = Order(user_id=user_id, shipping_address=data.shipping_address)
    session.add(order)
    await session.flush()

    for item in data.items:
        session.add(OrderProduct(
            order_id=order.id,
            product_id=item.product_id,
            quantity=item.quantity,
            price_at_purchase=item.price_at_purchase,
        ))

    await session.commit()
    order = await _get_order(session, order.id)

    # Publish event - catalog-service will validate stock and confirm/reject
    await publish(
        exchange_name=Exchange.ORDERS,
        routing_key=RoutingKey.ORDER_CREATED,
        payload={
            "order_id": order.id,
            "user_id": user_id,
            "items": [
                {"product_id": op.product_id, "quantity": op.quantity}
                for op in order.order_products
            ],
        },
    )

    return order


async def update_order_status(
    session: AsyncSession, order_id: int, data: OrderStatusUpdate
) -> Order:
    order = await _get_order(session, order_id)
    if not order:
        raise NotFoundException("Order not found")

    order.status = data.status
    await session.commit()
    await session.refresh(order)
    return order


async def cancel_order(
    session: AsyncSession, order_id: int, user_id: int, is_admin: bool
) -> None:
    order = await _get_order(session, order_id)
    if not order:
        raise NotFoundException("Order not found")

    if not is_admin and order.user_id != user_id:
        raise ForbiddenException("Access denied")

    if order.status in (OrderStatus.shipped, OrderStatus.delivered):
        raise BadRequestException(f'Cannot cancel order with status "{order.status}"')

    order.status = OrderStatus.cancelled
    await session.commit()

    # Notify catalog-service to restore stock
    await publish(
        exchange_name=Exchange.ORDERS,
        routing_key=RoutingKey.ORDER_CANCELLED,
        payload={
            "order_id": order.id,
            "items": [
                {"product_id": op.product_id, "quantity": op.quantity}
                for op in order.order_products
            ],
        },
    )


async def apply_order_confirmed(session: AsyncSession, order_id: int) -> None:
    order = await _get_order(session, order_id)
    if order and order.status == OrderStatus.pending:
        order.status = OrderStatus.confirmed
        await session.commit()


async def apply_order_rejected(
    session: AsyncSession, order_id: int, reason: str
) -> None:
    order = await _get_order(session, order_id)
    if order and order.status == OrderStatus.pending:
        order.status = OrderStatus.rejected
        order.rejection_reason = reason
        await session.commit()


async def cancel_orders_for_user(session: AsyncSession, user_id: int) -> None:
    """Called when user.deactivated event received."""
    result = await session.execute(
        select(Order)
        .options(selectinload(Order.order_products))
        .where(
            Order.user_id == user_id,
            Order.status.in_([OrderStatus.pending, OrderStatus.confirmed]),
        )
    )
    orders = list(result.scalars().unique())

    for order in orders:
        order.status = OrderStatus.cancelled
        await publish(
            exchange_name=Exchange.ORDERS,
            routing_key=RoutingKey.ORDER_CANCELLED,
            payload={
                "order_id": order.id,
                "items": [
                    {"product_id": op.product_id, "quantity": op.quantity}
                    for op in order.order_products
                ],
            },
        )

    await session.commit()