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

    # Declare exchanges
    orders_exchange = await _channel.declare_exchange("orders", ExchangeType.TOPIC, durable=True)
    catalog_exchange = await _channel.declare_exchange("catalog", ExchangeType.TOPIC, durable=True)

    # Queue: catalog listens to order events
    queue = await _channel.declare_queue("catalog.order_events", durable=True)
    await queue.bind(orders_exchange, routing_key=RoutingKey.ORDER_CREATED)
    await queue.bind(orders_exchange, routing_key=RoutingKey.ORDER_CANCELLED)

    await queue.consume(_on_order_event)
    logger.info("RabbitMQ connected (catalog-service)")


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


async def _on_order_event(message: AbstractIncomingMessage) -> None:
    async with message.process():
        try:
            payload = json.loads(message.body)
            routing_key = message.routing_key
            logger.info("Received [%s]: %s", routing_key, payload)

            # Import here to avoid circular imports
            from app.messaging_handlers import handle_order_created, handle_order_cancelled

            if routing_key == "order.created":
                await handle_order_created(payload)
            elif routing_key == "order.cancelled":
                await handle_order_cancelled(payload)

        except Exception as e:
            logger.exception("Error processing message [%s]: %s", message.routing_key, e)
            raise
