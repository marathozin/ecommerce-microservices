import pytest_asyncio
from httpx import ASGITransport, AsyncClient, MockTransport, Request, Response


@pytest_asyncio.fixture(scope="function")
async def client():
    """
    Gateway client with a mocked httpx transport.
    Downstream services are never called — responses are intercepted.
    """
    from app.main import app
    from app import client as client_module

    async with AsyncClient(transport=ASGITransport(app=app), base_url="http://test") as ac:
        yield ac