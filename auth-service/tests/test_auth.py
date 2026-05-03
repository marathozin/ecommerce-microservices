from httpx import AsyncClient
from tests.conftest import auth_headers


class TestRegister:
    async def test_success(self, client: AsyncClient):
        resp = await client.post("/api/v1/auth/register", json={
            "email": "new@example.com",
            "full_name": "New User",
            "password": "password123",
        })
        assert resp.status_code == 201
        data = resp.json()
        assert data["email"] == "new@example.com"
        assert data["role"] == "customer"
        assert "hashed_password" not in data

    async def test_duplicate_email(self, client: AsyncClient, customer_user):
        resp = await client.post("/api/v1/auth/register", json={
            "email": "customer@example.com",
            "full_name": "Duplicate",
            "password": "password123",
        })
        assert resp.status_code == 409

    async def test_invalid_email(self, client: AsyncClient):
        resp = await client.post("/api/v1/auth/register", json={
            "email": "not-an-email",
            "full_name": "User",
            "password": "password123",
        })
        assert resp.status_code == 422


class TestLogin:
    async def test_success(self, client: AsyncClient, customer_user):
        resp = await client.post("/api/v1/auth/login", json={
            "email": "customer@example.com",
            "password": "password123",
        })
        assert resp.status_code == 200
        data = resp.json()
        assert "access_token" in data
        assert "refresh_token" in data
        assert data["token_type"] == "bearer"

    async def test_wrong_password(self, client: AsyncClient, customer_user):
        resp = await client.post("/api/v1/auth/login", json={
            "email": "customer@example.com",
            "password": "wrong",
        })
        assert resp.status_code == 401

    async def test_unknown_email(self, client: AsyncClient):
        resp = await client.post("/api/v1/auth/login", json={
            "email": "user@example.com",
            "password": "password123",
        })
        assert resp.status_code == 401

    async def test_inactive_user(self, client: AsyncClient, session, customer_user):
        customer_user.is_active = False
        await session.commit()

        resp = await client.post("/api/v1/auth/login", json={
            "email": "customer@example.com",
            "password": "password123",
        })
        assert resp.status_code == 401


class TestRefresh:
    async def test_success(self, client: AsyncClient, customer_user):
        login = await client.post("/api/v1/auth/login", json={
            "email": "customer@example.com",
            "password": "password123",
        })
        refresh_token = login.json()["refresh_token"]

        resp = await client.post("/api/v1/auth/refresh", json={"refresh_token": refresh_token})
        assert resp.status_code == 200
        assert "access_token" in resp.json()

    async def test_invalid_token(self, client: AsyncClient):
        resp = await client.post("/api/v1/auth/refresh", json={"refresh_token": "bad.token.here"})
        assert resp.status_code == 401


class TestLogout:
    async def test_success(self, client: AsyncClient, customer_token):
        resp = await client.post("/api/v1/auth/logout", headers=auth_headers(customer_token))
        assert resp.status_code == 204

    async def test_token_blacklisted_after_logout(self, client: AsyncClient, customer_token):
        await client.post(
            "/api/v1/auth/logout",
            headers=auth_headers(customer_token),
        )
        # Token should now be rejected
        response = await client.get(
            "/api/v1/users/me",
            headers=auth_headers(customer_token),
        )
        assert response.status_code == 401


class TestVerify:
    async def test_verify_valid_token(self, client: AsyncClient, customer_token, customer_user):
        resp = await client.post("/api/v1/auth/verify", json={"token": customer_token})
        assert resp.status_code == 200
        data = resp.json()
        assert data["user_id"] == customer_user.id
        assert data["role"] == "customer"
        assert data["is_active"] is True

    async def test_verify_invalid_token(self, client: AsyncClient):
        resp = await client.post("/api/v1/auth/verify", json={"token": "invalid.token"})
        assert resp.status_code == 401

    async def test_verify_blacklisted_token(self, client: AsyncClient, customer_token):
        await client.post("/api/v1/auth/logout", headers=auth_headers(customer_token))
        resp = await client.post("/api/v1/auth/verify", json={"token": customer_token})
        assert resp.status_code == 401
