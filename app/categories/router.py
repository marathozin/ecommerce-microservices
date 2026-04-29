from fastapi import APIRouter, Depends
from sqlalchemy.ext.asyncio import AsyncSession

from app.categories import service
from app.categories.schemas import (
    CategoryCreate,
    CategoryUpdate,
    CategoryResponse,
    CategoryTreeResponse,
)
from app.database import get_async_session
from app.users.models import User
from app.auth.dependecies import require_admin

router = APIRouter(prefix="/categories", tags=["Categories"])


@router.get("/", response_model=list[CategoryTreeResponse])
async def list_categories(session: AsyncSession = Depends(get_async_session)):
    categories = await service.get_all_categories(session)
    roots = service.build_tree(categories)
    return roots


@router.post("/", response_model=CategoryResponse, status_code=201)
async def create_category(
    body: CategoryCreate,
    session: AsyncSession = Depends(get_async_session),
    _: User = Depends(require_admin),
):
    return await service.create_category(session, body)


@router.patch("/{category_id}", response_model=CategoryResponse)
async def update_category(
    category_id: int,
    body: CategoryUpdate,
    session: AsyncSession = Depends(get_async_session),
    _: User = Depends(require_admin),
):
    return await service.update_category(session, category_id, body)


@router.delete("/{category_id}", status_code=204)
async def delete_category(
    category_id: int,
    session: AsyncSession = Depends(get_async_session),
    _: User = Depends(require_admin),
):
    await service.delete_category(session, category_id)
