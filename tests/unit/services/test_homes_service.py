import pytest
from fastapi import HTTPException

from app.services import homes as homes_service


# --- create / get / list / update / delete pass through to repo -------------


async def test_create_home_delegates_to_repo_with_model_dict(monkeypatch):
    captured = {}

    async def fake_create(db, data):
        captured["data"] = data
        return {"id": "h1", "name": data["name"]}

    monkeypatch.setattr(homes_service.homes_repo, "create_home", fake_create)

    from app.schemas.home import HomeCreate

    result = await homes_service.create_home(None, HomeCreate(name="Piso"))

    assert result == {"id": "h1", "name": "Piso"}
    assert captured["data"] == {"name": "Piso"}


async def test_get_home_raises_404_when_missing(monkeypatch):
    async def fake_get(db, home_id):
        return None

    monkeypatch.setattr(homes_service.homes_repo, "get_home", fake_get)

    with pytest.raises(HTTPException) as exc:
        await homes_service.get_home(None, "507f1f77bcf86cd799439011")

    assert exc.value.status_code == 404
    assert exc.value.detail == "Home not found"


async def test_update_home_drops_null_name_and_passes_clean_dict(monkeypatch):
    captured = {}

    async def fake_get(db, home_id):
        return {"id": home_id, "name": "Old"}

    async def fake_update(db, home_id, data):
        captured["data"] = data
        return {"id": home_id, "name": data.get("name", "Old")}

    monkeypatch.setattr(homes_service.homes_repo, "get_home", fake_get)
    monkeypatch.setattr(homes_service.homes_repo, "update_home", fake_update)

    from app.schemas.home import HomeUpdate

    result = await homes_service.update_home(
        None, "h1", HomeUpdate(name=None)
    )

    # null name is dropped → nothing to update → service returns current state
    # via get_home (no call to update_home).
    assert result == {"id": "h1", "name": "Old"}
    assert "data" not in captured  # update_home never called


async def test_update_home_passes_only_provided_fields(monkeypatch):
    captured = {}

    async def fake_update(db, home_id, data):
        captured["data"] = data
        return {"id": home_id, "name": data["name"]}

    async def fake_get(db, home_id):
        return None  # not used when there is something to update

    monkeypatch.setattr(homes_service.homes_repo, "get_home", fake_get, raising=False)
    monkeypatch.setattr(homes_service.homes_repo, "update_home", fake_update)

    from app.schemas.home import HomeUpdate

    await homes_service.update_home(None, "h1", HomeUpdate(name="New"))

    assert captured["data"] == {"name": "New"}


async def test_update_home_missing_raises_404(monkeypatch):
    async def fake_get(db, home_id):
        return None

    async def fake_update(db, home_id, data):
        return None

    monkeypatch.setattr(homes_service.homes_repo, "get_home", fake_get)
    monkeypatch.setattr(homes_service.homes_repo, "update_home", fake_update)

    from app.schemas.home import HomeUpdate

    with pytest.raises(HTTPException) as exc:
        await homes_service.update_home(None, "missing", HomeUpdate(name="X"))

    assert exc.value.status_code == 404


async def test_delete_home_raises_404_when_missing(monkeypatch):
    async def fake_delete(db, home_id):
        return False

    monkeypatch.setattr(homes_service.homes_repo, "delete_home", fake_delete)

    with pytest.raises(HTTPException) as exc:
        await homes_service.delete_home(None, "missing")

    assert exc.value.status_code == 404


# --- list_home_members ----------------------------------------------------


async def test_list_home_members_verifies_home_then_delegates(monkeypatch):
    get_calls = []

    async def fake_get_home(db, home_id):
        get_calls.append(home_id)
        return {"id": home_id, "name": "Compartido"}

    members_returned = [
        {"id": "u1", "name": "Ana", "email": "ana@x.com", "homes": ["h1"]},
    ]

    async def fake_find_users(db, home_id):
        assert home_id == "h1"
        return members_returned

    monkeypatch.setattr(homes_service.homes_repo, "get_home", fake_get_home)
    monkeypatch.setattr(homes_service.users_repo, "find_users_by_home", fake_find_users)

    result = await homes_service.list_home_members(None, "h1")

    assert result == members_returned
    assert get_calls == ["h1"]


async def test_list_home_members_missing_home_raises_404_before_user_query(monkeypatch):
    user_calls = []

    async def fake_get_home(db, home_id):
        return None

    async def fake_find_users(db, home_id):
        user_calls.append(home_id)
        return []

    monkeypatch.setattr(homes_service.homes_repo, "get_home", fake_get_home)
    monkeypatch.setattr(homes_service.users_repo, "find_users_by_home", fake_find_users)

    with pytest.raises(HTTPException) as exc:
        await homes_service.list_home_members(None, "missing")

    assert exc.value.status_code == 404
    assert user_calls == []  # the inverse query must never run


# --- add_member / remove_member -------------------------------------------


async def test_add_member_verifies_home_then_user_then_pushes(monkeypatch):
    calls = []

    async def fake_get_home(db, home_id):
        calls.append(("get_home", home_id))
        return {"id": home_id, "name": "H"}

    async def fake_get_user(db, user_id):
        calls.append(("get_user", user_id))
        return {"id": user_id, "name": "Ana", "homes": []}

    async def fake_add(db, user_id, home_id):
        calls.append(("add", user_id, home_id))
        return True

    monkeypatch.setattr(homes_service.homes_repo, "get_home", fake_get_home)
    monkeypatch.setattr(homes_service.users_repo, "get_user", fake_get_user)
    monkeypatch.setattr(homes_service.users_repo, "add_home_to_user", fake_add)

    added = await homes_service.add_member(None, "h1", "u1")

    assert added is True
    # Order matters: home checked first, then user existence, then $push.
    assert calls == [
        ("get_home", "h1"),
        ("get_user", "u1"),
        ("add", "u1", "h1"),
    ]


async def test_add_member_missing_home_raises_404_before_user_lookup(monkeypatch):
    user_calls = []

    async def fake_get_home(db, home_id):
        return None

    async def fake_get_user(db, user_id):
        user_calls.append(user_id)
        return {"id": user_id, "name": "x", "homes": []}

    async def fake_add(db, user_id, home_id):
        return True

    monkeypatch.setattr(homes_service.homes_repo, "get_home", fake_get_home)
    monkeypatch.setattr(homes_service.users_repo, "get_user", fake_get_user)
    monkeypatch.setattr(homes_service.users_repo, "add_home_to_user", fake_add)

    with pytest.raises(HTTPException) as exc:
        await homes_service.add_member(None, "missing", "u1")

    assert exc.value.status_code == 404
    assert exc.value.detail == "Home not found"
    assert user_calls == []


async def test_add_member_missing_user_raises_404(monkeypatch):
    async def fake_get_home(db, home_id):
        return {"id": home_id, "name": "H"}

    async def fake_get_user(db, user_id):
        return None

    async def fake_add(db, user_id, home_id):
        return True

    monkeypatch.setattr(homes_service.homes_repo, "get_home", fake_get_home)
    monkeypatch.setattr(homes_service.users_repo, "get_user", fake_get_user)
    monkeypatch.setattr(homes_service.users_repo, "add_home_to_user", fake_add)

    with pytest.raises(HTTPException) as exc:
        await homes_service.add_member(None, "h1", "missing")

    assert exc.value.status_code == 404
    assert exc.value.detail == "User not found"


async def test_add_member_already_member_returns_false(monkeypatch):
    async def fake_get_home(db, home_id):
        return {"id": home_id}

    async def fake_get_user(db, user_id):
        return {"id": user_id}

    async def fake_add(db, user_id, home_id):
        return False  # already a member

    monkeypatch.setattr(homes_service.homes_repo, "get_home", fake_get_home)
    monkeypatch.setattr(homes_service.users_repo, "get_user", fake_get_user)
    monkeypatch.setattr(homes_service.users_repo, "add_home_to_user", fake_add)

    added = await homes_service.add_member(None, "h1", "u1")

    assert added is False


async def test_remove_member_verifies_home_then_user_then_pulls(monkeypatch):
    calls = []

    async def fake_get_home(db, home_id):
        calls.append(("get_home", home_id))
        return {"id": home_id}

    async def fake_get_user(db, user_id):
        calls.append(("get_user", user_id))
        return {"id": user_id}

    async def fake_remove(db, user_id, home_id):
        calls.append(("remove", user_id, home_id))
        return True

    monkeypatch.setattr(homes_service.homes_repo, "get_home", fake_get_home)
    monkeypatch.setattr(homes_service.users_repo, "get_user", fake_get_user)
    monkeypatch.setattr(homes_service.users_repo, "remove_home_from_user", fake_remove)

    await homes_service.remove_member(None, "h1", "u1")

    assert calls == [
        ("get_home", "h1"),
        ("get_user", "u1"),
        ("remove", "u1", "h1"),
    ]


async def test_remove_member_missing_home_raises_404(monkeypatch):
    async def fake_get_home(db, home_id):
        return None

    monkeypatch.setattr(homes_service.homes_repo, "get_home", fake_get_home)

    with pytest.raises(HTTPException) as exc:
        await homes_service.remove_member(None, "h1", "u1")

    assert exc.value.status_code == 404
    assert exc.value.detail == "Home not found"


async def test_remove_member_missing_user_raises_404(monkeypatch):
    async def fake_get_home(db, home_id):
        return {"id": home_id}

    async def fake_get_user(db, user_id):
        return None

    monkeypatch.setattr(homes_service.homes_repo, "get_home", fake_get_home)
    monkeypatch.setattr(homes_service.users_repo, "get_user", fake_get_user)

    with pytest.raises(HTTPException) as exc:
        await homes_service.remove_member(None, "h1", "u1")

    assert exc.value.status_code == 404
    assert exc.value.detail == "User not found"