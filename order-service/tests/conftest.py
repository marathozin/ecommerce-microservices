from unittest.mock import AsyncMock, patch

import pytest_asyncio
from httpx import ASGITransport, AsyncClient
from sqlalchemy.ext.asyncio import AsyncSession, async_sessionmaker, create_async_engine

from app.config import Settings
from app.database import Base, get_async_session

test_settings = Settings(_env_file=".env.test")

# User identity injected by gateway as headers
CUSTOMER_HEADERS = {
    "x-user-id": "1",
    "x-user-role": "customer",
    "x-user-active": "true",
}
ADMIN_HEADERS = {
    "x-user-id": "2",
    "x-user-role": "admin",
    "x-user-active": "true",
}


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
async def client(engine):
    maker = async_sessionmaker(engine, class_=AsyncSession, expire_on_commit=False)

    async def override_session():
        async with maker() as s:
            yield s

    with patch("app.messaging.connect", new_callable=AsyncMock), \
         patch("app.messaging.disconnect", new_callable=AsyncMock), \
         patch("app.messaging.publish", new_callable=AsyncMock):

        from app.main import app
        app.dependency_overrides[get_async_session] = override_session

        async with AsyncClient(transport=ASGITransport(app=app), base_url="http://test") as ac:
            yield ac

        app.dependency_overrides.clear()
