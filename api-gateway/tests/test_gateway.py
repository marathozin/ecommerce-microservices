import json
from unittest.mock import AsyncMock, MagicMock, patch

import httpx
import pytest
from httpx import AsyncClient, Response


def _mock_verify(user_id: int = 1, role: str = "customer", is_active: bool = True):
    """Return a mock that simulates a successful /auth/verify response."""
    return AsyncMock(return_value=Response(
        200,
        json={"user_id": user_id, "role": role, "is_active": is_active},
    ))


def _mock_downstream(status_code: int = 200, body: dict | None = None):
    return AsyncMock(return_value=Response(status_code, json=body or {}))


class TestAuthMiddleware:
    async def test_public_route_no_token_needed(self, client: AsyncClient):
        with patch("app.auth_middleware.verify_token", new_callable=AsyncMock) as mock_verify, \
             patch("app.proxy.proxy_request", new_callable=AsyncMock) as mock_proxy:
            mock_proxy.return_value = Response(200, json={"access_token": "token"})

            resp = await client.post("/api/v1/auth/login", json={
                "email": "a@b.com", "password": "pass"
            })
            # verify_token should not be called for public routes
            mock_verify.assert_not_called()

    async def test_protected_route_requires_token(self, client: AsyncClient):
        resp = await client.get("/api/v1/orders")
        assert resp.status_code == 401

    async def test_invalid_token_rejected(self, client: AsyncClient):
        with patch("app.auth_middleware.verify_token", side_effect=httpx.HTTPStatusError(
            "401", request=MagicMock(), response=Response(401, json={"detail": "Invalid token"})
        )):
            resp = await client.get(
                "/api/v1/orders",
                headers={"Authorization": "Bearer bad.token"},
            )
            assert resp.status_code in (401, 500)

    async def test_valid_token_injects_headers(self, client: AsyncClient):
        captured_headers = {}

        async def fake_proxy(request, target_url):
            captured_headers.update(dict(request.headers))
            return Response(200, json=[])

        with patch("app.auth_middleware.verify_token", new_callable=AsyncMock) as mock_verify, \
             patch("app.proxy.proxy_request", side_effect=fake_proxy):
            mock_verify.return_value = {"user_id": 1, "role": "admin", "is_active": True}

            await client.get(
                "/api/v1/orders",
                headers={"Authorization": "Bearer valid.token"},
            )
            assert captured_headers.get("x-user-id") == "1"
            assert captured_headers.get("x-user-role") == "admin"
            assert captured_headers.get("x-user-active") == "true"


class TestProxyRouting:
    """Verify that gateway routes requests to the correct downstream service."""

    async def _req(self, client, method, path, token="valid.token", **kwargs):
        with patch("app.auth_middleware.verify_token", new_callable=AsyncMock) as mock_verify, \
             patch("app.proxy.proxy_request", new_callable=AsyncMock) as mock_proxy:
            mock_verify.return_value = {"user_id": 1, "role": "customer", "is_active": True}
            mock_proxy.return_value = Response(200, json={})

            await getattr(client, method)(
                path,
                headers={"Authorization": f"Bearer {token}"},
                **kwargs,
            )
            return mock_proxy

    async def test_orders_route_to_order_service(self, client: AsyncClient):
        mock_proxy = await self._req(client, "get", "/api/v1/orders")
        target = mock_proxy.call_args.args[1]
        assert "order-service" in target or "8003" in target or "order" in target

    async def test_products_route_to_catalog_service(self, client: AsyncClient):
        mock_proxy = await self._req(client, "get", "/api/v1/products")
        target = mock_proxy.call_args.args[1]
        assert "catalog" in target or "8002" in target

    async def test_categories_route_to_catalog_service(self, client: AsyncClient):
        mock_proxy = await self._req(client, "get", "/api/v1/categories")
        target = mock_proxy.call_args.args[1]
        assert "catalog" in target or "8002" in target

    async def test_users_route_to_auth_service(self, client: AsyncClient):
        mock_proxy = await self._req(client, "get", "/api/v1/users/me")
        target = mock_proxy.call_args.args[1]
        assert "auth" in target or "8001" in target


class TestProxyErrorHandling:
    async def test_service_unavailable_returns_503(self, client: AsyncClient):
        with patch("app.auth_middleware.verify_token", new_callable=AsyncMock) as mock_verify, \
             patch("app.proxy.proxy_request", side_effect=httpx.ConnectError("refused")):
            mock_verify.return_value = {"user_id": 1, "role": "customer", "is_active": True}

            resp = await client.get(
                "/api/v1/orders",
                headers={"Authorization": "Bearer valid.token"},
            )
            assert resp.status_code == 503

    async def test_auth_service_down_returns_503(self, client: AsyncClient):
        with patch("app.auth_middleware.verify_token",
                   side_effect=httpx.RequestError("connection refused")):
            resp = await client.get(
                "/api/v1/orders",
                headers={"Authorization": "Bearer valid.token"},
            )
            assert resp.status_code in (401, 503)


class TestHealthEndpoint:
    async def test_health_ok(self, client: AsyncClient):
        resp = await client.get("/health")
        assert resp.status_code == 200
        assert resp.json()["status"] == "ok"
        assert resp.json()["service"] == "gateway"
