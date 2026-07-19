import pytest
from bson import ObjectId

from app.repositories import expenses as expenses_repo


def _expense_doc(list_id: ObjectId, **overrides) -> dict:
    """Build a raw expense doc as the service would hand it to the repo."""
    doc = {
        "description": "Supermercado",
        "total": 45.30,
        "date": _date("2026-07-19"),
        "list_id": list_id,
        "categories": [ObjectId()],
        "paid_by": ObjectId(),
        "divided_by": [
            {"user_id": ObjectId(), "total": 22.65},
            {"user_id": ObjectId(), "total": 22.65},
        ],
    }
    doc.update(overrides)
    return doc


def _date(iso: str):
    from datetime import datetime, timezone

    return datetime.fromisoformat(iso).replace(tzinfo=timezone.utc)


# --- create ---------------------------------------------------------------


async def test_create_expense_stores_objectids_and_returns_serialized(test_db):
    list_id = ObjectId()
    cat = ObjectId()
    user_a = ObjectId()
    user_b = ObjectId()
    doc = _expense_doc(
        list_id,
        categories=[cat],
        paid_by=user_a,
        divided_by=[
            {"user_id": user_a, "total": 22.65},
            {"user_id": user_b, "total": 22.65},
        ],
    )

    expense = await expenses_repo.create_expense(test_db, doc)

    assert ObjectId.is_valid(expense["id"])
    assert expense["list_id"] == str(list_id)
    assert expense["paid_by"] == str(user_a)
    assert expense["categories"] == [str(cat)]
    assert [d["user_id"] for d in expense["divided_by"]] == [
        str(user_a),
        str(user_b),
    ]
    assert [d["total"] for d in expense["divided_by"]] == [22.65, 22.65]
    persisted = await test_db.expenses.find_one(
        {"_id": ObjectId(expense["id"])}
    )
    assert persisted["list_id"] == list_id
    assert persisted["paid_by"] == user_a
    assert persisted["categories"] == [cat]
    assert persisted["divided_by"][0]["user_id"] == user_a


# --- get ------------------------------------------------------------------


async def test_get_expense_returns_serialized(test_db):
    list_id = ObjectId()
    inserted = await test_db.expenses.insert_one(_expense_doc(list_id))

    expense = await expenses_repo.get_expense(test_db, str(inserted.inserted_id))

    assert expense["id"] == str(inserted.inserted_id)
    assert expense["list_id"] == str(list_id)


async def test_get_expense_missing_returns_none(test_db):
    assert (
        await expenses_repo.get_expense(test_db, "507f1f77bcf86cd799439011")
        is None
    )


@pytest.mark.parametrize("bad", ["not-an-id", "", "abc"])
async def test_get_expense_invalid_id_returns_none(test_db, bad):
    assert await expenses_repo.get_expense(test_db, bad) is None


# --- list by list ---------------------------------------------------------


async def test_list_expenses_by_list_returns_only_that_list_expenses(test_db):
    l1, l2 = ObjectId(), ObjectId()
    await test_db.expenses.insert_many(
        [
            _expense_doc(l1, description="A1"),
            _expense_doc(l1, description="A2"),
            _expense_doc(l2, description="B"),
        ]
    )

    expenses = await expenses_repo.list_expenses_by_list(test_db, str(l1))

    assert sorted(e["description"] for e in expenses) == ["A1", "A2"]
    assert all(e["list_id"] == str(l1) for e in expenses)


async def test_list_expenses_by_list_empty_when_none(test_db):
    assert await expenses_repo.list_expenses_by_list(
        test_db, str(ObjectId())
    ) == []


async def test_list_expenses_by_list_invalid_id_returns_empty(test_db):
    assert await expenses_repo.list_expenses_by_list(test_db, "bad") == []


# --- update ---------------------------------------------------------------


async def test_update_expense_applies_change_and_returns_doc(test_db):
    list_id = ObjectId()
    inserted = await test_db.expenses.insert_one(_expense_doc(list_id))

    updated = await expenses_repo.update_expense(
        test_db, str(inserted.inserted_id), {"description": "Nuevo", "total": 99.9}
    )

    assert updated["description"] == "Nuevo"
    assert updated["total"] == 99.9
    assert updated["list_id"] == str(list_id)  # untouched
    persisted = await test_db.expenses.find_one({"_id": inserted.inserted_id})
    assert persisted["description"] == "Nuevo"
    assert persisted["total"] == 99.9


async def test_update_expense_array_is_replaced_wholesale(test_db):
    list_id = ObjectId()
    inserted = await test_db.expenses.insert_one(_expense_doc(list_id))
    new_cat = ObjectId()

    updated = await expenses_repo.update_expense(
        test_db,
        str(inserted.inserted_id),
        {"categories": [new_cat]},
    )

    assert updated["categories"] == [str(new_cat)]
    persisted = await test_db.expenses.find_one({"_id": inserted.inserted_id})
    assert persisted["categories"] == [new_cat]


async def test_update_expense_missing_returns_none(test_db):
    assert (
        await expenses_repo.update_expense(
            test_db, "507f1f77bcf86cd799439011", {"description": "X"}
        )
        is None
    )


async def test_update_expense_invalid_id_returns_none(test_db):
    assert (
        await expenses_repo.update_expense(test_db, "bad", {"description": "X"})
        is None
    )


# --- delete ---------------------------------------------------------------


async def test_delete_expense_existing_returns_true(test_db):
    list_id = ObjectId()
    inserted = await test_db.expenses.insert_one(_expense_doc(list_id))

    assert (
        await expenses_repo.delete_expense(test_db, str(inserted.inserted_id))
        is True
    )
    assert await test_db.expenses.count_documents({}) == 0


async def test_delete_expense_missing_returns_false(test_db):
    assert (
        await expenses_repo.delete_expense(
            test_db, "507f1f77bcf86cd799439011"
        )
        is False
    )


async def test_delete_expense_invalid_id_returns_false(test_db):
    assert await expenses_repo.delete_expense(test_db, "bad") is False