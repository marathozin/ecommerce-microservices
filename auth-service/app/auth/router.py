from fastapi import APIRouter, Depends
from fastapi.security import HTTPAuthorizationCredentials, HTTPBearer
from sqlalchemy.ext.asyncio import AsyncSession

from app.auth import service
from app.auth.schemas import (
    LoginRequest, 
    RefreshRequest, 
    RegisterRequest, 
    TokenResponse, 
    TokenVerifyRequest,
    TokenVerifyResponse
)

from app.common.exceptions import UnauthorizedException
from app.database import get_async_session
from app.redis import get_redis
from app.users.schemas import UserResponse
from app.users.service import get_user_by_id

router = APIRouter(prefix="/auth", tags=["Auth"])
bearer_scheme = HTTPBearer()


@router.post("/register", response_model=UserResponse, status_code=201)
async def register(
    body: RegisterRequest,
    session: AsyncSession = Depends(get_async_session),
):
    user = await service.register_user(
        session, email=body.email, full_name=body.full_name, password=body.password
    )
    return user


@router.post("/login", response_model=TokenResponse)
async def login(
    body: LoginRequest,
    session: AsyncSession = Depends(get_async_session),
    redis=Depends(get_redis),
):
    user = await service.get_user_by_email(session, body.email)
    if not user or not service.verify_password(body.password, user.hashed_password):
        raise UnauthorizedException("Invalid email or password")
    if not user.is_active:
        raise UnauthorizedException("User is inactive")

    access_token = service.create_access_token(user.id)
    refresh_token = service.create_refresh_token(user.id)
    await service.save_refresh_token(redis, user.id, refresh_token)

    return TokenResponse(access_token=access_token, refresh_token=refresh_token)


@router.post("/refresh", response_model=TokenResponse)
async def refresh(
    body: RefreshRequest,
    session: AsyncSession = Depends(get_async_session),
    redis=Depends(get_redis),
):
    payload = service.decode_token(body.refresh_token)

    if payload.get("type") != "refresh":
        raise UnauthorizedException("Invalid token type")

    user_id = int(payload["sub"])

    if not await service.verify_refresh_token(redis, user_id, body.refresh_token):
        raise UnauthorizedException("Refresh token is invalid or expired")

    from app.users.service import get_user_by_id
    user = await get_user_by_id(session, user_id)
    if not user or not user.is_active:
        raise UnauthorizedException("User not found or inactive")

    access_token = service.create_access_token(user_id)
    refresh_token = service.create_refresh_token(user_id)
    await service.save_refresh_token(redis, user_id, refresh_token)

    return TokenResponse(access_token=access_token, refresh_token=refresh_token)


@router.post("/logout", status_code=204)
async def logout(
    credentials: HTTPAuthorizationCredentials = Depends(bearer_scheme),
    redis=Depends(get_redis),
):
    token = credentials.credentials
    payload = service.decode_token(token)
    user_id = int(payload["sub"])

    await service.blacklist_access_token(redis, token)
    await service.revoke_refresh_token(redis, user_id)


@router.post("/verify", response_model=TokenVerifyResponse)
async def verify_token(
    body: TokenVerifyRequest,
    session: AsyncSession = Depends(get_async_session),
    redis=Depends(get_redis),
):
    """Internal endpoint — called by api-gateway to validate tokens."""
    
    payload = service.decode_token(body.token)

    if payload.get("type") != "access":
        raise UnauthorizedException("Invalid token type")

    if await service.is_token_blacklisted(redis, body.token):
        raise UnauthorizedException("Token has been revoked")

    user_id = int(payload["sub"])

    user = await get_user_by_id(session, user_id)
    if not user or not user.is_active:
        raise UnauthorizedException("User not found or inactive")

    return TokenVerifyResponse(
        user_id=user.id,
        role=user.role.value,
        is_active=user.is_active,
    )
