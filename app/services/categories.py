from fastapi import HTTPException, status
from motor.motor_asyncio import AsyncIOMotorDatabase
from pymongo.errors import DuplicateKeyError

from app.repositories import categories as categories_repo
from app.schemas.category import CategoryCreate, CategoryUpdate

_NOT_FOUND = HTTPException(
    status_code=status.HTTP_404_NOT_FOUND, detail="Category not found"
)
_CONFLICT = HTTPException(
    status_code=status.HTTP_409_CONFLICT, detail="Category name already exists"
)


async def create_category(
    db: AsyncIOMotorDatabase, payload: CategoryCreate
) -> dict:
    try:
        return await categories_repo.create_category(db, {"name": payload.name})
    except DuplicateKeyError:
        raise _CONFLICT


async def list_categories(db: AsyncIOMotorDatabase) -> list[dict]:
    return await categories_repo.list_categories(db)


async def get_category(db: AsyncIOMotorDatabase, category_id: str) -> dict:
    category = await categories_repo.get_category(db, category_id)
    if category is None:
        raise _NOT_FOUND
    return category


async def _ensure_name_available(
    db: AsyncIOMotorDatabase, name: str, current_name: str | None
) -> None:
    """Pre-check name uniqueness for updates.

    Combines with the unique index as a race-tolerant guard: the index is the
    integrity boundary, this check just produces a cleaner 409 in the common
    (non-concurrent) case. ``current_name`` skips the check when the new name
    equals the user's current name (a no-op update should not 409 on itself).
    """
    if current_name is not None and name == current_name:
        return
    existing = await categories_repo.get_category_by_name(db, name)
    if existing is not None:
        raise _CONFLICT


async def update_category(
    db: AsyncIOMotorDatabase, category_id: str, payload: CategoryUpdate
) -> dict:
    # Drop unset fields AND explicit nulls so the name can never be cleared
    # via PATCH — same invariant as homes/lists/users.
    raw = payload.model_dump(exclude_unset=True)
    update_data = {k: v for k, v in raw.items() if v is not None}

    if not update_data:
        # Nothing to change — return current state (still 404 if missing).
        return await get_category(db, category_id)

    existing = await categories_repo.get_category(db, category_id)
    if existing is None:
        raise _NOT_FOUND

    if "name" in update_data:
        await _ensure_name_available(
            db, update_data["name"], existing.get("name")
        )

    updated, conflict = await categories_repo.update_category(
        db, category_id, update_data
    )
    if updated is None:
        raise _NOT_FOUND
    if conflict:
        raise _CONFLICT
    return updated


async def delete_category(
    db: AsyncIOMotorDatabase, category_id: str
) -> None:
    deleted = await categories_repo.delete_category(db, category_id)
    if not deleted:
        raise _NOT_FOUND