import pytest
from bson import ObjectId

from app.repositories import lists as lists_repo


# --- create ---------------------------------------------------------------


async def test_create_list_stores_home_id_as_objectid(test_db):
    h = ObjectId()
    lst = await lists_repo.create_list(
        test_db, {"name": "Compra", "home_id": h}
    )

    assert lst["name"] == "Compra"
    assert ObjectId.is_valid(lst["id"])
    assert lst["home_id"] == str(h)
    persisted = await test_db.lists.find_one({"_id": ObjectId(lst["id"])})
    assert persisted["home_id"] == h  # stored as ObjectId, not str


# --- get ------------------------------------------------------------------


async def test_get_list_returns_serialized(test_db):
    h = ObjectId()
    inserted = await test_db.lists.insert_one({"name": "L", "home_id": h})

    lst = await lists_repo.get_list(test_db, str(inserted.inserted_id))

    assert lst == {"id": str(inserted.inserted_id), "name": "L", "home_id": str(h)}


async def test_get_list_missing_returns_none(test_db):
    assert await lists_repo.get_list(test_db, "507f1f77bcf86cd799439011") is None


@pytest.mark.parametrize("bad", ["not-an-id", "", "abc"])
async def test_get_list_invalid_id_returns_none(test_db, bad):
    assert await lists_repo.get_list(test_db, bad) is None


# --- list by home ---------------------------------------------------------


async def test_list_lists_by_home_returns_only_that_home_lists(test_db):
    h1, h2 = ObjectId(), ObjectId()
    await test_db.lists.insert_many(
        [
            {"name": "A1", "home_id": h1},
            {"name": "A2", "home_id": h1},
            {"name": "B", "home_id": h2},
        ]
    )

    lists = await lists_repo.list_lists_by_home(test_db, str(h1))

    assert sorted(l["name"] for l in lists) == ["A1", "A2"]
    assert all(l["home_id"] == str(h1) for l in lists)


async def test_list_lists_by_home_empty_when_none(test_db):
    h = ObjectId()

    assert await lists_repo.list_lists_by_home(test_db, str(h)) == []


async def test_list_lists_by_home_invalid_id_returns_empty(test_db):
    assert await lists_repo.list_lists_by_home(test_db, "bad") == []


# --- update ---------------------------------------------------------------


async def test_update_list_applies_change_and_returns_doc(test_db):
    h = ObjectId()
    inserted = await test_db.lists.insert_one({"name": "Old", "home_id": h})
    lst = await lists_repo.update_list(
        test_db, str(inserted.inserted_id), {"name": "New"}
    )

    assert lst["name"] == "New"
    assert lst["home_id"] == str(h)  # unaffected
    persisted = await test_db.lists.find_one({"_id": inserted.inserted_id})
    assert persisted["name"] == "New"


async def test_update_list_missing_returns_none(test_db):
    assert (
        await lists_repo.update_list(test_db, "507f1f77bcf86cd799439011", {"name": "X"})
        is None
    )


async def test_update_list_invalid_id_returns_none(test_db):
    assert await lists_repo.update_list(test_db, "bad", {"name": "X"}) is None


# --- delete ---------------------------------------------------------------


async def test_delete_list_existing_returns_true(test_db):
    h = ObjectId()
    inserted = await test_db.lists.insert_one({"name": "L", "home_id": h})

    assert await lists_repo.delete_list(test_db, str(inserted.inserted_id)) is True
    assert await test_db.lists.count_documents({}) == 0


async def test_delete_list_missing_returns_false(test_db):
    assert (
        await lists_repo.delete_list(test_db, "507f1f77bcf86cd799439011") is False
    )


async def test_delete_list_invalid_id_returns_false(test_db):
    assert await lists_repo.delete_list(test_db, "bad") is False