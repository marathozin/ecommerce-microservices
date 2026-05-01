import json
import logging

import aio_pika
from aio_pika import DeliveryMode, ExchangeType, Message

from app.config import settings

logger = logging.getLogger(__name__)

_connection: aio_pika.RobustConnection | None = None
_channel: aio_pika.RobustChannel | None = None


async def connect() -> None:
    global _connection, _channel
    _connection = await aio_pika.connect_robust(settings.RABBITMQ_URL)
    _channel = await _connection.channel()
    await _channel.declare_exchange("auth", ExchangeType.TOPIC, durable=True)
    logger.info("RabbitMQ connected (auth-service)")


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
