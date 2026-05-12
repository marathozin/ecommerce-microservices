from sqlalchemy import func, select
from sqlalchemy.ext.asyncio import AsyncSession

from app.common.exceptions import ConflictException, NotFoundException
from app.messaging import publish
from app.users.models import User
from app.users.schemas import UserUpdate, UserAdminUpdate

from shared.events import RoutingKey, Exchange


async def get_user_by_id(session: AsyncSession, user_id: int) -> User | None:
    result = await session.execute(select(User).where(User.id == user_id))
    return result.scalar_one_or_none()


async def get_users(
    session: AsyncSession, limit: int, offset: int
) -> tuple[list[User], int]:
    total_result = await session.execute(select(func.count()).select_from(User))
    total = total_result.scalar_one()

    result = await session.execute(select(User).limit(limit).offset(offset))
    users = list(result.scalars().all())
    return users, total


async def update_user(session: AsyncSession, user: User, data: UserUpdate) -> User:
    update_data = data.model_dump(exclude_none=True)

    if "email" in update_data:
        existing = await session.execute(
            select(User).where(User.email == update_data["email"], User.id != user.id)
        )
        if existing.scalar_one_or_none():
            raise ConflictException("Email is already in use")

    for field, value in update_data.items():
        setattr(user, field, value)

    await session.commit()
    await session.refresh(user)
    return user


async def admin_update_user(
    session: AsyncSession, user_id: int, data: UserAdminUpdate
) -> User:
    user = await get_user_by_id(session, user_id)
    if not user:
        raise NotFoundException("User not found")
    
    was_active = user.is_active
    user = await update_user(session, user, data)

    # Publish event if user was deactivated
    if was_active and not user.is_active:
        await publish(
            exchange_name=Exchange.AUTH,
            routing_key=RoutingKey.USER_DEACTIVATED,
            payload={"user_id": user.id},
        )

    return user
