from unittest.mock import AsyncMock, patch

import pytest_asyncio
from httpx import ASGITransport, AsyncClient
from fakeredis.aioredis import FakeRedis
from sqlalchemy.ext.asyncio import AsyncSession, async_sessionmaker, create_async_engine

from app.config import Settings
from app.database import Base
from app.database import get_async_session

from app.main import app
from app.redis import get_redis

test_settings = Settings(_env_file=".env.test")


@pytest_asyncio.fixture
async def engine():
    engine = create_async_engine(test_settings.database_url, echo=False)
    async with engine.begin() as conn:
        await conn.run_sync(Base.metadata.create_all)

    yield engine

    async with engine.begin() as conn:
        await conn.run_sync(Base.metadata.drop_all)

    await engine.dispose()


@pytest_asyncio.fixture
async def session(engine):
    session_maker = async_sessionmaker(
        engine, class_=AsyncSession, expire_on_commit=False
    )
    async with session_maker() as s:
        yield s


@pytest_asyncio.fixture
async def fake_redis():
    redis = FakeRedis(decode_responses=True)
    yield redis
    await redis.flushall()
    await redis.aclose()


@pytest_asyncio.fixture
async def client(engine, fake_redis):
    maker = async_sessionmaker(engine, class_=AsyncSession, expire_on_commit=False)

    async def override_session():
        async with maker() as s:
            yield s

    async def override_redis():
        return fake_redis

    # Mock RabbitMQ so tests don't need a real broker
    with patch("app.messaging.connect", new_callable=AsyncMock), \
         patch("app.messaging.disconnect", new_callable=AsyncMock), \
         patch("app.messaging.publish", new_callable=AsyncMock):

        app.dependency_overrides[get_async_session] = override_session
        app.dependency_overrides[get_redis] = override_redis

        async with AsyncClient(transport=ASGITransport(app=app), base_url="http://test", follow_redirects=True) as ac:
            yield ac

        app.dependency_overrides.clear()