from bson import ObjectId
from motor.motor_asyncio import AsyncIOMotorDatabase
from pymongo.errors import DuplicateKeyError

from app.repositories.base import serialize_doc

COLLECTION = "categories"


def _to_oid(value: str) -> ObjectId | None:
    return ObjectId(value) if ObjectId.is_valid(value) else None


async def create_category(db: AsyncIOMotorDatabase, data: dict) -> dict:
    """Insert a category document.

    Raises :class:`DuplicateKeyError` when the unique index on ``name``
    rejects the insert. The caller (service) translates that into HTTP 409.
    """
    result = await db[COLLECTION].insert_one(data)
    doc = await db[COLLECTION].find_one({"_id": result.inserted_id})
    return serialize_doc(doc)


async def get_category(db: AsyncIOMotorDatabase, category_id: str) -> dict | None:
    oid = _to_oid(category_id)
    if oid is None:
        return None
    doc = await db[COLLECTION].find_one({"_id": oid})
    return serialize_doc(doc)


async def get_category_by_name(db: AsyncIOMotorDatabase, name: str) -> dict | None:
    """Look up by the (unique) name. Backed by the ``categories.name`` index."""
    doc = await db[COLLECTION].find_one({"name": name})
    return serialize_doc(doc)


async def list_categories(db: AsyncIOMotorDatabase) -> list[dict]:
    # Stable, alphabetical order: the category catalog is small and is shown
    # to users in dropdowns/pickers — sorting by name keeps the API output
    # predictable without per-call ordering.
    cursor = db[COLLECTION].find().sort("name", 1)
    docs = await cursor.to_list(length=None)
    return [serialize_doc(d) for d in docs]


async def update_category(
    db: AsyncIOMotorDatabase, category_id: str, update_data: dict
) -> tuple[dict | None, bool]:
    """Apply a partial update and return ``(updated_doc, conflict)``.

    ``conflict=True`` signals a duplicate ``name`` (HTTP 409); the document is
    not modified in that case. Returns ``(None, False)`` for invalid/missing
    ids.
    """
    oid = _to_oid(category_id)
    if oid is None:
        return None, False
    try:
        await db[COLLECTION].update_one({"_id": oid}, {"$set": update_data})
    except DuplicateKeyError:
        doc = await db[COLLECTION].find_one({"_id": oid})
        return serialize_doc(doc), True
    doc = await db[COLLECTION].find_one({"_id": oid})
    return serialize_doc(doc), False


async def delete_category(db: AsyncIOMotorDatabase, category_id: str) -> bool:
    oid = _to_oid(category_id)
    if oid is None:
        return False
    result = await db[COLLECTION].delete_one({"_id": oid})
    return result.deleted_count == 1