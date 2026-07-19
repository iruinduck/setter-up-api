from fastapi import HTTPException, status
from motor.motor_asyncio import AsyncIOMotorDatabase
from pymongo.errors import DuplicateKeyError

from app.core.security import hash_password, verify_password
from app.repositories import users as users_repo
from app.schemas.user import UserCreate, UserUpdate

_NOT_FOUND = HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail="User not found")
_CONFLICT = HTTPException(
    status_code=status.HTTP_409_CONFLICT, detail="Email already registered"
)


def _to_insert_dict(payload: UserCreate) -> dict:
    """Translate a validated UserCreate into a Mongo-ready document.

    The password is hashed at this boundary — never store plaintext. ``homes``
    starts empty: membership is granted later through the homes endpoints so
    the invariant "users.homes is the single source of truth" stays centralized
    in ``$push``/``$pull`` on this collection.
    """
    return {
        "name": payload.name,
        "email": payload.email,
        "password_hash": hash_password(payload.password),
        "homes": [],
    }


async def create_user(db: AsyncIOMotorDatabase, payload: UserCreate) -> dict:
    try:
        return await users_repo.create_user(db, _to_insert_dict(payload))
    except DuplicateKeyError:
        raise _CONFLICT


async def list_users(db: AsyncIOMotorDatabase) -> list[dict]:
    return await users_repo.list_users(db)


async def get_user(db: AsyncIOMotorDatabase, user_id: str) -> dict:
    user = await users_repo.get_user(db, user_id)
    if user is None:
        raise _NOT_FOUND
    return user


async def update_user(
    db: AsyncIOMotorDatabase, user_id: str, payload: UserUpdate
) -> dict:
    # Exclude unset fields so unspecified ones are not touched; drop explicit
    # nulls so required fields can never be cleared through PATCH. The password
    # is re-hashed only if provided.
    raw = payload.model_dump(exclude_unset=True)
    update_data: dict = {}
    for key, value in raw.items():
        if value is None:
            continue
        if key == "password":
            update_data["password_hash"] = hash_password(value)
        else:
            update_data[key] = value

    if not update_data:
        # Nothing to change — return current state (still 404 if missing).
        return await get_user(db, user_id)

    existing = await users_repo.get_user(db, user_id)
    if existing is None:
        raise _NOT_FOUND

    # Catch email conflicts at the application layer too, for the case where the
    # repo's update returned `(doc, True)` but the caller wants a clean 409.
    if "email" in update_data and update_data["email"] != existing.get("email"):
        await _ensure_email_available(db, update_data["email"])

    updated, conflict = await users_repo.update_user(db, user_id, update_data)
    if updated is None:
        raise _NOT_FOUND
    if conflict:
        raise _CONFLICT
    return updated


async def _ensure_email_available(db: AsyncIOMotorDatabase, email: str) -> None:
    """Pre-check email uniqueness for updates. Combined with the unique index,
    this is a race-tolerant guard: the index is the actual integrity boundary,
    this check just produces a cleaner response in the common (non-concurrent) case.
    """
    existing = await users_repo.get_user_by_email(db, email)
    if existing is not None:
        raise _CONFLICT


async def delete_user(db: AsyncIOMotorDatabase, user_id: str) -> None:
    deleted = await users_repo.delete_user(db, user_id)
    if not deleted:
        raise _NOT_FOUND


async def authenticate(
    db: AsyncIOMotorDatabase, email: str, password: str
) -> dict | None:
    """Verify credentials and return the user doc, or ``None``.

    Returning a single ``None`` for both "no such user" and "wrong password"
    is deliberate: it avoids leaking which emails are registered and keeps the
    auth route logic trivial. Timing-safe comparison is handled by bcrypt.
    """
    user = await users_repo.get_user_by_email(db, email)
    if user is None:
        return None
    if not verify_password(password, str(user.get("password_hash", ""))):
        return None
    return user