import pytest
from fastapi import HTTPException
from pymongo.errors import DuplicateKeyError

from app.services import categories as categories_service


# --- create ---------------------------------------------------------------


async def test_create_category_delegates_with_name_dict(monkeypatch):
    captured = {}

    async def fake_create(db, data):
        captured["data"] = data
        return {"id": "c1", "name": data["name"]}

    monkeypatch.setattr(
        categories_service.categories_repo, "create_category", fake_create
    )

    from app.schemas.category import CategoryCreate

    result = await categories_service.create_category(
        None, CategoryCreate(name="Comida")
    )

    assert result == {"id": "c1", "name": "Comida"}
    assert captured["data"] == {"name": "Comida"}


async def test_create_category_duplicate_name_raises_409(monkeypatch):
    async def fake_create(db, data):
        raise DuplicateKeyError("dup")

    monkeypatch.setattr(
        categories_service.categories_repo, "create_category", fake_create
    )

    from app.schemas.category import CategoryCreate

    with pytest.raises(HTTPException) as exc:
        await categories_service.create_category(
            None, CategoryCreate(name="Comida")
        )

    assert exc.value.status_code == 409
    assert exc.value.detail == "Category name already exists"


# --- get / list / delete -------------------------------------------------


async def test_get_category_raises_404_when_missing(monkeypatch):
    async def fake_get(db, category_id):
        return None

    monkeypatch.setattr(
        categories_service.categories_repo, "get_category", fake_get
    )

    with pytest.raises(HTTPException) as exc:
        await categories_service.get_category(None, "missing")

    assert exc.value.status_code == 404
    assert exc.value.detail == "Category not found"


async def test_delete_category_raises_404_when_missing(monkeypatch):
    async def fake_delete(db, category_id):
        return False

    monkeypatch.setattr(
        categories_service.categories_repo, "delete_category", fake_delete
    )

    with pytest.raises(HTTPException) as exc:
        await categories_service.delete_category(None, "missing")

    assert exc.value.status_code == 404


# --- update ---------------------------------------------------------------


async def test_update_category_drops_nulls_and_passes_clean_dict(monkeypatch):
    captured = {}

    async def fake_get(db, category_id):
        return {"id": category_id, "name": "Old"}

    async def fake_get_by_name(db, name):
        return None  # name is available

    async def fake_update(db, category_id, data):
        captured["data"] = data
        return {"id": category_id, "name": data.get("name", "Old")}, False

    monkeypatch.setattr(
        categories_service.categories_repo, "get_category", fake_get
    )
    monkeypatch.setattr(
        categories_service.categories_repo,
        "get_category_by_name",
        fake_get_by_name,
    )
    monkeypatch.setattr(
        categories_service.categories_repo, "update_category", fake_update
    )

    from app.schemas.category import CategoryUpdate

    result = await categories_service.update_category(
        None, "c1", CategoryUpdate(name="New")
    )

    assert captured["data"] == {"name": "New"}
    assert result["name"] == "New"


async def test_update_category_with_none_returns_current_state(monkeypatch):
    """A PATCH with ``name: null`` is treated as a no-op: the null is dropped,
    the update dict is empty, and the service returns the current doc without
    touching the repository's update path. Mirrors homes/lists/users.
    """
    update_calls = []

    async def fake_get(db, category_id):
        return {"id": category_id, "name": "Keep"}

    async def fake_update(db, category_id, data):
        update_calls.append(data)
        return {"id": category_id, "name": "Keep"}, False

    monkeypatch.setattr(
        categories_service.categories_repo, "get_category", fake_get
    )
    monkeypatch.setattr(
        categories_service.categories_repo, "update_category", fake_update
    )

    from app.schemas.category import CategoryUpdate

    result = await categories_service.update_category(
        None, "c1", CategoryUpdate(name=None)
    )

    assert result == {"id": "c1", "name": "Keep"}
    assert update_calls == []


async def test_update_category_missing_raises_404(monkeypatch):
    async def fake_get(db, category_id):
        return None

    async def fake_update(db, category_id, data):
        return None, False

    monkeypatch.setattr(
        categories_service.categories_repo, "get_category", fake_get
    )
    monkeypatch.setattr(
        categories_service.categories_repo, "update_category", fake_update
    )

    from app.schemas.category import CategoryUpdate

    with pytest.raises(HTTPException) as exc:
        await categories_service.update_category(
            None, "missing", CategoryUpdate(name="X")
        )

    assert exc.value.status_code == 404


async def test_update_category_name_to_taken_raises_409_before_update(monkeypatch):
    """Pre-check catches the conflict before calling the repo update — no
    leak of a wasteful write, and a clean 409 for the common race-free case.
    """
    update_calls = []

    async def fake_get(db, category_id):
        return {"id": category_id, "name": "Comida"}

    async def fake_get_by_name(db, name):
        return {"id": "other", "name": name}  # already taken

    async def fake_update(db, category_id, data):
        update_calls.append(data)
        return {"id": category_id, "name": data["name"]}, False

    monkeypatch.setattr(
        categories_service.categories_repo, "get_category", fake_get
    )
    monkeypatch.setattr(
        categories_service.categories_repo,
        "get_category_by_name",
        fake_get_by_name,
    )
    monkeypatch.setattr(
        categories_service.categories_repo, "update_category", fake_update
    )

    from app.schemas.category import CategoryUpdate

    with pytest.raises(HTTPException) as exc:
        await categories_service.update_category(
            None, "c1", CategoryUpdate(name="Transporte")
        )

    assert exc.value.status_code == 409
    assert update_calls == []


async def test_update_category_name_unchanged_skips_precheck(monkeypatch):
    """Patching with the same name as the category already has must not 409
    on itself. The pre-check is skipped so the (no-op) update goes through.
    """
    by_name_calls = []

    async def fake_get(db, category_id):
        return {"id": category_id, "name": "Comida"}

    async def fake_get_by_name(db, name):
        by_name_calls.append(name)
        return None

    async def fake_update(db, category_id, data):
        return {"id": category_id, "name": data["name"]}, False

    monkeypatch.setattr(
        categories_service.categories_repo, "get_category", fake_get
    )
    monkeypatch.setattr(
        categories_service.categories_repo,
        "get_category_by_name",
        fake_get_by_name,
    )
    monkeypatch.setattr(
        categories_service.categories_repo, "update_category", fake_update
    )

    from app.schemas.category import CategoryUpdate

    await categories_service.update_category(
        None, "c1", CategoryUpdate(name="Comida")  # same as current
    )

    assert by_name_calls == []


async def test_update_category_repo_reports_conflict_raises_409(monkeypatch):
    """If the race catches the conflict at the repo layer (pre-check passed
    but a concurrent insert grabbed the name first), the service still 409s.
    """
    async def fake_get(db, category_id):
        return {"id": category_id, "name": "Comida"}

    async def fake_get_by_name(db, name):
        return None  # pre-check passes

    async def fake_update(db, category_id, data):
        # The repo then reports the conflict.
        return ({"id": category_id, "name": "Comida"}, True)

    monkeypatch.setattr(
        categories_service.categories_repo, "get_category", fake_get
    )
    monkeypatch.setattr(
        categories_service.categories_repo,
        "get_category_by_name",
        fake_get_by_name,
    )
    monkeypatch.setattr(
        categories_service.categories_repo, "update_category", fake_update
    )

    from app.schemas.category import CategoryUpdate

    with pytest.raises(HTTPException) as exc:
        await categories_service.update_category(
            None, "c1", CategoryUpdate(name="New")
        )

    assert exc.value.status_code == 409