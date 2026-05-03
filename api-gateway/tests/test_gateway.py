from unittest.mock import AsyncMock, MagicMock, patch

import httpx
import pytest
from httpx import AsyncClient, Response
from fastapi import HTTPException


VERIFY_PATH = "app.auth_middleware.verify_token"
PROXY_PATH  = "app.router.proxy_request"


class TestAuthMiddleware:
    async def test_public_route_no_token_needed(self, client: AsyncClient):
        with patch(VERIFY_PATH, new_callable=AsyncMock) as mock_verify, \
             patch(PROXY_PATH, new_callable=AsyncMock) as mock_proxy:
            mock_proxy.return_value = Response(200, json={"access_token": "tok"})

            await client.post("/api/v1/auth/login", json={
                "email": "a@b.com", "password": "pass"
            })
            mock_verify.assert_not_called()

    async def test_protected_route_requires_token(self, client: AsyncClient):
        resp = await client.get("/api/v1/users/me")
        assert resp.status_code == 401

    async def test_invalid_token_rejected(self, client: AsyncClient):
        with patch(VERIFY_PATH, side_effect=HTTPException(401, "Invalid token")):
            resp = await client.get(
                "/api/v1/users/me",
                headers={"Authorization": "Bearer bad.token"},
            )
            assert resp.status_code == 401

    async def test_valid_token_injects_headers(self, client: AsyncClient):
        captured = {}

        async def fake_proxy(request, target_url):
            captured.update(dict(request.headers))
            return Response(200, json={})

        with patch(VERIFY_PATH, new_callable=AsyncMock) as mock_verify, \
             patch(PROXY_PATH, side_effect=fake_proxy):
            mock_verify.return_value = {"user_id": 1, "role": "admin", "is_active": True}

            await client.get(
                "/api/v1/users/me",
                headers={"Authorization": "Bearer valid.token"},
            )

            assert captured.get("x-user-id") == "1"
            assert captured.get("x-user-role") == "admin"
            assert captured.get("x-user-active") == "true"


class TestProxyRouting:
    """Verify that gateway routes each path to the correct downstream service."""

    async def _protected_req(self, client, method, path, role="customer", **kwargs):
        with patch(VERIFY_PATH, new_callable=AsyncMock) as mock_verify, \
             patch(PROXY_PATH, new_callable=AsyncMock) as mock_proxy:
            mock_verify.return_value = {"user_id": 1, "role": role, "is_active": True}
            mock_proxy.return_value = Response(200, json={})

            await getattr(client, method)(
                path,
                headers={"Authorization": "Bearer valid.token"},
                **kwargs,
            )
            return mock_proxy

    async def _public_req(self, client, method, path, **kwargs):
        with patch(PROXY_PATH, new_callable=AsyncMock) as mock_proxy:
            mock_proxy.return_value = Response(200, json={})
            await getattr(client, method)(path, **kwargs)
            return mock_proxy

    async def test_users_route_to_auth_service(self, client: AsyncClient):
        mock_proxy = await self._protected_req(client, "get", "/api/v1/users/me")
        assert mock_proxy.call_args is not None
        target = mock_proxy.call_args.args[1]
        assert "auth" in target or "8001" in target

    async def test_orders_route_to_order_service(self, client: AsyncClient):
        mock_proxy = await self._protected_req(client, "get", "/api/v1/orders/")
        assert mock_proxy.call_args is not None
        target = mock_proxy.call_args.args[1]
        assert "order" in target or "8003" in target

    async def test_products_route_to_catalog_service(self, client: AsyncClient):
        mock_proxy = await self._public_req(client, "get", "/api/v1/products/")
        assert mock_proxy.call_args is not None
        target = mock_proxy.call_args.args[1]
        assert "catalog" in target or "8002" in target

    async def test_categories_route_to_catalog_service(self, client: AsyncClient):
        mock_proxy = await self._public_req(client, "get", "/api/v1/categories/")
        assert mock_proxy.call_args is not None
        target = mock_proxy.call_args.args[1]
        assert "catalog" in target or "8002" in target

    async def test_orders_protected_route_to_order_service(self, client: AsyncClient):
        mock_proxy = await self._protected_req(client, "get", "/api/v1/orders/")
        assert mock_proxy.call_args is not None
        target = mock_proxy.call_args.args[1]
        assert "order" in target or "8003" in target


class TestProxyErrorHandling:
    async def test_downstream_unavailable_returns_503(self, client: AsyncClient):
        with patch(VERIFY_PATH, new_callable=AsyncMock) as mock_verify, \
             patch(PROXY_PATH, side_effect=HTTPException(503, "Service unavailable")):
            mock_verify.return_value = {"user_id": 1, "role": "customer", "is_active": True}

            resp = await client.get(
                "/api/v1/users/me",
                headers={"Authorization": "Bearer valid.token"},
            )
            assert resp.status_code == 503


    async def test_connect_error_in_proxy_returns_503(self, client: AsyncClient):
        """Test proxy.py ConnectError handling directly."""
        from app.proxy import proxy_request

        mock_request = MagicMock()
        mock_request.method = "GET"
        mock_request.headers.items.return_value = []
        mock_request.query_params = {}
        mock_request.body = AsyncMock(return_value=b"")

        with patch("app.proxy.get_client", new_callable=AsyncMock) as mock_get_client:
            mock_client = AsyncMock()
            mock_client.request.side_effect = httpx.ConnectError("refused")
            mock_get_client.return_value = mock_client

            with pytest.raises(HTTPException) as exc_info:
                await proxy_request(mock_request, "http://some-service/path")
            assert exc_info.value.status_code == 503


class TestHealthEndpoint:
    async def test_health_ok(self, client: AsyncClient):
        resp = await client.get("/health")
        assert resp.status_code == 200
        assert resp.json()["status"] == "ok"
        assert resp.json()["service"] == "gateway"
