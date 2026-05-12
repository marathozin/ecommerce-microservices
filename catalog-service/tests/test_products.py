from unittest.mock import AsyncMock, patch

from httpx import AsyncClient
from sqlalchemy.ext.asyncio import AsyncSession

from app.categories.models import Category
from app.products.models import Product

from shared.events import RoutingKey, Exchange

PAYLOAD = {
    "title": "Ceramic Coffee Mug",
    "slug": "coffee-mug",
    "description": "A plain white mug",
    "price": 100.00,
    "sku": "MUG-001",
    "quantity": 10,
    "is_active": True,
}


async def make_product(session: AsyncSession, **kwargs) -> Product:
    p = Product(**{**PAYLOAD, **kwargs})
    session.add(p)
    await session.commit()
    await session.refresh(p)
    return p


async def make_category(session: AsyncSession) -> Category:
    cat = Category(name="Mugs", slug="mugs")
    session.add(cat)
    await session.commit()
    await session.refresh(cat)
    return cat


class TestListProducts:
    async def test_list_public(self, client: AsyncClient):
        resp = await client.get("/api/v1/products/")
        assert resp.status_code == 200
        assert "items" in resp.json()

    async def test_pagination(self, client: AsyncClient, session: AsyncSession):
        for i in range(5):
            await make_product(session, slug=f"product-{i}", sku=f"SKU-{i}")
        resp = await client.get("/api/v1/products/?limit=2&offset=0")
        data = resp.json()
        assert len(data["items"]) == 2
        assert data["total"] == 5

    async def test_filter_by_category(self, client: AsyncClient, session: AsyncSession):
        cat = await make_category(session)
        await make_product(session, slug="prod-cat-1", sku="CAT-1", category_id=cat.id)
        await make_product(session, slug="prod-no-cat", sku="NO-CAT")
        resp = await client.get(f"/api/v1/products/?category_id={cat.id}")
        items = resp.json()["items"]
        assert len(items) == 1
        assert items[0]["category_id"] == cat.id

    async def test_inactive_excluded(self, client: AsyncClient, session: AsyncSession):
        await make_product(session, slug="active", sku="A-1", is_active=True)
        await make_product(session, slug="inactive", sku="I-1", is_active=False)
        slugs = [p["slug"] for p in (await client.get("/api/v1/products/")).json()["items"]]
        assert "active" in slugs
        assert "inactive" not in slugs


class TestGetProduct:
    async def test_success(self, client: AsyncClient, session: AsyncSession):
        product = await make_product(session)
        resp = await client.get(f"/api/v1/products/{product.id}")
        assert resp.status_code == 200
        assert resp.json()["slug"] == product.slug

    async def test_not_found(self, client: AsyncClient):
        resp = await client.get("/api/v1/products/99999")
        assert resp.status_code == 404

    async def test_inactive_not_found(self, client: AsyncClient, session: AsyncSession):
        product = await make_product(session, is_active=False)
        resp = await client.get(f"/api/v1/products/{product.id}")
        assert resp.status_code == 404


class TestCreateProduct:
    async def test_success(self, client: AsyncClient):
        resp = await client.post("/api/v1/products/", json=PAYLOAD)
        assert resp.status_code == 201
        assert resp.json()["slug"] == "coffee-mug"

    async def test_with_images(self, client: AsyncClient):
        payload = {**PAYLOAD, "images": [
            {"url": "http://example.com/img.jpg", "is_main": True}
        ]}
        resp = await client.post("/api/v1/products/", json=payload)
        assert resp.status_code == 201
        assert len(resp.json()["images"]) == 1

    async def test_duplicate_slug(self, client: AsyncClient, session: AsyncSession):
        await make_product(session)
        resp = await client.post("/api/v1/products/", json=PAYLOAD)
        assert resp.status_code == 409

    async def test_duplicate_sku(self, client: AsyncClient, session: AsyncSession):
        await make_product(session)
        resp = await client.post("/api/v1/products/", json={**PAYLOAD, "slug": "other-slug"})
        assert resp.status_code == 409


class TestUpdateProduct:
    async def test_update_price(self, client: AsyncClient, session: AsyncSession):
        product = await make_product(session)
        resp = await client.patch(f"/api/v1/products/{product.id}", json={"price": 3999.0})
        assert resp.status_code == 200
        assert resp.json()["price"] == 3999.0

    async def test_not_found(self, client: AsyncClient):
        resp = await client.patch("/api/v1/products/99999", json={"price": 100})
        assert resp.status_code == 404


class TestDeleteProduct:
    async def test_soft_delete(self, client: AsyncClient, session: AsyncSession):
        product = await make_product(session)
        resp = await client.delete(f"/api/v1/products/{product.id}")
        assert resp.status_code == 204
        assert (await client.get(f"/api/v1/products/{product.id}")).status_code == 404

    async def test_not_found(self, client: AsyncClient):
        resp = await client.delete("/api/v1/products/99999")
        assert resp.status_code == 404


class TestMessagingHandlers:
    async def test_order_created_confirms_when_stock_ok(self, session: AsyncSession):
        product = await make_product(session, quantity=10)

        with patch("app.messaging_handlers.publish", new_callable=AsyncMock) as mock_pub, \
             patch("app.messaging_handlers.async_session_maker") as mock_maker:
            mock_maker.return_value.__aenter__ = AsyncMock(return_value=session)
            mock_maker.return_value.__aexit__ = AsyncMock(return_value=False)

            from app.messaging_handlers import handle_order_created
            await handle_order_created({
                "order_id": 1,
                "user_id": 1,
                "items": [{"product_id": product.id, "quantity": 3}],
            })

            mock_pub.assert_awaited_once_with(
                exchange_name=Exchange.CATALOG,
                routing_key=RoutingKey.ORDER_CONFIRMED,
                payload={"order_id": 1},
            )
            await session.refresh(product)
            assert product.quantity == 7

    async def test_order_created_rejects_when_insufficient_stock(self, session: AsyncSession):
        product = await make_product(session, quantity=2)

        with patch("app.messaging_handlers.publish", new_callable=AsyncMock) as mock_pub, \
             patch("app.messaging_handlers.async_session_maker") as mock_maker:
            mock_maker.return_value.__aenter__ = AsyncMock(return_value=session)
            mock_maker.return_value.__aexit__ = AsyncMock(return_value=False)

            from app.messaging_handlers import handle_order_created
            await handle_order_created({
                "order_id": 2,
                "user_id": 1,
                "items": [{"product_id": product.id, "quantity": 10}],
            })

            routing_key = mock_pub.call_args.kwargs["routing_key"]
            assert routing_key == "order.rejected"

    async def test_order_cancelled_restores_stock(self, session: AsyncSession):
        product = await make_product(session, quantity=5)

        with patch("app.messaging_handlers.async_session_maker") as mock_maker:
            mock_maker.return_value.__aenter__ = AsyncMock(return_value=session)
            mock_maker.return_value.__aexit__ = AsyncMock(return_value=False)

            from app.messaging_handlers import handle_order_cancelled
            await handle_order_cancelled({
                "order_id": 1,
                "items": [{"product_id": product.id, "quantity": 3}],
            })

            await session.refresh(product)
            assert product.quantity == 8
