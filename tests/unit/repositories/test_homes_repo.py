import pytest
from bson import ObjectId
from pymongo.errors import DuplicateKeyError

from app.repositories import homes as homes_repo
from app.repositories import users as users_repo


# --- create / get / list --------------------------------------------------


async def test_create_home_returns_serialized_doc(test_db):
    home = await homes_repo.create_home(test_db, {"name": "Piso Centro"})

    assert home["name"] == "Piso Centro"
    assert "_id" not in home
    assert ObjectId.is_valid(home["id"])
    # Persisted in the collection.
    assert await test_db.homes.count_documents({"_id": ObjectId(home["id"])}) == 1


async def test_get_home_serializes_and_returns_existing(test_db):
    inserted = await test_db.homes.insert_one({"name": "Loft"})
    home = await homes_repo.get_home(test_db, str(inserted.inserted_id))

    assert home == {"id": str(inserted.inserted_id), "name": "Loft"}


async def test_get_home_returns_none_for_missing_id(test_db):
    assert await homes_repo.get_home(test_db, "507f1f77bcf86cd799439011") is None


@pytest.mark.parametrize("bad", ["not-an-id", "", "abc"])
async def test_get_home_returns_none_for_invalid_id(test_db, bad):
    assert await homes_repo.get_home(test_db, bad) is None


async def test_list_homes_returns_all_serialized(test_db):
    await test_db.homes.insert_many([{"name": "A"}, {"name": "B"}])

    homes = await homes_repo.list_homes(test_db)

    assert sorted(h["name"] for h in homes) == ["A", "B"]
    assert all("_id" not in h for h in homes)


# --- update ---------------------------------------------------------------


async def test_update_home_applies_change_and_returns_doc(test_db):
    inserted = await test_db.homes.insert_one({"name": "Old"})
    home = await homes_repo.update_home(
        test_db, str(inserted.inserted_id), {"name": "New"}
    )

    assert home["name"] == "New"
    persisted = await test_db.homes.find_one({"_id": inserted.inserted_id})
    assert persisted["name"] == "New"


async def test_update_home_missing_returns_none(test_db):
    assert (
        await homes_repo.update_home(
            test_db, "507f1f77bcf86cd799439011", {"name": "X"}
        )
        is None
    )


async def test_update_home_invalid_id_returns_none(test_db):
    assert await homes_repo.update_home(test_db, "bad", {"name": "X"}) is None


# --- delete ---------------------------------------------------------------


async def test_delete_home_returns_true_on_existing(test_db):
    inserted = await test_db.homes.insert_one({"name": "Bye"})

    assert await homes_repo.delete_home(test_db, str(inserted.inserted_id)) is True
    assert await test_db.homes.count_documents({}) == 0


async def test_delete_home_missing_returns_false(test_db):
    assert (
        await homes_repo.delete_home(test_db, "507f1f77bcf86cd799439011")
        is False
    )


async def test_delete_home_invalid_id_returns_false(test_db):
    assert await homes_repo.delete_home(test_db, "bad") is False


# --- list_home_members (inverse query) ------------------------------------


async def test_find_users_by_home_returns_only_members(test_db):
    h1 = ObjectId()
    h2 = ObjectId()
    await test_db.users.insert_many(
        [
            {"name": "Ana", "email": "a@x.com", "homes": [h1]},
            {"name": "Beto", "email": "b@x.com", "homes": [h1, h2]},
            {"name": "Solo", "email": "c@x.com", "homes": [h2]},
            {"name": "None", "email": "d@x.com", "homes": []},
        ]
    )

    members = await users_repo.find_users_by_home(test_db, str(h1))

    assert sorted(m["name"] for m in members) == ["Ana", "Beto"]
    # Each member's homes array is stringified by serialize_doc.
    assert all(isinstance(h, str) for h in members[0]["homes"])


async def test_find_users_by_home_invalid_id_returns_empty(test_db):
    assert await users_repo.find_users_by_home(test_db, "not-an-id") == []


async def test_find_users_by_home_missing_returns_empty(test_db):
    assert (
        await users_repo.find_users_by_home(test_db, "507f1f77bcf86cd799439011")
        == []
    )