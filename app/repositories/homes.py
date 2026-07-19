from bson import ObjectId
from motor.motor_asyncio import AsyncIOMotorDatabase

from app.repositories.base import serialize_doc

COLLECTION = "homes"


def _to_oid(home_id: str) -> ObjectId | None:
    return ObjectId(home_id) if ObjectId.is_valid(home_id) else None


async def create_home(db: AsyncIOMotorDatabase, data: dict) -> dict:
    result = await db[COLLECTION].insert_one(data)
    doc = await db[COLLECTION].find_one({"_id": result.inserted_id})
    return serialize_doc(doc)


async def get_home(db: AsyncIOMotorDatabase, home_id: str) -> dict | None:
    oid = _to_oid(home_id)
    if oid is None:
        return None
    doc = await db[COLLECTION].find_one({"_id": oid})
    return serialize_doc(doc)


async def list_homes(db: AsyncIOMotorDatabase) -> list[dict]:
    cursor = db[COLLECTION].find()
    docs = await cursor.to_list(length=None)
    return [serialize_doc(d) for d in docs]


async def update_home(
    db: AsyncIOMotorDatabase, home_id: str, update_data: dict
) -> dict | None:
    oid = _to_oid(home_id)
    if oid is None:
        return None
    await db[COLLECTION].update_one({"_id": oid}, {"$set": update_data})
    doc = await db[COLLECTION].find_one({"_id": oid})
    return serialize_doc(doc)


async def delete_home(db: AsyncIOMotorDatabase, home_id: str) -> bool:
    oid = _to_oid(home_id)
    if oid is None:
        return False
    result = await db[COLLECTION].delete_one({"_id": oid})
    return result.deleted_count == 1