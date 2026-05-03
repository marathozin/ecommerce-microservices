from unittest.mock import AsyncMock, patch

import pytest_asyncio
from httpx import ASGITransport, AsyncClient
from sqlalchemy.ext.asyncio import AsyncSession, async_sessionmaker, create_async_engine

from app.config import Settings
from app.database import Base
from app.users.models import User, UserRole
from app.auth.service import hash_password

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


@pytest_asyncio.fixture(scope="function", autouse=True)
async def clean_state(engine):
    from app.auth import router as auth_router
    auth_router._blacklist.clear()
    auth_router._refresh_store.clear()

    yield

    async with engine.begin() as conn:
        for table in reversed(Base.metadata.sorted_tables):
            await conn.execute(table.delete())

    auth_router._blacklist.clear()
    auth_router._refresh_store.clear()


@pytest_asyncio.fixture
async def session(engine):
    session_maker = async_sessionmaker(
        engine, class_=AsyncSession, expire_on_commit=False
    )
    async with session_maker() as s:
        yield s


@pytest_asyncio.fixture(scope="function")
async def client(engine):
    maker = async_sessionmaker(engine, class_=AsyncSession, expire_on_commit=False)

    async def override_session():
        async with maker() as s:
            yield s

    # Mock RabbitMQ so tests don't need a real broker
    with patch("app.messaging.connect", new_callable=AsyncMock), \
         patch("app.messaging.disconnect", new_callable=AsyncMock), \
         patch("app.messaging.publish", new_callable=AsyncMock):

        from app.main import app
        from app.database import get_async_session
        app.dependency_overrides[get_async_session] = override_session

        async with AsyncClient(transport=ASGITransport(app=app), base_url="http://test") as ac:
            yield ac

        app.dependency_overrides.clear()


@pytest_asyncio.fixture
async def customer_user(session: AsyncSession) -> User:
    user = User(
        email="customer@example.com",
        full_name="Test Customer",
        hashed_password=hash_password("password123"),
        role=UserRole.customer,
        is_active=True,
    )
    session.add(user)
    await session.commit()
    await session.refresh(user)
    return user


@pytest_asyncio.fixture
async def admin_user(session: AsyncSession) -> User:
    user = User(
        email="admin@example.com",
        full_name="Test Admin",
        hashed_password=hash_password("password123"),
        role=UserRole.admin,
        is_active=True,
    )
    session.add(user)
    await session.commit()
    await session.refresh(user)
    return user


@pytest_asyncio.fixture
async def customer_token(client: AsyncClient, customer_user: User) -> str:
    response = await client.post(
        "/api/v1/auth/login",
        json={
            "email": "customer@example.com",
            "password": "password123",
        },
    )
    return response.json()["access_token"]


@pytest_asyncio.fixture
async def admin_token(client: AsyncClient, admin_user: User) -> str:
    response = await client.post(
        "/api/v1/auth/login",
        json={
            "email": "admin@example.com",
            "password": "password123",
        },
    )
    return response.json()["access_token"]


def auth_headers(token: str) -> dict:
    return {"Authorization": f"Bearer {token}"}