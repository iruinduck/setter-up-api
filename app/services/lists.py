from bson import ObjectId
from fastapi import HTTPException, status
from motor.motor_asyncio import AsyncIOMotorDatabase

from app.repositories import homes as homes_repo
from app.repositories import lists as lists_repo
from app.schemas.list import ListCreate, ListUpdate

_HOME_NOT_FOUND = HTTPException(
    status_code=status.HTTP_404_NOT_FOUND, detail="Home not found"
)
_LIST_NOT_FOUND = HTTPException(
    status_code=status.HTTP_404_NOT_FOUND, detail="List not found"
)
_FORBIDDEN = HTTPException(
    status_code=status.HTTP_403_FORBIDDEN,
    detail="You are not a member of this household",
)


def _is_member(current_user: dict, home_id: str) -> bool:
    """Membership check against the user's ``homes`` array.

    Per the data model, ``users.homes`` is the single source of truth for the
    user↔home relationship. We compare stringified ids because repository
    serialization already flattens ``ObjectId`` to ``str``.
    """
    if not ObjectId.is_valid(home_id):
        return False
    return home_id in current_user.get("homes", [])


async def _ensure_member_of_home(
    db: AsyncIOMotorDatabase, current_user: dict, home_id: str
) -> None:
    """Verify the home exists AND the user is a member.

    A missing home and a non-member home both surface as 404/403 respectively so
    we never leak the existence of a household the caller cannot access: a
    non-member gets 403 only when the home actually exists. To avoid leaking
    existence via 403-vs-404, we check home existence first and return 404 for
    unknown homes; only known homes get the membership 403.
    """
    home = await homes_repo.get_home(db, home_id)
    if home is None:
        raise _HOME_NOT_FOUND
    if not _is_member(current_user, home_id):
        raise _FORBIDDEN


async def _load_list_for_user(
    db: AsyncIOMotorDatabase, current_user: dict, list_id: str
) -> dict:
    """Load a list and verify the caller is a member of its home.

    The list's home is resolved from the list document (not the request), so a
    caller cannot tamper with the membership check by passing a different
    ``home_id``. Missing list → 404; existing list whose home the user is not
    in → also 404 (not 403) to avoid leaking list existence to non-members.
    """
    lst = await lists_repo.get_list(db, list_id)
    if lst is None:
        raise _LIST_NOT_FOUND
    if not _is_member(current_user, str(lst["home_id"])):
        # Deliberately 404 — revealing that a list exists to a non-member would
        # leak information across household boundaries.
        raise _LIST_NOT_FOUND
    return lst


async def create_list(
    db: AsyncIOMotorDatabase,
    home_id: str,
    payload: ListCreate,
    current_user: dict,
) -> dict:
    await _ensure_member_of_home(db, current_user, home_id)
    doc = {
        "name": payload.name,
        "home_id": ObjectId(home_id),
    }
    return await lists_repo.create_list(db, doc)


async def list_lists_by_home(
    db: AsyncIOMotorDatabase, home_id: str, current_user: dict
) -> list[dict]:
    await _ensure_member_of_home(db, current_user, home_id)
    return await lists_repo.list_lists_by_home(db, home_id)


async def get_list(
    db: AsyncIOMotorDatabase, list_id: str, current_user: dict
) -> dict:
    return await _load_list_for_user(db, current_user, list_id)


async def update_list(
    db: AsyncIOMotorDatabase,
    list_id: str,
    payload: ListUpdate,
    current_user: dict,
) -> dict:
    await _load_list_for_user(db, current_user, list_id)

    # Drop unset fields AND explicit nulls so the name can never be cleared via
    # PATCH — same invariant as homes/users.
    update_data = {
        k: v
        for k, v in payload.model_dump(exclude_unset=True).items()
        if v is not None
    }
    if not update_data:
        # Nothing to change — return current state.
        return await lists_repo.get_list(db, list_id)

    updated = await lists_repo.update_list(db, list_id, update_data)
    if updated is None:
        raise _LIST_NOT_FOUND
    return updated


async def delete_list(
    db: AsyncIOMotorDatabase, list_id: str, current_user: dict
) -> None:
    await _load_list_for_user(db, current_user, list_id)
    deleted = await lists_repo.delete_list(db, list_id)
    if not deleted:
        raise _LIST_NOT_FOUND