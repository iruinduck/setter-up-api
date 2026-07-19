from pydantic import BaseModel, Field

from app.schemas.common import PyObjectId


class CategoryBase(BaseModel):
    """A category is a small, stable catalog entry (e.g. "Comida") shared
    across the application and referenced from ``expenses`` by ``_id``.

    Names are unique and case-sensitive (normalisation, if ever desired, would
    go here) so the unique index on ``categories.name`` is the integrity
    boundary.
    """
    name: str = Field(min_length=1, max_length=50)


class CategoryCreate(CategoryBase):
    pass


class CategoryUpdate(BaseModel):
    """Partial update. ``None`` means "field not provided"; explicit nulls are
    dropped by the service so the name can never be silently cleared.
    """
    name: str | None = Field(default=None, min_length=1, max_length=50)


class CategoryResponse(CategoryBase):
    id: PyObjectId