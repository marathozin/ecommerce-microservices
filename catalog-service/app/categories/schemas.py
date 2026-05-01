from pydantic import BaseModel


class CategoryCreate(BaseModel):
    name: str
    slug: str
    parent_id: int | None = None


class CategoryUpdate(BaseModel):
    name: str | None = None
    slug: str | None = None
    parent_id: int | None = None


class CategoryResponse(BaseModel):
    id: int
    name: str
    slug: str
    parent_id: int | None

    model_config = {"from_attributes": True}


class CategoryTreeResponse(CategoryResponse):
    children: list[CategoryResponse] = []
