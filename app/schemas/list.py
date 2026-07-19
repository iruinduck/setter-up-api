from pydantic import BaseModel, Field

from app.schemas.common import PyObjectId


class ListBase(BaseModel):
    name: str = Field(min_length=1, max_length=100)


class ListCreate(ListBase):
    pass


class ListUpdate(BaseModel):
    """Partial update. ``None`` means "field not provided"; explicit nulls are
    dropped by the service so the name can never be silently cleared.
    """
    name: str | None = Field(default=None, min_length=1, max_length=100)


class ListResponse(ListBase):
    id: PyObjectId
    home_id: PyObjectId