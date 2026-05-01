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

from app.users.models import User
from app.orders.schemas import OrderCreate, OrderStatusUpdate
from app.orders.models import Order, OrderProduct, OrderStatus

from app.products.models import Product
from app.users.models import UserRole


from app.common.exceptions import (
    NotFoundException,
    ForbiddenException,
    BadRequestException,
)


async def _get_order_with_products(
    session: AsyncSession, order_id: int
) -> Order | None:
    result = await session.execute(
        select(Order)
        .options(selectinload(Order.order_products))
        .where(Order.id == order_id)
    )
    return result.scalar_one_or_none()


async def get_orders(
    session: AsyncSession, current_user: User, limit: int, offset: int
) -> tuple[list[Order], int]:
    query = select(Order).options(selectinload(Order.order_products))
    count_query = select(func.count()).select_from(Order)

    if current_user.role != UserRole.admin:
        query = query.where(Order.user_id == current_user.id)
        count_query = count_query.where(Order.user_id == current_user.id)

    total = (await session.execute(count_query)).scalar_one()
    orders = list(
        (await session.execute(query.limit(limit).offset(offset)))
        .scalars()
        .unique()
        .all()
    )

    return orders, total


async def get_order_by_id(
    session: AsyncSession, current_user: User, order_id: int
) -> Order:
    order = await _get_order_with_products(session, order_id)
    if not order:
        raise NotFoundException("Order not found")
    if current_user.role != UserRole.admin and order.user_id != current_user.id:
        raise ForbiddenException("Access denied")
    return order


async def create_order(
    session: AsyncSession, data: OrderCreate, current_user: User
) -> Order:
    if not data.items:
        raise BadRequestException("Order must contain at least one item")

    product_ids = [item.product_id for item in data.items]
    result = await session.execute(
        select(Product).where(Product.id.in_(product_ids), Product.is_active)
    )
    products = {p.id: p for p in result.scalars().all()}

    # Validate all products exist and have enough stock
    for item in data.items:
        product = products.get(item.product_id)
        if not product:
            raise NotFoundException(f"Product {item.product_id} not found or inactive")
        if product.quantity < item.quantity:
            raise BadRequestException(
                f"Low stock for product '{product.title}'. "
                f"Available: {product.quantity}, requested: {item.quantity}"
            )

    order = Order(user_id=current_user.id, shipping_address=data.shipping_address)
    session.add(order)
    await session.flush()

    for item in data.items:
        product = products.get(item.product_id)
        order_product = OrderProduct(
            order_id=order.id,
            product_id=item.product_id,
            quantity=item.quantity,
            price_at_purchase=float(product.price),
        )
        session.add(order_product)
        product.quantity -= item.quantity

    await session.commit()

    return await _get_order_with_products(session, order.id)


async def update_order_status(
    session: AsyncSession, order_id: int, data: OrderStatusUpdate, current_user: User
) -> Order:
    order = await _get_order_with_products(session, order_id)
    if not order:
        raise NotFoundException("Order not found")

    order.status = data.status
    await session.commit()
    await session.refresh(order)
    return order


async def cancel_order(
    session: AsyncSession, order_id: int, current_user: User
) -> None:
    order = await _get_order_with_products(session, order_id)
    if not order:
        raise NotFoundException("Order not found")

    if current_user.role != UserRole.admin and order.user_id != current_user.id:
        raise ForbiddenException("Access denied")

    if order.status in (OrderStatus.shipped, OrderStatus.delivered):
        raise BadRequestException(f'Cannot cancel order with status "{order.status}"')

    # Restore stock
    product_ids = [op.product_id for op in order.order_products]
    result = await session.execute(select(Product).where(Product.id.in_(product_ids)))
    products = {p.id: p for p in result.scalars().all()}

    for op in order.order_products:
        product = products.get(op.product_id)
        if product:
            product.quantity += op.quantity

    order.status = OrderStatus.cancelled
    await session.commit()
