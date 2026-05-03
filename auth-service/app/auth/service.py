from pwdlib import PasswordHash
from redis.asyncio import Redis
from datetime import datetime, timedelta, timezone

import jwt

from sqlalchemy.ext.asyncio import AsyncSession
from sqlalchemy import select

from app.config import settings
from app.common.exceptions import UnauthorizedException, ConflictException
from app.users.models import User

password_hash = PasswordHash.recommended()

ACCESS_TOKEN_TYPE = "access"
REFRESH_TOKEN_TYPE = "refresh"


def hash_password(password: str) -> str:
    return password_hash.hash(password)


def verify_password(password: str, hashed: str) -> bool:
    return password_hash.verify(password, hashed)


def _create_token(user_id: int, token_type: str, expires_delta) -> str:
    now = datetime.now(timezone.utc)
    payload = {
        "sub": str(user_id),
        "type": token_type,
        "iat": now,
        "exp": now + expires_delta,
    }
    return jwt.encode(
        payload, settings.JWT_SECRET_KEY, algorithm=settings.JWT_ALGORITHM
    )


def create_access_token(user_id: int) -> str:
    return _create_token(
        user_id,
        ACCESS_TOKEN_TYPE,
        timedelta(minutes=settings.JWT_ACCESS_TOKEN_EXPIRE_MINUTES),
    )


def create_refresh_token(user_id: int) -> str:
    return _create_token(
        user_id,
        REFRESH_TOKEN_TYPE,
        timedelta(minutes=settings.JWT_ACCESS_TOKEN_EXPIRE_MINUTES),
    )


def decode_token(token: str) -> dict:
    try:
        return jwt.decode(
            token, settings.JWT_SECRET_KEY, algorithms=[settings.JWT_ALGORITHM]
        )
    except jwt.ExpiredSignatureError:
        raise UnauthorizedException("Token has expired")
    except jwt.InvalidTokenError:
        raise UnauthorizedException("Invalid token")


# Redis key helper
def _refresh_key(user_id: int) -> str:
    return f"refresh_token:{user_id}"


async def get_user_by_email(session: AsyncSession, email: str) -> User | None:
    result = await session.execute(select(User).where(User.email == email))
    return result.scalar_one_or_none()


async def save_refresh_token(redis: Redis, user_id: int, token: str) -> None:
    ttl = settings.JWT_REFRESH_TOKEN_EXPIRE_DAYS * 86400
    await redis.setex(_refresh_key(user_id), ttl, token)


async def verify_refresh_token(redis: Redis, user_id: int, token: str) -> bool:
    stored = await redis.get(_refresh_key(user_id))
    return stored == token


async def revoke_refresh_token(redis: Redis, user_id: int) -> None:
    await redis.delete(_refresh_key(user_id))


async def blacklist_access_token(redis: Redis, token: str) -> None:
    """Put access token in blacklist until it expires."""
    payload = decode_token(token)
    exp = payload.get("exp", 0)
    ttl = int(exp - datetime.now(timezone.utc).timestamp())
    if ttl > 0:
        await redis.setex(f"blacklist:{token}", ttl, "1")


async def is_token_blacklisted(redis: Redis, token: str) -> bool:
    return await redis.exists(f"blacklist:{token}") == 1


async def register_user(
    session: AsyncSession, email: str, full_name: str, password: str
) -> User:
    existing = await get_user_by_email(session, email)
    if existing:
        raise ConflictException("User with this email already exists")

    user = User(
        email=email, full_name=full_name, hashed_password=hash_password(password)
    )
    session.add(user)
    await session.commit()
    await session.refresh(user)
    return user
