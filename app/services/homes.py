from fastapi import HTTPException, status
from motor.motor_asyncio import AsyncIOMotorDatabase

from app.repositories import homes as homes_repo
from app.repositories import users as users_repo
from app.schemas.home import HomeCreate, HomeUpdate

_HOME_NOT_FOUND = HTTPException(
    status_code=status.HTTP_404_NOT_FOUND, detail="Home not found"
)
_USER_NOT_FOUND = HTTPException(
    status_code=status.HTTP_404_NOT_FOUND, detail="User not found"
)


async def create_home(db: AsyncIOMotorDatabase, payload: HomeCreate) -> dict:
    return await homes_repo.create_home(db, payload.model_dump())


async def list_homes(db: AsyncIOMotorDatabase) -> list[dict]:
    return await homes_repo.list_homes(db)


async def get_home(db: AsyncIOMotorDatabase, home_id: str) -> dict:
    home = await homes_repo.get_home(db, home_id)
    if home is None:
        raise _HOME_NOT_FOUND
    return home


async def update_home(
    db: AsyncIOMotorDatabase, home_id: str, payload: HomeUpdate
) -> dict:
    # Drop unset fields AND explicit nulls so a name can never be cleared via
    # PATCH. This keeps the required-non-empty invariant from HomeBase intact.
    update_data = {
        k: v
        for k, v in payload.model_dump(exclude_unset=True).items()
        if v is not None
    }
    if not update_data:
        # Nothing to change — return current state (still 404 if missing).
        return await get_home(db, home_id)

    home = await homes_repo.update_home(db, home_id, update_data)
    if home is None:
        raise _HOME_NOT_FOUND
    return home


async def delete_home(db: AsyncIOMotorDatabase, home_id: str) -> None:
    deleted = await homes_repo.delete_home(db, home_id)
    if not deleted:
        raise _HOME_NOT_FOUND


async def list_home_members(
    db: AsyncIOMotorDatabase, home_id: str
) -> list[dict]:
    # Verifying the home exists first gives a clean 404 for an unknown home
    # rather than returning an empty member list for a non-existent home.
    await get_home(db, home_id)
    return await users_repo.find_users_by_home(db, home_id)


async def add_member(
    db: AsyncIOMotorDatabase, home_id: str, user_id: str
) -> bool:
    """Add a user to a home.

    Returns ``True`` if the user was added in this call, ``False`` if they were
    already a member (idempotent 200). Raises 404 for an unknown home or user.

    Membership lives ONLY in ``users.homes`` (per the data model), so this call
    is a single ``$push`` on the users collection — ``homes`` is untouched.
    """
    await get_home(db, home_id)
    # Confirm the user exists before attempting the $push so repo's ``None``
    # can only mean "invalid id".
    user = await users_repo.get_user(db, user_id)
    if user is None:
        raise _USER_NOT_FOUND

    added = await users_repo.add_home_to_user(db, user_id, home_id)
    if added is None:
        raise _USER_NOT_FOUND
    return added


async def remove_member(
    db: AsyncIOMotorDatabase, home_id: str, user_id: str
) -> None:
    """Remove a user from a home. Idempotent: removing a non-member of an
    existing user is a success, matching REST ``DELETE`` semantics.

    Like ``add_member``, this only touches ``users.homes`` via ``$pull``.
    """
    await get_home(db, home_id)
    user = await users_repo.get_user(db, user_id)
    if user is None:
        raise _USER_NOT_FOUND

    result = await users_repo.remove_home_from_user(db, user_id, home_id)
    if result is None:
        raise _USER_NOT_FOUND