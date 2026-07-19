from bson import ObjectId
from motor.motor_asyncio import AsyncIOMotorDatabase

from app.repositories.base import serialize_doc

COLLECTION = "lists"


def _to_oid(value: str) -> ObjectId | None:
    return ObjectId(value) if ObjectId.is_valid(value) else None


async def create_list(db: AsyncIOMotorDatabase, data: dict) -> dict:
    result = await db[COLLECTION].insert_one(data)
    doc = await db[COLLECTION].find_one({"_id": result.inserted_id})
    return serialize_doc(doc)


async def get_list(db: AsyncIOMotorDatabase, list_id: str) -> dict | None:
    oid = _to_oid(list_id)
    if oid is None:
        return None
    doc = await db[COLLECTION].find_one({"_id": oid})
    return serialize_doc(doc)


async def list_lists_by_home(
    db: AsyncIOMotorDatabase, home_id: str
) -> list[dict]:
    """All lists belonging to a home, ordered by ``_id`` for stable pagination.

    Backed by the ``lists.home_id`` index.
    """
    home_oid = _to_oid(home_id)
    if home_oid is None:
        return []
    cursor = db[COLLECTION].find({"home_id": home_oid}).sort("_id", 1)
    docs = await cursor.to_list(length=None)
    return [serialize_doc(d) for d in docs]


async def update_list(
    db: AsyncIOMotorDatabase, list_id: str, update_data: dict
) -> dict | None:
    oid = _to_oid(list_id)
    if oid is None:
        return None
    await db[COLLECTION].update_one({"_id": oid}, {"$set": update_data})
    doc = await db[COLLECTION].find_one({"_id": oid})
    return serialize_doc(doc)


async def delete_list(db: AsyncIOMotorDatabase, list_id: str) -> bool:
    oid = _to_oid(list_id)
    if oid is None:
        return False
    result = await db[COLLECTION].delete_one({"_id": oid})
    return result.deleted_count == 1