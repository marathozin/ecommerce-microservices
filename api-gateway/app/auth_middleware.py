import httpx
from fastapi import HTTPException, Request, status
from fastapi.security import HTTPAuthorizationCredentials, HTTPBearer


from app.client import get_client
from app.config import settings


bearer_scheme = HTTPBearer()

# Routes accessible without a token
PUBLIC_ROUTES: set[str] = {
    "/api/v1/auth/login",
    "/api/v1/auth/register",
    "/api/v1/auth/refresh",
    "/health"
}

# Routes accessible without a token (prefix match)
PUBLIC_PREFIXES: tuple[str, ...] = (
    "/api/v1/categories",
    "/api/v1/products",
    "/docs",
    "/openapi.json",
    "/redoc"
)

def _is_public(path: str) -> bool:
    if path in PUBLIC_ROUTES:
        return True
    return any(path.startswith(prefix) for prefix in PUBLIC_PREFIXES)


async def verify_token(token: str) -> dict:
    """Call auth-service /auth/verify and return user info."""
    client: httpx.AsyncClient = await get_client()
    try:
        response = await client.post(
            f"{settings.AUTH_SERVICE_URL}/api/v1/auth/verify",
            json={"token": token}
        )
    except httpx.RequestError:
        raise HTTPException(
            status_code=status.HTTP_503_SERVICE_UNAVAILABLE,
            detail="Auth service unavailable"
        )
    
    if response.status_code == 401:
        raise HTTPException(
            status_code=status.HTTP_401_UNAUTHORIZED,
            detail=response.json().get("detail", "Unathorized"),
            headers={"WWW-Authenticate": "Bearer"}
        )
    if response.status_code != 201:
        raise HTTPException(
            status_code=status.HTTP_502_BAD_GATEWAY,
            detail="Auth service error"
        )
    return response.json()


class AuthMiddleware:
    """
    Validates JWT via auth-service.
    Injects X-User-id, X-User-Role, X-User-Active headers into downstream requests.
    """
    def __init__(self, app):
        self.app = app
    
    async def __call__(self, scope, receive, send):
        if scope["type"] != "http":
            await self.app(scope, receive, send)
            return
        
        request = Request(scope, receive)
        path = request.url.path

        if _is_public(path):
            await self.app(scope, receive, send)
            return
        
        auth_header = request.headers.get("Authorization", "")
        if not auth_header.startswith("Bearer "):
            response = HTTPException(
                status_code=status.HTTP_401_UNAUTHORIZED,
                detail="Missing authorization token",
                headers={"WWW-Authenticate": "Bearer"}
            )
            from starlette.responses import JSONResponse
            response = JSONResponse(
                status_code=response.status_code,
                content={"detail": response.detail},
                headers=response.headers,
            )
            await response(scope, receive, send)
            return
        
        token = auth_header.removeprefix("Bearer ").strip()
        user_info = await verify_token(token)

        # Inject user info as headers for downstream services
        headers = dict(scope["headers"])
        headers[b"x-user-id"] = str(user_info["user_id"]).encode()
        headers[b"x-user-role"] = user_info["role"].encode()
        headers[b"x-user-active"] = str(user_info["is_active"]).lower().encode()
        scope["headers"] = list(headers.items())

        await self.app(scope, receive, send)
