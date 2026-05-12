"""
Handlers for incoming RabbitMQ events.
Separated from messaging.py to keep connection logic clean.
"""
import logging

from sqlalchemy import select

from app.database import async_session_maker
from app.messaging import publish
from app.products.models import Product

from shared.events import RoutingKey, Exchange

logger = logging.getLogger(__name__)


async def handle_order_created(payload: dict) -> None:
    """
    Triggered by order.created event.
    Checks stock and either confirms or rejects the order.
    """
    order_id = payload["order_id"]
    items = payload["items"]  # [{product_id, quantity}, ...]

    async with async_session_maker() as session:
        product_ids = [item["product_id"] for item in items]
        result = await session.execute(
            select(Product).where(Product.id.in_(product_ids), Product.is_active == True)
        )
        products = {p.id: p for p in result.scalars().all()}

        # Validate all items
        for item in items:
            product = products.get(item["product_id"])
            if not product:
                logger.warning("Order %s rejected: product %s not found", order_id, item["product_id"])
                await publish(
                    exchange_name=Exchange.CATALOG,
                    routing_key=RoutingKey.ORDER_REJECTED,
                    payload={
                        "order_id": order_id,
                        "reason": f"Product {item['product_id']} not found or inactive",
                    },
                )
                return

            if product.quantity < item["quantity"]:
                logger.warning(
                    "Order %s rejected: insufficient stock for product %s", order_id, product.id
                )
                await publish(
                    exchange_name=Exchange.CATALOG,
                    routing_key=RoutingKey.ORDER_REJECTED,
                    payload={
                        "order_id": order_id,
                        "reason": (
                            f"Insufficient stock for '{product.title}'. "
                            f"Available: {product.quantity}, requested: {item['quantity']}"
                        ),
                    },
                )
                return

        # All checks passed - decrement stock
        for item in items:
            products[item["product_id"]].quantity -= item["quantity"]

        await session.commit()

        logger.info("Order %s confirmed, stock decremented", order_id)
        await publish(
            exchange_name=Exchange.CATALOG,
            routing_key=RoutingKey.ORDER_CONFIRMED,
            payload={"order_id": order_id},
        )


async def handle_order_cancelled(payload: dict) -> None:
    """
    Triggered by order.cancelled event.
    Restores stock for all items in the order.
    """
    order_id = payload["order_id"]
    items = payload["items"]

    async with async_session_maker() as session:
        product_ids = [item["product_id"] for item in items]
        result = await session.execute(
            select(Product).where(Product.id.in_(product_ids))
        )
        products = {p.id: p for p in result.scalars().all()}

        for item in items:
            product = products.get(item["product_id"])
            if product:
                product.quantity += item["quantity"]

        await session.commit()
        logger.info("Order %s cancelled, stock restored", order_id)
