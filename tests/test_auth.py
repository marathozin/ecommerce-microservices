from httpx import AsyncClient

from conftest import auth_headers


class TestRegister:
    async def test_register_success(self, client: AsyncClient):
        response = await client.post(
            "/api/v1/auth/register",
            json={
                "email": "newuser@example.com",
                "full_name": "New User",
                "password": "password123",
            },
        )
        assert response.status_code == 201
        data = response.json()
        assert data["email"] == "newuser@example.com"
        assert data["full_name"] == "New User"
        assert data["role"] == "customer"
        assert "hashed_password" not in data

    async def test_register_duplicate_email(self, client: AsyncClient, customer_user):
        response = await client.post(
            "/api/v1/auth/register",
            json={
                "email": "customer@example.com",
                "full_name": "Another User",
                "password": "password123",
            },
        )
        assert response.status_code == 409

    async def test_register_invalid_email(self, client: AsyncClient):
        response = await client.post(
            "/api/v1/auth/register",
            json={
                "email": "not-email",
                "full_name": "User",
                "password": "password123",
            },
        )
        assert response.status_code == 422


class TestLogin:
    async def test_login_success(self, client: AsyncClient, customer_user):
        response = await client.post(
            "/api/v1/auth/login",
            json={
                "email": "customer@example.com",
                "password": "password123",
            },
        )
        assert response.status_code == 200
        data = response.json()
        assert "access_token" in data
        assert "refresh_token" in data
        assert data["token_type"] == "bearer"

    async def test_login_wrong_password(self, client: AsyncClient, customer_user):
        response = await client.post(
            "/api/v1/auth/login",
            json={
                "email": "customer@example.com",
                "password": "wrongpassword",
            },
        )
        assert response.status_code == 401

    async def test_login_unknown_email(self, client: AsyncClient):
        response = await client.post(
            "/api/v1/auth/login",
            json={
                "email": "google@gmail.com",
                "password": "password123",
            },
        )
        assert response.status_code == 401


class TestRefresh:
    async def test_refresh_success(self, client: AsyncClient, customer_user):
        login = await client.post(
            "/api/v1/auth/login",
            json={
                "email": "customer@example.com",
                "password": "password123",
            },
        )
        refresh_token = login.json()["refresh_token"]

        response = await client.post(
            "/api/v1/auth/refresh",
            json={
                "refresh_token": refresh_token,
            },
        )
        assert response.status_code == 200
        assert "access_token" in response.json()

    async def test_refresh_invalid_token(self, client: AsyncClient):
        response = await client.post(
            "/api/v1/auth/refresh",
            json={
                "refresh_token": "invalid.token.here",
            },
        )
        assert response.status_code == 401


class TestLogout:
    async def test_logout_success(self, client: AsyncClient, customer_token):
        response = await client.post(
            "/api/v1/auth/logout",
            headers=auth_headers(customer_token),
        )
        assert response.status_code == 204

    async def test_token_blacklisted_after_logout(
        self, client: AsyncClient, customer_token
    ):
        await client.post(
            "/api/v1/auth/logout",
            headers=auth_headers(customer_token),
        )

        response = await client.get(
            "/api/v1/users/me",
            headers=auth_headers(customer_token),
        )
        assert response.status_code == 401
