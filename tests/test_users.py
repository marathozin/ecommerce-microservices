from httpx import AsyncClient

from conftest import auth_headers


class TestGetMe:
    async def test_get_me_success(
        self, client: AsyncClient, customer_token, customer_user
    ):
        response = await client.get(
            "/api/v1/users/me",
            headers=auth_headers(customer_token),
        )
        assert response.status_code == 200
        data = response.json()
        assert data["email"] == customer_user.email
        assert data["full_name"] == customer_user.full_name

    async def test_get_me_unauthorized(self, client: AsyncClient):
        response = await client.get("/api/v1/users/me")
        assert response.status_code == 401


class TestUpdateMe:
    async def test_update_full_name(self, client: AsyncClient, customer_token):
        response = await client.patch(
            "/api/v1/users/me",
            headers=auth_headers(customer_token),
            json={"full_name": "Updated Name"},
        )
        assert response.status_code == 200
        assert response.json()["full_name"] == "Updated Name"

    async def test_update_email(self, client: AsyncClient, customer_token):
        response = await client.patch(
            "/api/v1/users/me",
            headers=auth_headers(customer_token),
            json={"email": "newemail@example.com"},
        )
        assert response.status_code == 200
        assert response.json()["email"] == "newemail@example.com"

    async def test_update_email_conflict(
        self, client: AsyncClient, customer_token, admin_user
    ):
        # admin_user already has admin@example.com
        response = await client.patch(
            "/api/v1/users/me",
            headers=auth_headers(customer_token),
            json={"email": "admin@example.com"},
        )
        assert response.status_code == 409


class TestAdminUsers:
    async def test_list_users_as_admin(
        self, client: AsyncClient, admin_token, customer_user
    ):
        response = await client.get(
            "/api/v1/users/",
            headers=auth_headers(admin_token),
        )
        assert response.status_code == 200
        data = response.json()
        assert "items" in data
        assert data["total"] >= 1

    async def test_list_users_forbidden_for_customer(
        self, client: AsyncClient, customer_token
    ):
        response = await client.get(
            "/api/v1/users/",
            headers=auth_headers(customer_token),
        )
        assert response.status_code == 403

    async def test_admin_update_user_role(
        self, client: AsyncClient, admin_token, customer_user
    ):
        response = await client.patch(
            f"/api/v1/users/{customer_user.id}",
            headers=auth_headers(admin_token),
            json={"role": "admin"},
        )
        assert response.status_code == 200
        assert response.json()["role"] == "admin"

    async def test_get_user_by_id_not_found(self, client: AsyncClient, admin_token):
        response = await client.get(
            "/api/v1/users/99999",
            headers=auth_headers(admin_token),
        )
        assert response.status_code == 404
