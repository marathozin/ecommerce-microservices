from fastapi import APIRouter, Request
from fastapi.responses import Response

from app.config import settings
from app.proxy import proxy_request

router = APIRouter()


@router.api_route(
    "/api/v1/auth/{path:path}",
    methods=['GET', 'POST', 'PATCH', 'DELETE']
)
async def auth_proxy(request: Request, path: str) -> Response:
    target = f"{settings.AUTH_SERVICE_URL}/api/v1/auth/{path}"
    return await proxy_request(request, target)


@router.api_route(
    "/api/v1/users/{path:path}",
    methods=["GET", "POST", "PATCH", "DELETE"],
)
async def users_proxy(request: Request, path: str) -> Response:
    target = f"{settings.AUTH_SERVICE_URL}/api/v1/users/{path}"
    return await proxy_request(request, target)


@router.api_route(
    "/api/v1/users",
    methods=["GET"],
)
async def users_list_proxy(request: Request) -> Response:
    target = f"{settings.AUTH_SERVICE_URL}/api/v1/users"
    return await proxy_request(request, target)


# Catalog Service
@router.api_route(
    "/api/v1/categories",
    methods=["GET", "POST"],
)
async def categories_proxy(request: Request) -> Response:
    target = f"{settings.CATALOG_SERVICE_URL}/api/v1/categories"
    return await proxy_request(request, target)


@router.api_route(
    "/api/v1/categories/{path:path}",
    methods=["GET", "POST", "PATCH", "DELETE"],
)
async def categories_detail_proxy(request: Request, path: str) -> Response:
    target = f"{settings.CATALOG_SERVICE_URL}/api/v1/categories/{path}"
    return await proxy_request(request, target)


@router.api_route(
    "/api/v1/products",
    methods=["GET", "POST"],
)
async def products_proxy(request: Request) -> Response:
    target = f"{settings.CATALOG_SERVICE_URL}/api/v1/products"
    return await proxy_request(request, target)


@router.api_route(
    "/api/v1/products/{path:path}",
    methods=["GET", "POST", "PATCH", "DELETE"],
)
async def products_detail_proxy(request: Request, path: str) -> Response:
    target = f"{settings.CATALOG_SERVICE_URL}/api/v1/products/{path}"
    return await proxy_request(request, target)


# Order Service
@router.api_route(
    "/api/v1/orders",
    methods=["GET", "POST"],
)
async def orders_proxy(request: Request) -> Response:
    target = f"{settings.ORDER_SERVICE_URL}/api/v1/orders"
    return await proxy_request(request, target)


@router.api_route(
    "/api/v1/orders/{path:path}",
    methods=["GET", "POST", "PATCH", "DELETE"],
)
async def orders_detail_proxy(request: Request, path: str) -> Response:
    target = f"{settings.ORDER_SERVICE_URL}/api/v1/orders/{path}"
    return await proxy_request(request, target)
