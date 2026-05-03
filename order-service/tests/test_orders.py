from unittest.mock import AsyncMock, patch

from httpx import AsyncClient
from sqlalchemy.ext.asyncio import AsyncSession

from app.orders.models import Order, OrderProduct, OrderStatus
from tests.conftest import ADMIN_HEADERS, CUSTOMER_HEADERS

ORDER_BODY = {
    "shipping_address": "Moscow",
    "items": [
        {"product_id": 1, "quantity": 2, "price_at_purchase": 1000.0}
    ],
}


async def create_order_in_db(session: AsyncSession, user_id: int = 1, status=OrderStatus.pending) -> Order:
    order = Order(user_id=user_id, shipping_address="Moscow", status=status)
    session.add(order)
    await session.flush()
    session.add(OrderProduct(
        order_id=order.id, product_id=1, quantity=2, price_at_purchase=1000.0
    ))
    await session.commit()
    await session.refresh(order)
    return order


class TestCreateOrder:
    async def test_success_publishes_event(self, client: AsyncClient):
        with patch("app.orders.service.publish", new_callable=AsyncMock) as mock_pub:
            resp = await client.post(
                "/api/v1/orders/",
                json=ORDER_BODY,
                headers=CUSTOMER_HEADERS,
            )
            assert resp.status_code == 201
            data = resp.json()
            assert data["status"] == "pending"
            assert data["user_id"] == 1
            assert len(data["order_products"]) == 1

            mock_pub.assert_awaited_once()
            call_kwargs = mock_pub.call_args.kwargs
            assert call_kwargs["routing_key"] == "order.created"
            assert call_kwargs["payload"]["order_id"] == data["id"]

    async def test_empty_items_rejected(self, client: AsyncClient):
        resp = await client.post(
            "/api/v1/orders/",
            json={"shipping_address": "Moscow", "items": []},
            headers=CUSTOMER_HEADERS,
        )
        assert resp.status_code == 400

    async def test_unauthorized_without_headers(self, client: AsyncClient):
        resp = await client.post("/api/v1/orders/", json=ORDER_BODY)
        assert resp.status_code == 422  # missing required headers


class TestListOrders:
    async def test_customer_sees_own_orders_only(
        self, client: AsyncClient, session: AsyncSession
    ):
        await create_order_in_db(session, user_id=1)   # customer
        await create_order_in_db(session, user_id=2)   # admin

        resp = await client.get("/api/v1/orders/", headers=CUSTOMER_HEADERS)
        assert resp.status_code == 200
        assert resp.json()["total"] == 1

    async def test_admin_sees_all_orders(
        self, client: AsyncClient, session: AsyncSession
    ):
        await create_order_in_db(session, user_id=1)
        await create_order_in_db(session, user_id=2)
        
        resp = await client.get("/api/v1/orders/", headers=ADMIN_HEADERS)
        assert resp.json()["total"] == 2

    async def test_pagination(self, client: AsyncClient, session: AsyncSession):
        for _ in range(3):
            await create_order_in_db(session, user_id=1)

        resp = await client.get("/api/v1/orders/?limit=2&offset=0", headers=CUSTOMER_HEADERS)
        assert len(resp.json()["items"]) == 2
        assert resp.json()["total"] == 3


class TestGetOrder:
    async def test_customer_gets_own_order(
        self, client: AsyncClient, session: AsyncSession
    ):
        order = await create_order_in_db(session, user_id=1)
        resp = await client.get(f"/api/v1/orders/{order.id}", headers=CUSTOMER_HEADERS)
        assert resp.status_code == 200
        assert resp.json()["id"] == order.id

    async def test_customer_cannot_get_others_order(
        self, client: AsyncClient, session: AsyncSession
    ):
        order = await create_order_in_db(session, user_id=2)
        resp = await client.get(f"/api/v1/orders/{order.id}", headers=CUSTOMER_HEADERS)
        assert resp.status_code == 403

    async def test_admin_gets_any_order(
        self, client: AsyncClient, session: AsyncSession
    ):
        order = await create_order_in_db(session, user_id=1)
        resp = await client.get(f"/api/v1/orders/{order.id}", headers=ADMIN_HEADERS)
        assert resp.status_code == 200

    async def test_not_found(self, client: AsyncClient):
        resp = await client.get("/api/v1/orders/99999", headers=CUSTOMER_HEADERS)
        assert resp.status_code == 404


class TestUpdateOrderStatus:
    async def test_admin_can_update(self, client: AsyncClient, session: AsyncSession):
        order = await create_order_in_db(session)
        resp = await client.patch(
            f"/api/v1/orders/{order.id}/status",
            json={"status": "confirmed"},
            headers=ADMIN_HEADERS,
        )
        assert resp.status_code == 200
        assert resp.json()["status"] == "confirmed"

    async def test_customer_cannot_update(self, client: AsyncClient, session: AsyncSession):
        order = await create_order_in_db(session, user_id=1)
        resp = await client.patch(
            f"/api/v1/orders/{order.id}/status",
            json={"status": "confirmed"},
            headers=CUSTOMER_HEADERS,
        )
        assert resp.status_code == 403


class TestCancelOrder:
    async def test_customer_cancels_own_order(
        self, client: AsyncClient, session: AsyncSession
    ):
        order = await create_order_in_db(session, user_id=1)
        with patch("app.orders.service.publish", new_callable=AsyncMock) as mock_pub:
            resp = await client.delete(f"/api/v1/orders/{order.id}", headers=CUSTOMER_HEADERS)
            assert resp.status_code == 204
            mock_pub.assert_awaited_once()
            assert mock_pub.call_args.kwargs["routing_key"] == "order.cancelled"

    async def test_cannot_cancel_shipped(self, client: AsyncClient, session: AsyncSession):
        order = await create_order_in_db(session, user_id=1, status=OrderStatus.shipped)
        resp = await client.delete(f"/api/v1/orders/{order.id}", headers=CUSTOMER_HEADERS)
        assert resp.status_code == 400

    async def test_cannot_cancel_delivered(self, client: AsyncClient, session: AsyncSession):
        order = await create_order_in_db(session, user_id=1, status=OrderStatus.delivered)
        resp = await client.delete(f"/api/v1/orders/{order.id}", headers=CUSTOMER_HEADERS)
        assert resp.status_code == 400

    async def test_customer_cannot_cancel_others_order(
        self, client: AsyncClient, session: AsyncSession
    ):
        order = await create_order_in_db(session, user_id=2)
        resp = await client.delete(f"/api/v1/orders/{order.id}", headers=CUSTOMER_HEADERS)
        assert resp.status_code == 403


class TestEventHandlers:
    async def test_apply_confirmed_sets_status(self, session: AsyncSession):
        order = await create_order_in_db(session, status=OrderStatus.pending)

        from app.orders.service import apply_order_confirmed
        await apply_order_confirmed(session, order.id)

        await session.refresh(order)
        assert order.status == OrderStatus.confirmed

    async def test_apply_rejected_sets_reason(self, session: AsyncSession):
        order = await create_order_in_db(session, status=OrderStatus.pending)

        from app.orders.service import apply_order_rejected
        await apply_order_rejected(session, order.id, "Out of stock")

        await session.refresh(order)
        assert order.status == OrderStatus.rejected
        assert order.rejection_reason == "Out of stock"

    async def test_cancel_orders_for_deactivated_user(self, session: AsyncSession):
        order = await create_order_in_db(session, user_id=1, status=OrderStatus.confirmed)

        with patch("app.orders.service.publish", new_callable=AsyncMock):
            from app.orders.service import cancel_orders_for_user
            await cancel_orders_for_user(session, user_id=1)

        await session.refresh(order)
        assert order.status == OrderStatus.cancelled
