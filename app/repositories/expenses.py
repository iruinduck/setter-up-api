from bson import ObjectId
from motor.motor_asyncio import AsyncIOMotorDatabase

from app.repositories.base import serialize_doc

COLLECTION = "expenses"


def _to_oid(value: str) -> ObjectId | None:
    return ObjectId(value) if ObjectId.is_valid(value) else None


async def create_expense(db: AsyncIOMotorDatabase, data: dict) -> dict:
    result = await db[COLLECTION].insert_one(data)
    doc = await db[COLLECTION].find_one({"_id": result.inserted_id})
    return serialize_doc(doc)


async def get_expense(db: AsyncIOMotorDatabase, expense_id: str) -> dict | None:
    oid = _to_oid(expense_id)
    if oid is None:
        return None
    doc = await db[COLLECTION].find_one({"_id": oid})
    return serialize_doc(doc)


async def list_expenses_by_list(
    db: AsyncIOMotorDatabase, list_id: str
) -> list[dict]:
    """All expenses belonging to a list, ordered by ``_id`` for stable
    pagination. Backed by the ``expenses.list_id`` index.
    """
    list_oid = _to_oid(list_id)
    if list_oid is None:
        return []
    cursor = db[COLLECTION].find({"list_id": list_oid}).sort("_id", 1)
    docs = await cursor.to_list(length=None)
    return [serialize_doc(d) for d in docs]


async def update_expense(
    db: AsyncIOMotorDatabase, expense_id: str, update_data: dict
) -> dict | None:
    oid = _to_oid(expense_id)
    if oid is None:
        return None
    await db[COLLECTION].update_one({"_id": oid}, {"$set": update_data})
    doc = await db[COLLECTION].find_one({"_id": oid})
    return serialize_doc(doc)


async def delete_expense(db: AsyncIOMotorDatabase, expense_id: str) -> bool:
    oid = _to_oid(expense_id)
    if oid is None:
        return False
    result = await db[COLLECTION].delete_one({"_id": oid})
    return result.deleted_count == 1