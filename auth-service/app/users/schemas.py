from pydantic import BaseModel, EmailStr

from app.users.models import UserRole


class UserResponse(BaseModel):
    id: int
    email: EmailStr
    full_name: str
    is_active: bool
    role: UserRole

    model_config = {"from_attributes": True}


class UserUpdate(BaseModel):
    full_name: str | None = None
    email: EmailStr | None = None


class UserAdminUpdate(UserUpdate):
    is_active: bool | None = None
    role: UserRole | None = None
