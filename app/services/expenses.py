from datetime import date, datetime, time, timezone
from typing import Iterable

from bson import ObjectId
from fastapi import HTTPException, status
from motor.motor_asyncio import AsyncIOMotorDatabase

from app.repositories import categories as categories_repo
from app.repositories import expenses as expenses_repo
from app.repositories import lists as lists_repo
from app.repositories import users as users_repo
from app.schemas.expense import ExpenseCreate, ExpenseUpdate

_NOT_FOUND = HTTPException(
    status_code=status.HTTP_404_NOT_FOUND, detail="Expense not found"
)
_LIST_NOT_FOUND = HTTPException(
    status_code=status.HTTP_404_NOT_FOUND, detail="List not found"
)
_FORBIDDEN = HTTPException(
    status_code=status.HTTP_403_FORBIDDEN,
    detail="You are not a member of this household",
)
_BAD_PAID_BY = HTTPException(
    status_code=status.HTTP_400_BAD_REQUEST,
    detail="paid_by must be a member of the household",
)
_BAD_DIVIDED_BY = HTTPException(
    status_code=status.HTTP_400_BAD_REQUEST,
    detail="divided_by entries must be members of the household",
)
_BAD_DIVIDED_BY_DUPLICATES = HTTPException(
    status_code=status.HTTP_400_BAD_REQUEST,
    detail="divided_by entries must have unique user_ids",
)
_CATEGORY_NOT_FOUND = HTTPException(
    status_code=status.HTTP_400_BAD_REQUEST,
    detail="One or more categories do not exist",
)


def _is_member(current_user: dict, home_id: str) -> bool:
    """Membership check against ``users.homes``.

    Mirrors :func:`app.services.lists._is_member`: ``users.homes`` is the
    single source of truth for the user↔home relationship, and repository
    serialization already flattens ``ObjectId`` to ``str``.
    """
    if not ObjectId.is_valid(home_id):
        return False
    return home_id in current_user.get("homes", [])


async def _load_list_for_user(
    db: AsyncIOMotorDatabase, current_user: dict, list_id: str
) -> dict:
    """Load a list and verify the caller is a member of its home.

    No-leak invariant: a missing list and an existing-but-foreign list both
    surface as 404, so list existence is not disclosed across household
    boundaries. Same contract as ``app.services.lists._load_list_for_user``.
    """
    lst = await lists_repo.get_list(db, list_id)
    if lst is None:
        raise _LIST_NOT_FOUND
    if not _is_member(current_user, str(lst["home_id"])):
        raise _LIST_NOT_FOUND
    return lst


async def _load_expense_for_user(
    db: AsyncIOMotorDatabase, current_user: dict, expense_id: str
) -> dict:
    """Load an expense and verify the caller can access its list's home.

    Resolves the expense's list from the document (not the request), then
    applies the same no-leak rule as ``_load_list_for_user``: 404 for both
    missing expenses and existing-but-foreign ones.
    """
    expense = await expenses_repo.get_expense(db, expense_id)
    if expense is None:
        raise _NOT_FOUND
    # Membership is re-used from the list lookup so we share the exact same
    # 404/403 surface as the list endpoints; calling _load_list_for_user also
    # guards against an expense pointing at a since-deleted list.
    await _load_list_for_user(db, current_user, str(expense["list_id"]))
    return expense


async def _ensure_user_is_home_member(
    db: AsyncIOMotorDatabase, home_id: str, user_id: str
) -> None:
    """Verify ``user_id`` belongs to ``home_id``.

    Used to validate ``paid_by`` and each ``divided_by.user_id`` on create
    and update: only household members can legitimately appear on an expense.
    A non-member or unknown user surfaces as a 400 — the caller supplied an
    invalid reference, distinct from being unauthorized to act.
    """
    user = await users_repo.get_user(db, user_id)
    if user is None or home_id not in user.get("homes", []):
        raise _BAD_PAID_BY


async def _ensure_categories_exist(
    db: AsyncIOMotorDatabase, category_ids: Iterable[str]
) -> None:
    """Every referenced category must exist.

    ``categories`` is a referenced, normalized catalog — we never duplicate
    names inside an expense. An unknown id is a client bug, so it surface as
    400 instead of letting a dangling reference be persisted.
    """
    seen: set[str] = set()
    for cid in category_ids:
        if cid in seen:
            continue
        seen.add(cid)
        cat = await categories_repo.get_category(db, cid)
        if cat is None:
            raise _CATEGORY_NOT_FOUND


async def _ensure_divided_by_members(
    db: AsyncIOMotorDatabase, home_id: str, divided_by: list[dict]
) -> None:
    """Validate ``divided_by`` references.

    Each entry's ``user_id`` must be a member of the household, and user_ids
    must be unique — a duplicate would make the share ambiguous and break
    downstream aggregations that group by ``divided_by.user_id``.
    """
    seen: set[str] = set()
    for entry in divided_by:
        uid = entry["user_id"]
        if uid in seen:
            raise _BAD_DIVIDED_BY_DUPLICATES
        seen.add(uid)
        user = await users_repo.get_user(db, uid)
        if user is None or home_id not in user.get("homes", []):
            raise _BAD_DIVIDED_BY


def _to_db_date(value: date) -> datetime:
    """Normalize a ``date`` to a UTC midnight ``datetime`` for storage.

    MongoDB's BSON ``Date`` is a datetime; storing a naive midnight would be
    interpreted as local time by some drivers and shift the day on read.
    Pinning UTC keeps the round-trip lossless regardless of host TZ.
    """
    return datetime.combine(value, time.min, tzinfo=timezone.utc)


def _build_doc(
    db: AsyncIOMotorDatabase,  # accepted for symmetry with other services
    payload: ExpenseCreate,
    list_id: str,
) -> dict:
    """Translate a validated payload into a Mongo-ready document.

    ``list_id`` is injected from the path so a client cannot move an expense
    to another list by tampering with the body. Dates become UTC datetimes
    (see ``_to_db_date``). Reference arrays are stored as ``ObjectId`` so the
    ``expenses.categories``/``paid_by``/``divided_by.user_id`` indexes work.
    """
    return {
        "description": payload.description,
        "total": payload.total,
        "date": _to_db_date(payload.date),
        "list_id": ObjectId(list_id),
        "categories": [ObjectId(c) for c in payload.categories],
        "paid_by": ObjectId(payload.paid_by),
        "divided_by": [
            {
                "user_id": ObjectId(entry.user_id),
                "total": entry.total,
            }
            for entry in payload.divided_by
        ],
    }


async def create_expense(
    db: AsyncIOMotorDatabase,
    list_id: str,
    payload: ExpenseCreate,
    current_user: dict,
) -> dict:
    lst = await _load_list_for_user(db, current_user, list_id)
    home_id = str(lst["home_id"])

    # Default to today only when the caller did not provide a date — applied
    # here rather than in the schema so the default is evaluated per-call.
    if payload.date is None:
        payload = payload.model_copy(update={"date": date.today()})

    await _ensure_user_is_home_member(db, home_id, payload.paid_by)
    await _ensure_categories_exist(db, payload.categories)
    await _ensure_divided_by_members(
        db, home_id, [e.model_dump() for e in payload.divided_by]
    )

    doc = _build_doc(db, payload, list_id)
    return await expenses_repo.create_expense(db, doc)


async def list_expenses_by_list(
    db: AsyncIOMotorDatabase, list_id: str, current_user: dict
) -> list[dict]:
    await _load_list_for_user(db, current_user, list_id)
    return await expenses_repo.list_expenses_by_list(db, list_id)


async def get_expense(
    db: AsyncIOMotorDatabase, expense_id: str, current_user: dict
) -> dict:
    return await _load_expense_for_user(db, current_user, expense_id)


async def update_expense(
    db: AsyncIOMotorDatabase,
    expense_id: str,
    payload: ExpenseUpdate,
    current_user: dict,
) -> dict:
    expense = await _load_expense_for_user(db, current_user, expense_id)
    # Resolve the parent list once for membership/author reference checks.
    lst = await lists_repo.get_list(db, str(expense["list_id"]))
    home_id = str(lst["home_id"])

    raw = payload.model_dump(exclude_unset=True)
    # Drop explicit nulls so required fields can't be silently cleared —
    # same invariant as homes/lists/users/categories. For arrays, dropping
    # a null means "leave untouched"; the client must pass [] to clear.
    update_data: dict = {}
    for key, value in raw.items():
        if value is None:
            continue
        if key == "date":
            update_data["date"] = _to_db_date(value)
        elif key == "categories":
            await _ensure_categories_exist(db, value)
            update_data["categories"] = [ObjectId(c) for c in value]
        elif key == "paid_by":
            await _ensure_user_is_home_member(db, home_id, value)
            update_data["paid_by"] = ObjectId(value)
        elif key == "divided_by":
            await _ensure_divided_by_members(db, home_id, value)
            update_data["divided_by"] = [
                {
                    "user_id": ObjectId(entry["user_id"]),
                    "total": entry["total"],
                }
                for entry in value
            ]
        else:
            update_data[key] = value

    if not update_data:
        return expense

    updated = await expenses_repo.update_expense(db, expense_id, update_data)
    if updated is None:
        raise _NOT_FOUND
    return updated


async def delete_expense(
    db: AsyncIOMotorDatabase, expense_id: str, current_user: dict
) -> None:
    await _load_expense_for_user(db, current_user, expense_id)
    deleted = await expenses_repo.delete_expense(db, expense_id)
    if not deleted:
        raise _NOT_FOUND