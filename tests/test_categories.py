from httpx import AsyncClient
from sqlalchemy.ext.asyncio import AsyncSession

from app.categories.models import Category
from conftest import auth_headers


async def create_category(session: AsyncSession, name: str, slug: str, parent_id=None):
    cat = Category(name=name, slug=slug, parent_id=parent_id)
    session.add(cat)
    await session.commit()
    await session.refresh(cat)
    return cat


class TestListCategories:
    async def test_list_returns_tree(self, client: AsyncClient, session: AsyncSession):
        parent = await create_category(session, "Electronics", "electronics")
        await create_category(session, "Phones", "phones", parent_id=parent.id)

        response = await client.get("/api/v1/categories/")
        assert response.status_code == 200
        data = response.json()

        root = next(c for c in data if c["slug"] == "electronics")
        assert len(root["children"]) == 1
        assert root["children"][0]["slug"] == "phones"

    async def test_list_public_no_auth(self, client: AsyncClient):
        response = await client.get("/api/v1/categories/")
        assert response.status_code == 200


class TestCreateCategory:
    async def test_create_success(self, client: AsyncClient, admin_token):
        response = await client.post(
            "/api/v1/categories/",
            headers=auth_headers(admin_token),
            json={"name": "Clothing", "slug": "clothing"},
        )
        assert response.status_code == 201
        data = response.json()
        assert data["name"] == "Clothing"
        assert data["slug"] == "clothing"
        assert data["parent_id"] is None

    async def test_create_with_parent(
        self, client: AsyncClient, admin_token, session: AsyncSession
    ):
        parent = await create_category(session, "Clothing", "clothing")
        response = await client.post(
            "/api/v1/categories/",
            headers=auth_headers(admin_token),
            json={"name": "T-Shirts", "slug": "t-shirts", "parent_id": parent.id},
        )
        assert response.status_code == 201
        assert response.json()["parent_id"] == parent.id

    async def test_create_duplicate_slug(
        self, client: AsyncClient, admin_token, session: AsyncSession
    ):
        await create_category(session, "Clothing", "clothing")
        response = await client.post(
            "/api/v1/categories/",
            headers=auth_headers(admin_token),
            json={"name": "Other Clothing", "slug": "clothing"},
        )
        assert response.status_code == 409

    async def test_create_forbidden_for_customer(
        self, client: AsyncClient, customer_token
    ):
        response = await client.post(
            "/api/v1/categories/",
            headers=auth_headers(customer_token),
            json={"name": "Clothing", "slug": "clothing"},
        )
        assert response.status_code == 403


class TestUpdateCategory:
    async def test_update_name(
        self, client: AsyncClient, admin_token, session: AsyncSession
    ):
        cat = await create_category(session, "Old Name", "old-name")
        response = await client.patch(
            f"/api/v1/categories/{cat.id}",
            headers=auth_headers(admin_token),
            json={"name": "New Name"},
        )
        assert response.status_code == 200
        assert response.json()["name"] == "New Name"

    async def test_update_not_found(self, client: AsyncClient, admin_token):
        response = await client.patch(
            "/api/v1/categories/99999",
            headers=auth_headers(admin_token),
            json={"name": "Whatever"},
        )
        assert response.status_code == 404


class TestDeleteCategory:
    async def test_delete_success(
        self, client: AsyncClient, admin_token, session: AsyncSession
    ):
        cat = await create_category(session, "ToDelete", "to-delete")
        response = await client.delete(
            f"/api/v1/categories/{cat.id}",
            headers=auth_headers(admin_token),
        )
        assert response.status_code == 204

    async def test_delete_not_found(self, client: AsyncClient, admin_token):
        response = await client.delete(
            "/api/v1/categories/99999",
            headers=auth_headers(admin_token),
        )
        assert response.status_code == 404
