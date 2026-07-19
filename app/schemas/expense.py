from datetime import date as _date

from pydantic import BaseModel, Field

from app.schemas.common import PyObjectId


class DividerEntry(BaseModel):
    """Embedded subdocument of ``expenses.divided_by``.

    Carries the share a user is responsible for within an expense. The
    relationship is N:M ("DIVIDIDO EN") with its own attribute (the amount),
    which is why it is embedded rather than referenced in a side collection.
    """

    user_id: PyObjectId
    total: float = Field(gt=0)


class ExpenseBase(BaseModel):
    description: str = Field(min_length=1, max_length=200)
    total: float = Field(gt=0)
    date: _date
    categories: list[PyObjectId] = Field(default_factory=list)
    paid_by: PyObjectId
    divided_by: list[DividerEntry] = Field(default_factory=list)


class ExpenseCreate(BaseModel):
    """Create payload. ``list_id`` is taken from the path, not the body, so a
    caller cannot move an expense to another list by tampering with the body.

    ``date`` is optional in the payload and defaults to today at the service
    layer (not here, so the default is applied once in UTC and consistently
    across callers rather than per-import-time evaluation).
    """

    description: str = Field(min_length=1, max_length=200)
    total: float = Field(gt=0)
    date: _date | None = None
    categories: list[PyObjectId] = Field(default_factory=list)
    paid_by: PyObjectId
    divided_by: list[DividerEntry] = Field(default_factory=list)


class ExpenseUpdate(BaseModel):
    """Partial update. ``None`` means "field not provided"; explicit nulls are
    dropped by the service so required fields can never be silently cleared.

    ``list_id`` is intentionally absent: an expense cannot be moved between
    lists after creation. Array fields (``categories``, ``divided_by``) are
    replaced wholesale when provided — pass ``[]`` to clear.
    """

    description: str | None = Field(default=None, min_length=1, max_length=200)
    total: float | None = Field(default=None, gt=0)
    date: _date | None = None
    categories: list[PyObjectId] | None = None
    paid_by: PyObjectId | None = None
    divided_by: list[DividerEntry] | None = None


class ExpenseResponse(ExpenseBase):
    id: PyObjectId
    list_id: PyObjectId