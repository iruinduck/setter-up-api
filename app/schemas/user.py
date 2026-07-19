from pydantic import BaseModel, EmailStr, Field

from app.schemas.common import PyObjectId


class UserBase(BaseModel):
    name: str = Field(min_length=1, max_length=100)
    email: EmailStr


class UserCreate(UserBase):
    password: str = Field(min_length=8, max_length=128)


class UserUpdate(BaseModel):
    """Partial update. ``None`` means "field not provided"; explicit nulls are
    dropped by the service so required fields can never be silently cleared.
    Password updates are supported here so users can change credentials without
    a separate "forgot password" flow in this iteration.
    """
    name: str | None = Field(default=None, min_length=1, max_length=100)
    email: EmailStr | None = None
    password: str | None = Field(default=None, min_length=8, max_length=128)


class UserResponse(BaseModel):
    """Public projection of a user.

    Never includes the password hash. ``homes`` is exposed as a list of
    stringified ObjectIds — the membership array is the single source of truth
    for the user↔home relationship.
    """
    id: PyObjectId
    name: str
    email: EmailStr
    homes: list[PyObjectId] = Field(default_factory=list)