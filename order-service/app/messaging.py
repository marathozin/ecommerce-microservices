import json
import logging

import aio_pika
from aio_pika import DeliveryMode, ExchangeType, Message
from aio_pika.abc import AbstractIncomingMessage

from app.config import settings

from shared.events import RoutingKey, Exchange

logger = logging.getLogger(__name__)

_connection: aio_pika.RobustConnection | None = None
_channel: aio_pika.RobustChannel | None = None


async def connect() -> None:
    global _connection, _channel
    _connection = await aio_pika.connect_robust(settings.RABBITMQ_URL)
    _channel = await _connection.channel()
    await _channel.set_qos(prefetch_count=10)

    orders_exchange  = await _channel.declare_exchange("orders",  ExchangeType.TOPIC, durable=True)
    catalog_exchange = await _channel.declare_exchange("catalog", ExchangeType.TOPIC, durable=True)
    auth_exchange    = await _channel.declare_exchange("auth",    ExchangeType.TOPIC, durable=True)

    # Queue: order-service listens for catalog responses
    catalog_queue = await _channel.declare_queue("order.catalog_responses", durable=True)
    await catalog_queue.bind(catalog_exchange, routing_key=RoutingKey.ORDER_CONFIRMED)
    await catalog_queue.bind(catalog_exchange, routing_key=RoutingKey.ORDER_REJECTED)
    await catalog_queue.consume(_on_catalog_event)

    # Queue: order-service listens for auth events
    auth_queue = await _channel.declare_queue("order.auth_events", durable=True)
    await auth_queue.bind(auth_exchange, routing_key=RoutingKey.USER_DEACTIVATED)
    await auth_queue.consume(_on_auth_event)

    logger.info("RabbitMQ connected (order-service)")


async def disconnect() -> None:
    if _connection:
        await _connection.close()


async def publish(exchange_name: str, routing_key: str, payload: dict) -> None:
    if _channel is None:
        raise RuntimeError("RabbitMQ channel is not initialized")
    exchange = await _channel.get_exchange(exchange_name)
    message = Message(
        body=json.dumps(payload).encode(),
        delivery_mode=DeliveryMode.PERSISTENT,
        content_type="application/json",
    )
    await exchange.publish(message, routing_key=routing_key)
    logger.debug("Published [%s] %s", routing_key, payload)


async def _on_catalog_event(message: AbstractIncomingMessage) -> None:
    async with message.process():
        try:
            payload = json.loads(message.body)
            routing_key = message.routing_key
            logger.info("Received [%s]: %s", routing_key, payload)

            from app.database import async_session_maker
            from app.orders.service import apply_order_confirmed, apply_order_rejected

            async with async_session_maker() as session:
                if routing_key == "order.confirmed":
                    await apply_order_confirmed(session, payload["order_id"])
                elif routing_key == "order.rejected":
                    await apply_order_rejected(session, payload["order_id"], payload["reason"])

        except Exception as e:
            logger.exception("Error processing catalog event: %s", e)
            raise


async def _on_auth_event(message: AbstractIncomingMessage) -> None:
    async with message.process():
        try:
            payload = json.loads(message.body)
            logger.info("Received [%s]: %s", message.routing_key, payload)

            from app.database import async_session_maker
            from app.orders.service import cancel_orders_for_user

            async with async_session_maker() as session:
                if message.routing_key == "user.deactivated":
                    await cancel_orders_for_user(session, payload["user_id"])

        except Exception as e:
            logger.exception("Error processing auth event: %s", e)
            raise
