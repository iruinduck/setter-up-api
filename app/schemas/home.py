from pydantic import BaseModel, Field

from app.schemas.common import PyObjectId


class HomeBase(BaseModel):
    name: str = Field(min_length=1, max_length=100)


class HomeCreate(HomeBase):
    pass


class HomeUpdate(BaseModel):
    """Partial update. ``None`` means "field not provided"; explicit nulls are
    dropped by the service so the name can never be silently cleared.
    """
    name: str | None = Field(default=None, min_length=1, max_length=100)


class HomeResponse(HomeBase):
    id: PyObjectId