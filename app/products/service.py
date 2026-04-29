"""
get_products(session, redis, limit, offset, category_id)
get_product_by_id(session, redis, product_id)
create_product(session, redis, body)
update_product(session, redis, product_id, body)
delete_product(session, redis, product_id)
"""

import json

from sqlalchemy import func, select
from sqlalchemy.orm import selectinload
from sqlalchemy.ext.asyncio import AsyncSession
from redis.asyncio import Redis

from app.products.models import Product, ProductImage
from app.products.schemas import ProductResponse, ProductCreate, ProductUpdate

from app.common.exceptions import NotFoundException, ConflictException

CACHE_TTL = 300
PRODUCT_CACHE_KEY = "product:{id}"
PRODUCT_LIST_CACHE_KEY = (
    "products:list:limit={limit}:offset={offset}:scategory={category_id}"
)


def _product_key(product_id: int) -> str:
    return f"product:{product_id}"


def _list_key(limit: int, offset: int, category_id: int | None) -> str:
    return f"products:list:{limit}:{offset}:{category_id}"


async def _invalidate_product_cache(redis: Redis, product_id: int) -> None:
    """Delete single product cache and all list caches."""
    await redis.delete(_product_key(product_id))
    keys = await redis.keys("products:list:*")
    if keys:
        await redis.delete(*keys)


def _serialize(product: Product) -> str:
    schema = ProductResponse.model_validate(product)
    return schema.model_dump_json()


async def get_products(
    session: AsyncSession,
    redis: Redis,
    limit: int,
    offset: int,
    category_id: int | None = None,
) -> tuple[list[Product], int]:
    cache_key = _list_key(limit, offset, category_id)
    cached = await redis.get(cache_key)
    if cached:
        data = json.loads(cached)
        return data["items"], data["total"]

    query = (
        select(Product).options(selectinload(Product.images)).where(Product.is_active)
    )

    if category_id is not None:
        query = query.where(Product.category_id == category_id)

    count_query = select(func.count()).select_from(Product).where(Product.is_active)
    if category_id is not None:
        count_query = count_query.where(Product.category_id == category_id)

    total_result = await session.execute(count_query)
    total = total_result.scalar_one()

    result = await session.execute(query.limit(limit).offset(offset))
    products = list(result.scalars().unique().all())

    serialized = [
        ProductResponse.model_validate(p).model_dump(mode="json") for p in products
    ]

    await redis.setex(
        cache_key, CACHE_TTL, json.dumps({"items": serialized, "total": total})
    )
    return products, total


async def get_product_by_id(
    session: AsyncSession, redis: Redis, product_id: int
) -> Product:
    cache_key = _product_key(product_id)
    cached = await redis.get(cache_key)
    if cached:
        pass

    result = await session.execute(
        select(Product)
        .options(selectinload(Product.images))
        .where(Product.id == product_id, Product.is_active)
    )
    product = result.scalar_one_or_none()
    if not product:
        raise NotFoundException("ProductNotFound")

    await redis.setex(cache_key, CACHE_TTL, _serialize(product))
    return product


async def create_product(
    session: AsyncSession, redis: Redis, data: ProductCreate
) -> Product:
    # Check slug
    existing_slug = await session.execute(
        select(Product).where(Product.slug == data.slug)
    )
    if existing_slug.scalar_one_or_none():
        raise ConflictException(f'Product with slug "{data.slug}" already exists')

    # Check sku
    existing_sku = await session.execute(select(Product).where(Product.sku == data.sku))
    if existing_sku.scalar_one_or_none():
        raise ConflictException(f'Product with SKU "{data.sku}" already exists')

    images_data = data.images
    product_data = data.model_dump(exclude={"images"})

    product = Product(**product_data)
    session.add(product)
    await session.flush()

    for img in images_data:
        image = ProductImage(product_id=product.id, **img.model_dump())
        session.add(image)

    await session.commit()
    await session.refresh(product)

    result = await session.execute(
        select(Product)
        .options(selectinload(Product.images))
        .where(Product.id == product.id)
    )
    product = result.scalar_one()

    keys = await redis.keys("products:list:*")
    if keys:
        await redis.delete(*keys)

    return product


async def update_product(
    session: AsyncSession, redis: Redis, product_id: int, data: ProductUpdate
) -> Product:
    result = await session.execute(
        select(Product)
        .options(selectinload(Product.images))
        .where(Product.id == product_id)
    )
    product = result.scalar_one_or_none()
    if not product:
        raise NotFoundException("Product not found")

    update_data = data.model_dump(exclude_none=True)

    # Check slug
    if "slug" in update_data and update_data["slug"] != product.slug:
        existing = await session.execute(
            select(Product).where(Product.slug == update_data["slug"])
        )
        if existing.scalar_one_or_none():
            raise ConflictException(
                f'Product with slug "{update_data['slug']}" already exists'
            )

    # Check sku
    if "sku" in update_data and update_data["sku"] != product.sku:
        existing = await session.execute(
            select(Product).where(Product.sku == update_data["sku"])
        )
        if existing.scalar_one_or_none():
            raise ConflictException(
                f'Product with SKU "{update_data['sku']}" already exists'
            )

    for field, value in update_data.items():
        setattr(product, field, value)

    await session.commit()
    await session.refresh(product)
    await _invalidate_product_cache(redis, product_id)
    return product


async def delete_product(session: AsyncSession, redis: Redis, product_id: int) -> None:
    result = await session.execute(select(Product).where(Product.id == product_id))
    product = result.scalar_one_or_none()
    if not product:
        raise NotFoundException("Product not found")

    product.is_active = False
    await session.commit()
    await _invalidate_product_cache(redis, product_id)
