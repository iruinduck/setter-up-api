from bson import ObjectId
from motor.motor_asyncio import AsyncIOMotorDatabase
from pymongo.errors import DuplicateKeyError

from app.repositories.base import serialize_doc

COLLECTION = "users"


def _to_oid(user_id: str) -> ObjectId | None:
    return ObjectId(user_id) if ObjectId.is_valid(user_id) else None


async def create_user(db: AsyncIOMotorDatabase, data: dict) -> dict:
    """Insert a user document.

    Raises :class:`DuplicateKeyError` when the unique index on ``email``
    rejects the insert. The caller (service) is responsible for translating
    that into an HTTP 409 — the repository stays transport-agnostic.
    """
    result = await db[COLLECTION].insert_one(data)
    doc = await db[COLLECTION].find_one({"_id": result.inserted_id})
    return serialize_doc(doc)


async def get_user(db: AsyncIOMotorDatabase, user_id: str) -> dict | None:
    oid = _to_oid(user_id)
    if oid is None:
        return None
    doc = await db[COLLECTION].find_one({"_id": oid})
    return serialize_doc(doc)


async def get_user_by_email(db: AsyncIOMotorDatabase, email: str) -> dict | None:
    """Returns the raw user doc (including ``password_hash``).

    Mailbox comparison is intentionally case-sensitive: ``EmailStr`` normalizes
    the address at the schema boundary, so callers should already be passing a
    canonical form. The unique index on ``email`` backs this lookup.
    """
    doc = await db[COLLECTION].find_one({"email": email})
    return serialize_doc(doc)


async def list_users(db: AsyncIOMotorDatabase) -> list[dict]:
    cursor = db[COLLECTION].find()
    docs = await cursor.to_list(length=None)
    return [serialize_doc(d) for d in docs]


async def update_user(
    db: AsyncIOMotorDatabase, user_id: str, update_data: dict
) -> tuple[dict | None, bool]:
    """Apply a partial update and return ``(updated_doc, conflict)``.

    ``conflict=True`` signals a duplicate ``email`` (HTTP 409); the service
    decides the response. On conflict the document is not modified.
    """
    oid = _to_oid(user_id)
    if oid is None:
        return None, False
    try:
        await db[COLLECTION].update_one({"_id": oid}, {"$set": update_data})
    except DuplicateKeyError:
        # Fetch the current doc so a 409 can still carry the unmodified user
        # back to the caller if useful; service currently ignores it.
        doc = await db[COLLECTION].find_one({"_id": oid})
        return serialize_doc(doc), True
    doc = await db[COLLECTION].find_one({"_id": oid})
    return serialize_doc(doc), False


async def delete_user(db: AsyncIOMotorDatabase, user_id: str) -> bool:
    oid = _to_oid(user_id)
    if oid is None:
        return False
    result = await db[COLLECTION].delete_one({"_id": oid})
    return result.deleted_count == 1


async def find_users_by_home(
    db: AsyncIOMotorDatabase, home_id: str
) -> list[dict]:
    """Inverse membership query.

    Per the data model, ``homes`` never stores members. Membership is resolved
    by querying ``users`` filtered by ``homes: <home_id>``. This is the query
    the ``users.homes`` index is meant to accelerate.
    """
    if not ObjectId.is_valid(home_id):
        return []
    cursor = db[COLLECTION].find({"homes": ObjectId(home_id)})
    docs = await cursor.to_list(length=None)
    return [serialize_doc(d) for d in docs]


async def add_home_to_user(
    db: AsyncIOMotorDatabase, user_id: str, home_id: str
) -> bool | None:
    """Idempotently ``$push`` a home id onto ``users.homes``.

    Returns:
        ``True``  — home was added (user was not a member)
        ``False`` — user already a member (no change)
        ``None``  — invalid id or user does not exist

    The service verifies the home exists separately, so ``None`` here is only
    treated as "user not found".
    """
    oid = _to_oid(user_id)
    home_oid = _to_oid(home_id)
    if oid is None or home_oid is None:
        return None
    result = await db[COLLECTION].update_one(
        {"_id": oid, "homes": {"$ne": home_oid}},
        {"$push": {"homes": home_oid}},
    )
    # matched_count == 0 → user missing OR already a member. Disambiguate with
    # a cheap existence check so the service can raise a clean 404.
    if result.matched_count == 0:
        exists = await db[COLLECTION].count_documents({"_id": oid}, limit=1)
        return False if exists else None
    return True


async def remove_home_from_user(
    db: AsyncIOMotorDatabase, user_id: str, home_id: str
) -> bool | None:
    """Idempotent ``$pull`` of a home id from ``users.homes``.

    Returns:
        ``True``  — user exists (member or not; ``$pull`` is a no-op if absent)
        ``None``  — invalid id or user does not exist
    """
    oid = _to_oid(user_id)
    home_oid = _to_oid(home_id)
    if oid is None or home_oid is None:
        return None
    exists = await db[COLLECTION].count_documents({"_id": oid}, limit=1)
    if exists == 0:
        return None
    await db[COLLECTION].update_one(
        {"_id": oid}, {"$pull": {"homes": home_oid}}
    )
    return True