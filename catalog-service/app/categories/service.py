from sqlalchemy.ext.asyncio import AsyncSession
from sqlalchemy.orm import selectinload
from sqlalchemy import select
from app.categories.models import Category
from app.categories.schemas import CategoryCreate, CategoryUpdate

from app.common.exceptions import (
    ConflictException,
    NotFoundException,
    BadRequestException,
)


async def get_category_by_id(
    session: AsyncSession, category_id: int, load_children: bool = False
) -> Category | None:
    query = select(Category).where(Category.id == category_id)
    if load_children:
        query = query.options(selectinload(Category.children))
    result = await session.execute(query)
    return result.scalar_one_or_none()


async def get_all_categories(session: AsyncSession) -> list[Category]:
    "Return all catteogories with childern eagerly loaded"
    result = await session.execute(
        select(Category).options(selectinload(Category.children))
    )
    return list(result.scalars().unique().all())


def build_tree(categories: list[Category]) -> list[Category]:
    """Return only root categories"""
    return [c for c in categories if c.parent_id is None]


async def create_category(session: AsyncSession, data: CategoryCreate) -> Category:
    existing = await session.execute(select(Category).where(Category.slug == data.slug))
    if existing.scalar_one_or_none():
        raise ConflictException(f"Categorry with slug '{data.slug}' already exists")

    if data.parent_id:
        parent = await get_category_by_id(session, data.parent_id)
        if not parent:
            raise NotFoundException("Parent category not found.")

    category = Category(**data.model_dump())
    session.add(category)
    await session.commit()
    await session.refresh(category)
    return category


async def update_category(
    session: AsyncSession, category_id: int, data: CategoryUpdate
):
    category = await get_category_by_id(session, category_id)
    if not category:
        raise NotFoundException("Category not found")

    update_data = data.model_dump(exclude_none=True)

    if "slug" in update_data and update_data["slug"] != category.slug:
        existing = await session.execute(
            select(Category).where(Category.slug == update_data["slug"])
        )
        if existing.scalar_one_or_none():
            raise ConflictException(
                f'Category with slug "{update_data['slug']}" already exists'
            )

    if "parent_id" in update_data and update_data["parent_id"]:
        if update_data["parent_id"] == category_id:
            raise BadRequestException("Category cannot be its own parent")
        parent = await get_category_by_id(session, update_data["parent_id"])
        if not parent:
            raise NotFoundException("Parent category not found")

    for field, value in update_data.items():
        setattr(category, field, value)

    await session.commit()
    await session.refresh(category)
    return category


async def delete_category(session: AsyncSession, category_id: int) -> None:
    category = await get_category_by_id(session, category_id)
    if not category:
        raise NotFoundException("Category not found")
    await session.delete(category)
    await session.commit()
