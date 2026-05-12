from unittest.mock import AsyncMock, patch

from httpx import AsyncClient
from sqlalchemy.ext.asyncio import AsyncSession

from tests.conftest import auth_headers

from shared.events import RoutingKey, Exchange


class TestGetMe:
    async def test_success(self, client: AsyncClient, customer_token, customer_user):
        resp = await client.get("/api/v1/users/me", headers=auth_headers(customer_token))
        assert resp.status_code == 200
        assert resp.json()["email"] == customer_user.email

    async def test_unauthorized(self, client: AsyncClient):
        resp = await client.get("/api/v1/users/me")
        assert resp.status_code == 401


class TestUpdateMe:
    async def test_update_full_name(self, client: AsyncClient, customer_token):
        resp = await client.patch(
            "/api/v1/users/me",
            headers=auth_headers(customer_token),
            json={"full_name": "Updated Name"},
        )
        assert resp.status_code == 200
        assert resp.json()["full_name"] == "Updated Name"

    async def test_update_email_conflict(
        self, client: AsyncClient, customer_token, admin_user
    ):
        resp = await client.patch(
            "/api/v1/users/me",
            headers=auth_headers(customer_token),
            json={"email": "admin@example.com"},
        )
        assert resp.status_code == 409


class TestAdminUsers:
    async def test_list_users(self, client: AsyncClient, admin_token, customer_user):
        resp = await client.get("/api/v1/users/", headers=auth_headers(admin_token))
        assert resp.status_code == 200
        assert resp.json()["total"] >= 1

    async def test_list_forbidden_for_customer(self, client: AsyncClient, customer_token):
        resp = await client.get("/api/v1/users/", headers=auth_headers(customer_token))
        assert resp.status_code == 403

    async def test_get_user_not_found(self, client: AsyncClient, admin_token):
        resp = await client.get("/api/v1/users/99999", headers=auth_headers(admin_token))
        assert resp.status_code == 404

    async def test_deactivate_user_publishes_event(
        self, client: AsyncClient, admin_token, customer_user
    ):
        with patch("app.users.service.publish", new_callable=AsyncMock) as mock_publish:
            resp = await client.patch(
                f"/api/v1/users/{customer_user.id}",
                headers=auth_headers(admin_token),
                json={"is_active": False},
            )
            assert resp.status_code == 200
            assert resp.json()["is_active"] is False
            mock_publish.assert_awaited_once_with(
                exchange_name=Exchange.AUTH,
                routing_key=RoutingKey.USER_DEACTIVATED,
                payload={"user_id": customer_user.id},
            )

    async def test_update_role(
        self, client: AsyncClient, admin_token, customer_user
    ):
        resp = await client.patch(
            f"/api/v1/users/{customer_user.id}",
            headers=auth_headers(admin_token),
            json={"role": "admin"},
        )
        assert resp.status_code == 200
        assert resp.json()["role"] == "admin"
