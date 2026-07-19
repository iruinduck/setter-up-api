import pytest
from bson import ObjectId
from pymongo.errors import DuplicateKeyError

from app.repositories import categories as categories_repo


# --- create ---------------------------------------------------------------


async def test_create_category_returns_serialized_doc(test_db):
    cat = await categories_repo.create_category(test_db, {"name": "Comida"})

    assert cat["name"] == "Comida"
    assert ObjectId.is_valid(cat["id"])
    assert "_id" not in cat
    assert (
        await test_db.categories.count_documents(
            {"_id": ObjectId(cat["id"])}
        )
        == 1
    )


async def test_create_category_duplicate_name_raises_duplicate_key(test_db):
    # The unique name index is set up by ``ensure_indexes`` in the test_db
    # fixture — this test would silently pass without it, so the fixture
    # wiring is itself verified here.
    await categories_repo.create_category(test_db, {"name": "Comida"})

    with pytest.raises(DuplicateKeyError):
        await categories_repo.create_category(test_db, {"name": "Comida"})


# --- get ------------------------------------------------------------------


async def test_get_category_returns_serialized(test_db):
    inserted = await test_db.categories.insert_one({"name": "Comida"})
    cat = await categories_repo.get_category(test_db, str(inserted.inserted_id))

    assert cat == {"id": str(inserted.inserted_id), "name": "Comida"}


async def test_get_category_missing_returns_none(test_db):
    assert (
        await categories_repo.get_category(
            test_db, "507f1f77bcf86cd799439011"
        )
        is None
    )


@pytest.mark.parametrize("bad", ["not-an-id", "", "abc"])
async def test_get_category_invalid_id_returns_none(test_db, bad):
    assert await categories_repo.get_category(test_db, bad) is None


# --- get by name ----------------------------------------------------------


async def test_get_category_by_name_returns_serialized(test_db):
    await test_db.categories.insert_one({"name": "Transporte"})

    cat = await categories_repo.get_category_by_name(test_db, "Transporte")

    assert cat is not None
    assert cat["name"] == "Transporte"


async def test_get_category_by_name_missing_returns_none(test_db):
    assert (
        await categories_repo.get_category_by_name(test_db, "Ghost") is None
    )


# --- list -----------------------------------------------------------------


async def test_list_categories_returns_all_sorted_by_name(test_db):
    await test_db.categories.insert_many(
        [
            {"name": "Ocio"},
            {"name": "Comida"},
            {"name": "Transporte"},
        ]
    )

    cats = await categories_repo.list_categories(test_db)

    assert [c["name"] for c in cats] == ["Comida", "Ocio", "Transporte"]
    assert all("_id" not in c for c in cats)


async def test_list_categories_empty_returns_empty_list(test_db):
    assert await categories_repo.list_categories(test_db) == []


# --- update ---------------------------------------------------------------


async def test_update_category_applies_change_and_returns_no_conflict(test_db):
    inserted = await test_db.categories.insert_one({"name": "Old"})
    cat, conflict = await categories_repo.update_category(
        test_db, str(inserted.inserted_id), {"name": "New"}
    )

    assert cat["name"] == "New"
    assert conflict is False
    persisted = await test_db.categories.find_one({"_id": inserted.inserted_id})
    assert persisted["name"] == "New"


async def test_update_category_to_duplicate_name_signals_conflict(test_db):
    await test_db.categories.insert_one({"name": "Comida"})
    other = await test_db.categories.insert_one({"name": "Transporte"})

    cat, conflict = await categories_repo.update_category(
        test_db, str(other.inserted_id), {"name": "Comida"}
    )

    assert conflict is True
    # Doc was not modified.
    persisted = await test_db.categories.find_one({"_id": other.inserted_id})
    assert persisted["name"] == "Transporte"


async def test_update_category_missing_returns_none_no_conflict(test_db):
    cat, conflict = await categories_repo.update_category(
        test_db, "507f1f77bcf86cd799439011", {"name": "X"}
    )

    assert cat is None
    assert conflict is False


async def test_update_category_invalid_id_returns_none_no_conflict(test_db):
    cat, conflict = await categories_repo.update_category(
        test_db, "bad", {"name": "X"}
    )

    assert cat is None
    assert conflict is False


# --- delete ---------------------------------------------------------------


async def test_delete_category_existing_returns_true(test_db):
    inserted = await test_db.categories.insert_one({"name": "Bye"})

    assert (
        await categories_repo.delete_category(
            test_db, str(inserted.inserted_id)
        )
        is True
    )
    assert await test_db.categories.count_documents({}) == 0


async def test_delete_category_missing_returns_false(test_db):
    assert (
        await categories_repo.delete_category(
            test_db, "507f1f77bcf86cd799439011"
        )
        is False
    )


async def test_delete_category_invalid_id_returns_false(test_db):
    assert await categories_repo.delete_category(test_db, "bad") is False