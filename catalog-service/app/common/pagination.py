from typing import Generic, TypeVar
from pydantic import BaseModel, Field
 
T = TypeVar("T")
 
 
class PaginatedResponse(BaseModel, Generic[T]):
    items: list[T]
    total: int
    limit: int
    offset: int
