import pytest
from bson import ObjectId
from pymongo.errors import DuplicateKeyError

from app.repositories import users as users_repo


# --- create ---------------------------------------------------------------


async def test_create_user_persists_doc_and_returns_serialized(test_db):
    user = await users_repo.create_user(
        test_db,
        {
            "name": "Ana",
            "email": "ana@x.com",
            "password_hash": "irrelevant",
            "homes": [],
        },
    )

    assert user["email"] == "ana@x.com"
    assert ObjectId.is_valid(user["id"])
    assert user["homes"] == []  # empty list serialized (not missing)
    persisted = await test_db.users.find_one({"_id": ObjectId(user["id"])})
    assert persisted["password_hash"] == "irrelevant"


async def test_create_user_duplicate_email_raises_duplicate_key(test_db):
    # The unique email index is in place via test_db → ensure_indexes in conftest.
    await users_repo.create_user(
        test_db,
        {"name": "A", "email": "dup@x.com", "password_hash": "h", "homes": []},
    )

    with pytest.raises(DuplicateKeyError):
        await users_repo.create_user(
            test_db,
            {"name": "B", "email": "dup@x.com", "password_hash": "h", "homes": []},
        )


# --- get ------------------------------------------------------------------


async def test_get_user_returns_serialized(test_db):
    inserted = await test_db.users.insert_one(
        {"name": "Ana", "email": "ana@x.com", "password_hash": "h", "homes": []}
    )

    user = await users_repo.get_user(test_db, str(inserted.inserted_id))

    assert user["email"] == "ana@x.com"
    assert user["id"] == str(inserted.inserted_id)


async def test_get_user_missing_returns_none(test_db):
    assert await users_repo.get_user(test_db, "507f1f77bcf86cd799439011") is None


@pytest.mark.parametrize("bad", ["not-an-id", "", "abc"])
async def test_get_user_invalid_id_returns_none(test_db, bad):
    assert await users_repo.get_user(test_db, bad) is None


# --- get by email ---------------------------------------------------------


async def test_get_user_by_email_returns_serialized(test_db):
    await test_db.users.insert_one(
        {"name": "Ana", "email": "ana@x.com", "password_hash": "h", "homes": []}
    )

    user = await users_repo.get_user_by_email(test_db, "ana@x.com")

    assert user is not None
    assert user["email"] == "ana@x.com"
    assert user["password_hash"] == "h"  # raw hash visible at repo layer


async def test_get_user_by_email_missing_returns_none(test_db):
    assert (
        await users_repo.get_user_by_email(test_db, "ghost@x.com") is None
    )


# --- list -----------------------------------------------------------------


async def test_list_users_serializes_all(test_db):
    await test_db.users.insert_many(
        [
            {"name": "A", "email": "a@x.com", "password_hash": "h", "homes": []},
            {"name": "B", "email": "b@x.com", "password_hash": "h", "homes": []},
        ]
    )

    users = await users_repo.list_users(test_db)

    assert sorted(u["email"] for u in users) == ["a@x.com", "b@x.com"]
    # The repository is NOT responsible for redacting secrets — that is the
    # response model's job. The hash therefore surfaces here in plaintext form
    # so the service / route layers can decide what to expose.
    assert all(u.get("password_hash") == "h" for u in users)


# --- update ---------------------------------------------------------------


async def test_update_user_applies_fields_and_returns_no_conflict(test_db):
    inserted = await test_db.users.insert_one(
        {"name": "Ana", "email": "ana@x.com", "password_hash": "h", "homes": []}
    )

    user, conflict = await users_repo.update_user(
        test_db, str(inserted.inserted_id), {"name": "Ana2"}
    )

    assert user["name"] == "Ana2"
    assert conflict is False
    persisted = await test_db.users.find_one({"_id": inserted.inserted_id})
    assert persisted["name"] == "Ana2"


async def test_update_user_to_duplicate_email_signals_conflict(test_db):
    await test_db.users.insert_one(
        {"name": "A", "email": "a@x.com", "password_hash": "h", "homes": []}
    )
    b = await test_db.users.insert_one(
        {"name": "B", "email": "b@x.com", "password_hash": "h", "homes": []}
    )

    user, conflict = await users_repo.update_user(
        test_db, str(b.inserted_id), {"email": "a@x.com"}
    )

    assert conflict is True
    # The doc was not modified — still b@x.com in the DB.
    persisted = await test_db.users.find_one({"_id": b.inserted_id})
    assert persisted["email"] == "b@x.com"


async def test_update_user_missing_returns_none_no_conflict(test_db):
    user, conflict = await users_repo.update_user(
        test_db, "507f1f77bcf86cd799439011", {"name": "X"}
    )

    assert user is None
    assert conflict is False


async def test_update_user_invalid_id_returns_none_no_conflict(test_db):
    user, conflict = await users_repo.update_user(test_db, "bad", {"name": "X"})

    assert user is None
    assert conflict is False


# --- delete ---------------------------------------------------------------


async def test_delete_user_existing_returns_true(test_db):
    inserted = await test_db.users.insert_one(
        {"name": "Ana", "email": "a@x.com", "password_hash": "h", "homes": []}
    )

    assert await users_repo.delete_user(test_db, str(inserted.inserted_id)) is True
    assert await test_db.users.count_documents({}) == 0


async def test_delete_user_missing_returns_false(test_db):
    assert (
        await users_repo.delete_user(test_db, "507f1f77bcf86cd799439011")
        is False
    )


async def test_delete_user_invalid_id_returns_false(test_db):
    assert await users_repo.delete_user(test_db, "bad") is False


# --- add_home_to_user / remove_home_from_user -----------------------------


async def test_add_home_pushes_and_returns_true(test_db):
    h = ObjectId()
    user = await test_db.users.insert_one(
        {"name": "Ana", "email": "a@x.com", "password_hash": "h", "homes": []}
    )

    added = await users_repo.add_home_to_user(test_db, str(user.inserted_id), str(h))

    assert added is True
    persisted = await test_db.users.find_one({"_id": user.inserted_id})
    assert persisted["homes"] == [h]


async def test_add_home_when_already_member_is_idempotent_returns_false(test_db):
    h = ObjectId()
    user = await test_db.users.insert_one(
        {"name": "Ana", "email": "a@x.com", "password_hash": "h", "homes": [h]}
    )

    added = await users_repo.add_home_to_user(test_db, str(user.inserted_id), str(h))

    assert added is False  # no change
    persisted = await test_db.users.find_one({"_id": user.inserted_id})
    assert persisted["homes"] == [h]  # still exactly one entry


async def test_add_home_to_missing_user_returns_none(test_db):
    added = await users_repo.add_home_to_user(
        test_db, "507f1f77bcf86cd799439011", "507f1f77bcf86cd799439012"
    )

    assert added is None


async def test_add_home_invalid_ids_return_none(test_db):
    user = await test_db.users.insert_one(
        {"name": "Ana", "email": "a@x.com", "password_hash": "h", "homes": []}
    )
    assert (
        await users_repo.add_home_to_user(test_db, str(user.inserted_id), "bad")
        is None
    )
    assert (
        await users_repo.add_home_to_user(test_db, "bad", "507f1f77bcf86cd799439012")
        is None
    )


async def test_remove_home_pulls_and_returns_true(test_db):
    h1, h2 = ObjectId(), ObjectId()
    user = await test_db.users.insert_one(
        {
            "name": "Ana",
            "email": "a@x.com",
            "password_hash": "h",
            "homes": [h1, h2],
        }
    )

    removed = await users_repo.remove_home_from_user(
        test_db, str(user.inserted_id), str(h1)
    )

    assert removed is True
    persisted = await test_db.users.find_one({"_id": user.inserted_id})
    assert persisted["homes"] == [h2]


async def test_remove_home_when_not_member_is_idempotent(test_db):
    user = await test_db.users.insert_one(
        {"name": "Ana", "email": "a@x.com", "password_hash": "h", "homes": []}
    )

    removed = await users_repo.remove_home_from_user(
        test_db, str(user.inserted_id), "507f1f77bcf86cd799439011"
    )

    assert removed is True  # user exists → success even though it was a no-op
    persisted = await test_db.users.find_one({"_id": user.inserted_id})
    assert persisted["homes"] == []


async def test_remove_home_missing_user_returns_none(test_db):
    removed = await users_repo.remove_home_from_user(
        test_db, "507f1f77bcf86cd799439011", "507f1f77bcf86cd799439012"
    )

    assert removed is None


async def test_remove_home_invalid_ids_return_none(test_db):
    user = await test_db.users.insert_one(
        {"name": "Ana", "email": "a@x.com", "password_hash": "h", "homes": []}
    )
    assert (
        await users_repo.remove_home_from_user(test_db, str(user.inserted_id), "bad")
        is None
    )
    assert (
        await users_repo.remove_home_from_user(test_db, "bad", "507f1f77bcf86cd799439011")
        is None
    )