from fastapi import APIRouter, Depends, Query
from app.users import service
from app.common.pagination import PaginatedResponse
from app.users.models import User
from app.users.schemas import UserResponse, UserUpdate, UserAdminUpdate
from app.auth.dependecies import get_current_user, require_admin

from sqlalchemy.ext.asyncio import AsyncSession
from app.database import get_async_session

from app.common.exceptions import NotFoundException

router = APIRouter(prefix="/users", tags=["Users"])


@router.get("/me", response_model=UserResponse)
async def get_me(current_user: User = Depends(get_current_user)):
    return current_user


@router.patch("/me", response_model=UserResponse)
async def update_me(
    body: UserUpdate,
    current_user: User = Depends(get_current_user),
    session: AsyncSession = Depends(get_async_session),
):
    return await service.update_user(session, current_user, body)


@router.get("/", response_model=PaginatedResponse[UserResponse])
async def list_users(
    limit: int = Query(20, ge=1, le=100),
    offset: int = Query(0, ge=0),
    session: AsyncSession = Depends(get_async_session),
    _: User = Depends(require_admin),
):
    users, total = await service.get_users(session, limit, offset)
    return PaginatedResponse(items=users, total=total, limit=limit, offset=offset)


@router.get("/{user_id}", response_model=UserResponse)
async def get_users(
    user_id: int,
    session: AsyncSession = Depends(get_async_session),
    _: User = Depends(require_admin),
):
    user = await service.get_user_by_id(session, user_id)
    if not user:
        raise NotFoundException("User not found")
    return user


@router.patch("/{user_id}", response_model=UserResponse)
async def update_user(
    user_id: int,
    body: UserAdminUpdate,
    session: AsyncSession = Depends(get_async_session),
    _: User = Depends(require_admin),
):
    return await service.admin_update_user(session, user_id, body)
