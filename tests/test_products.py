from httpx import AsyncClient
from sqlalchemy.ext.asyncio import AsyncSession

from app.products.models import Product
from conftest import auth_headers

PRODUCT_PAYLOAD = {
    "title": "Ceramic Coffee Mug",
    "slug": "coffee-mug",
    "description": "A plain white mug",
    "price": 100.00,
    "sku": "MUG-001",
    "quantity": 10,
    "is_active": True,
}


async def create_product(session: AsyncSession, **kwargs) -> Product:
    data = {**PRODUCT_PAYLOAD, **kwargs}
    product = Product(**data)
    session.add(product)
    await session.commit()
    await session.refresh(product)
    return product


class TestListProducts:
    async def test_list_public(self, client: AsyncClient):
        response = await client.get("/api/v1/products/")
        assert response.status_code == 200
        data = response.json()
        assert "items" in data
        assert "total" in data

    async def test_list_pagination(self, client: AsyncClient, session: AsyncSession):
        for i in range(5):
            await create_product(session, slug=f"product-{i}", sku=f"SKU-{i}")

        response = await client.get("/api/v1/products/?limit=2&offset=0")
        assert response.status_code == 200
        data = response.json()
        assert len(data["items"]) == 2
        assert data["total"] == 5

    async def test_list_filter_by_category(
        self, client: AsyncClient, session: AsyncSession
    ):
        from app.categories.models import Category

        category = Category(name="Electronics", slug="electronics")
        session.add(category)
        await session.commit()
        await session.refresh(category)

        await create_product(session, slug="prod-cat-1", sku="CAT-1", category_id=1)
        await create_product(session, slug="prod-no-cat", sku="NO-CAT")

        response = await client.get(f"/api/v1/products/?category_id={category.id}")
        assert response.status_code == 200
        data = response.json()
        assert len(data["items"]) == 1
        assert all(p["category_id"] == 1 for p in data["items"])

    async def test_inactive_products_not_listed(
        self, client: AsyncClient, session: AsyncSession
    ):
        await create_product(
            session, slug="active-prod", sku="ACTIVE-1", is_active=True
        )
        await create_product(
            session, slug="inactive-prod", sku="INACTIVE-1", is_active=False
        )

        response = await client.get("/api/v1/products/")
        slugs = [p["slug"] for p in response.json()["items"]]
        assert "active-prod" in slugs
        assert "inactive-prod" not in slugs


class TestGetProduct:
    async def test_get_by_id(self, client: AsyncClient, session: AsyncSession):
        product = await create_product(session)
        response = await client.get(f"/api/v1/products/{product.id}")
        assert response.status_code == 200
        assert response.json()["slug"] == product.slug

    async def test_get_not_found(self, client: AsyncClient):
        response = await client.get("/api/v1/products/99999")
        assert response.status_code == 404


class TestCreateProduct:
    async def test_create_success(self, client: AsyncClient, admin_token):
        response = await client.post(
            "/api/v1/products/",
            headers=auth_headers(admin_token),
            json=PRODUCT_PAYLOAD,
        )
        assert response.status_code == 201
        data = response.json()
        assert data["slug"] == "coffee-mug"
        assert data["price"] == 100.0
        assert data["quantity"] == 10

    async def test_create_with_images(self, client: AsyncClient, admin_token):
        payload = {
            **PRODUCT_PAYLOAD,
            "images": [
                {
                    "url": "http://example.com/img1.jpg",
                    "is_main": True,
                    "alt_text": "Main",
                },
                {"url": "http://example.com/img2.jpg", "is_main": False},
            ],
        }
        response = await client.post(
            "/api/v1/products/",
            headers=auth_headers(admin_token),
            json=payload,
        )
        assert response.status_code == 201
        assert len(response.json()["images"]) == 2

    async def test_create_duplicate_slug(
        self, client: AsyncClient, admin_token, session: AsyncSession
    ):
        await create_product(session)
        response = await client.post(
            "/api/v1/products/",
            headers=auth_headers(admin_token),
            json=PRODUCT_PAYLOAD,
        )
        assert response.status_code == 409

    async def test_create_duplicate_sku(
        self, client: AsyncClient, admin_token, session: AsyncSession
    ):
        await create_product(session)
        payload = {**PRODUCT_PAYLOAD, "slug": "other-slug"}
        response = await client.post(
            "/api/v1/products/",
            headers=auth_headers(admin_token),
            json=payload,
        )
        assert response.status_code == 409

    async def test_create_forbidden_for_customer(
        self, client: AsyncClient, customer_token
    ):
        response = await client.post(
            "/api/v1/products/",
            headers=auth_headers(customer_token),
            json=PRODUCT_PAYLOAD,
        )
        assert response.status_code == 403


class TestUpdateProduct:
    async def test_update_price(
        self, client: AsyncClient, admin_token, session: AsyncSession
    ):
        product = await create_product(session)
        response = await client.patch(
            f"/api/v1/products/{product.id}",
            headers=auth_headers(admin_token),
            json={"price": 500.99},
        )
        assert response.status_code == 200
        assert response.json()["price"] == 500.99

    async def test_update_not_found(self, client: AsyncClient, admin_token):
        response = await client.patch(
            "/api/v1/products/99999",
            headers=auth_headers(admin_token),
            json={"price": 100},
        )
        assert response.status_code == 404


class TestDeleteProduct:
    async def test_soft_delete(
        self, client: AsyncClient, admin_token, session: AsyncSession
    ):
        product = await create_product(session)

        response = await client.delete(
            f"/api/v1/products/{product.id}",
            headers=auth_headers(admin_token),
        )
        assert response.status_code == 204

        # Should no longer appear in listings
        response = await client.get(f"/api/v1/products/{product.id}")
        assert response.status_code == 404

    async def test_delete_not_found(self, client: AsyncClient, admin_token):
        response = await client.delete(
            "/api/v1/products/99999",
            headers=auth_headers(admin_token),
        )
        assert response.status_code == 404
