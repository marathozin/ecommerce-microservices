from httpx import AsyncClient
from sqlalchemy.ext.asyncio import AsyncSession

from app.products.models import Product
from conftest import auth_headers

PRODUCT_DEFAULTS = {
    "title": "Test Product",
    "slug": "test-product",
    "price": 1000.0,
    "sku": "TEST-001",
    "quantity": 20,
    "is_active": True,
}


async def create_product(session: AsyncSession, **kwargs) -> Product:
    data = {**PRODUCT_DEFAULTS, **kwargs}
    product = Product(**data)
    session.add(product)
    await session.commit()
    await session.refresh(product)
    return product


class TestCreateOrder:
    async def test_create_success(
        self, client: AsyncClient, customer_token, session: AsyncSession
    ):
        product = await create_product(session)
        response = await client.post(
            "/api/v1/orders/",
            headers=auth_headers(customer_token),
            json={
                "shipping_address": "Moscow",
                "items": [{"product_id": product.id, "quantity": 2}],
            },
        )
        assert response.status_code == 201
        data = response.json()
        assert data["status"] == "pending"
        assert len(data["order_products"]) == 1
        assert data["order_products"][0]["price_at_purchase"] == 1000.0

    async def test_stock_decremented_after_order(
        self, client: AsyncClient, customer_token, session: AsyncSession
    ):
        product = await create_product(session, quantity=10)
        await client.post(
            "/api/v1/orders/",
            headers=auth_headers(customer_token),
            json={
                "shipping_address": "Moscow",
                "items": [{"product_id": product.id, "quantity": 3}],
            },
        )
        await session.refresh(product)
        assert product.quantity == 7

    async def test_create_insufficient_stock(
        self, client: AsyncClient, customer_token, session: AsyncSession
    ):
        product = await create_product(session, quantity=2)
        response = await client.post(
            "/api/v1/orders/",
            headers=auth_headers(customer_token),
            json={
                "shipping_address": "Moscow",
                "items": [{"product_id": product.id, "quantity": 10}],
            },
        )
        assert response.status_code == 400

    async def test_create_with_inactive_product(
        self, client: AsyncClient, customer_token, session: AsyncSession
    ):
        product = await create_product(session, is_active=False)
        response = await client.post(
            "/api/v1/orders/",
            headers=auth_headers(customer_token),
            json={
                "shipping_address": "Moscow",
                "items": [{"product_id": product.id, "quantity": 1}],
            },
        )
        assert response.status_code == 404

    async def test_create_empty_items(self, client: AsyncClient, customer_token):
        response = await client.post(
            "/api/v1/orders/",
            headers=auth_headers(customer_token),
            json={"shipping_address": "Moscow", "items": []},
        )
        assert response.status_code == 400

    async def test_create_unauthorized(self, client: AsyncClient):
        response = await client.post(
            "/api/v1/orders/",
            json={"shipping_address": "Moscow", "items": []},
        )
        assert response.status_code == 401


class TestListOrders:
    async def test_customer_sees_own_orders_only(
        self,
        client: AsyncClient,
        customer_token: str,
        admin_token: str,
        session: AsyncSession,
    ):
        product = await create_product(session)

        # Customer creates an order
        await client.post(
            "/api/v1/orders/",
            headers=auth_headers(customer_token),
            json={
                "shipping_address": "Moscow",
                "items": [{"product_id": product.id, "quantity": 1}],
            },
        )
        # Admin creates an order
        await client.post(
            "/api/v1/orders/",
            headers=auth_headers(admin_token),
            json={
                "shipping_address": "St. Petersburg",
                "items": [{"product_id": product.id, "quantity": 1}],
            },
        )

        customer_response = await client.get(
            "/api/v1/orders/", headers=auth_headers(customer_token)
        )
        assert customer_response.json()["total"] == 1

        admin_response = await client.get(
            "/api/v1/orders/", headers=auth_headers(admin_token)
        )
        assert admin_response.json()["total"] == 2

    async def test_pagination(
        self, client: AsyncClient, customer_token, session: AsyncSession
    ):
        product = await create_product(session)
        for _ in range(3):
            await client.post(
                "/api/v1/orders/",
                headers=auth_headers(customer_token),
                json={
                    "shipping_address": "Moscow",
                    "items": [{"product_id": product.id, "quantity": 1}],
                },
            )

        response = await client.get(
            "/api/v1/orders/?limit=2&offset=0",
            headers=auth_headers(customer_token),
        )
        assert len(response.json()["items"]) == 2
        assert response.json()["total"] == 3


class TestGetOrder:
    async def test_customer_can_get_own_order(
        self, client: AsyncClient, customer_token, session: AsyncSession
    ):
        product = await create_product(session)
        create_resp = await client.post(
            "/api/v1/orders/",
            headers=auth_headers(customer_token),
            json={
                "shipping_address": "Moscow",
                "items": [{"product_id": product.id, "quantity": 1}],
            },
        )
        order_id = create_resp.json()["id"]

        response = await client.get(
            f"/api/v1/orders/{order_id}",
            headers=auth_headers(customer_token),
        )
        assert response.status_code == 200

    async def test_customer_cannot_get_others_order(
        self,
        client: AsyncClient,
        customer_token,
        admin_token,
        session: AsyncSession,
    ):
        product = await create_product(session)
        create_resp = await client.post(
            "/api/v1/orders/",
            headers=auth_headers(admin_token),
            json={
                "shipping_address": "St. Petersburg",
                "items": [{"product_id": product.id, "quantity": 1}],
            },
        )
        order_id = create_resp.json()["id"]

        response = await client.get(
            f"/api/v1/orders/{order_id}",
            headers=auth_headers(customer_token),
        )
        assert response.status_code == 403


class TestUpdateOrderStatus:
    async def test_admin_can_update_status(
        self, client: AsyncClient, customer_token, admin_token, session: AsyncSession
    ):
        product = await create_product(session)
        create_resp = await client.post(
            "/api/v1/orders/",
            headers=auth_headers(customer_token),
            json={
                "shipping_address": "Moscow",
                "items": [{"product_id": product.id, "quantity": 1}],
            },
        )
        order_id = create_resp.json()["id"]

        response = await client.patch(
            f"/api/v1/orders/{order_id}/status",
            headers=auth_headers(admin_token),
            json={"status": "confirmed"},
        )
        assert response.status_code == 200
        assert response.json()["status"] == "confirmed"

    async def test_customer_cannot_update_status(
        self, client: AsyncClient, customer_token, session: AsyncSession
    ):
        product = await create_product(session)
        create_resp = await client.post(
            "/api/v1/orders/",
            headers=auth_headers(customer_token),
            json={
                "shipping_address": "Moscow",
                "items": [{"product_id": product.id, "quantity": 1}],
            },
        )
        order_id = create_resp.json()["id"]

        response = await client.patch(
            f"/api/v1/orders/{order_id}/status",
            headers=auth_headers(customer_token),
            json={"status": "confirmed"},
        )
        assert response.status_code == 403


class TestCancelOrder:
    async def test_customer_can_cancel_own_order(
        self, client: AsyncClient, customer_token, session: AsyncSession
    ):
        product = await create_product(session, quantity=10)
        create_resp = await client.post(
            "/api/v1/orders/",
            headers=auth_headers(customer_token),
            json={
                "shipping_address": "Moscow",
                "items": [{"product_id": product.id, "quantity": 3}],
            },
        )
        order_id = create_resp.json()["id"]

        response = await client.delete(
            f"/api/v1/orders/{order_id}",
            headers=auth_headers(customer_token),
        )
        assert response.status_code == 204

        # Stock should be restored
        await session.refresh(product)
        assert product.quantity == 10

    async def test_cannot_cancel_shipped_order(
        self, client: AsyncClient, customer_token, admin_token, session: AsyncSession
    ):
        product = await create_product(session)
        create_resp = await client.post(
            "/api/v1/orders/",
            headers=auth_headers(customer_token),
            json={
                "shipping_address": "Moscow",
                "items": [{"product_id": product.id, "quantity": 1}],
            },
        )
        order_id = create_resp.json()["id"]

        # Move to shipped
        await client.patch(
            f"/api/v1/orders/{order_id}/status",
            headers=auth_headers(admin_token),
            json={"status": "shipped"},
        )

        response = await client.delete(
            f"/api/v1/orders/{order_id}",
            headers=auth_headers(customer_token),
        )
        assert response.status_code == 400

    async def test_customer_cannot_cancel_others_order(
        self,
        client: AsyncClient,
        customer_token,
        admin_token,
        session: AsyncSession,
    ):
        product = await create_product(session)
        create_resp = await client.post(
            "/api/v1/orders/",
            headers=auth_headers(admin_token),
            json={
                "shipping_address": "St. Petersburg",
                "items": [{"product_id": product.id, "quantity": 1}],
            },
        )
        order_id = create_resp.json()["id"]

        response = await client.delete(
            f"/api/v1/orders/{order_id}",
            headers=auth_headers(customer_token),
        )
        assert response.status_code == 403
