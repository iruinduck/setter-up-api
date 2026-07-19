import pytest
from fastapi import HTTPException

from app.services import lists as lists_service


# Real ObjectId strings: ``_is_member`` rejects anything that is not a valid
# ObjectId format, so tests must use canonical 24-hex-char ids — not "h1".
HOME_MEMBER = "507f1f77bcf86cd799439011"
HOME_OTHER = "507f1f77bcf86cd799439022"
LIST_ID = "507f1f77bcf86cd799439033"


def _current_user(homes: list[str]) -> dict:
    """Build a fake ``current_user`` dict as produced by the auth dependency."""
    return {
        "id": "507f1f77bcf86cd799439099",
        "name": "Tester",
        "email": "t@example.com",
        "homes": homes,
    }


# --- membership helper ----------------------------------------------------


def test_is_member_returns_true_for_present_home_id():
    from app.services.lists import _is_member

    user = _current_user([HOME_MEMBER, HOME_OTHER])

    assert _is_member(user, HOME_MEMBER)
    assert _is_member(user, HOME_OTHER)


def test_is_member_returns_false_for_missing_home_id():
    from app.services.lists import _is_member

    user = _current_user([HOME_MEMBER])

    assert not _is_member(user, HOME_OTHER)


def test_is_member_returns_false_for_invalid_home_id():
    from app.services.lists import _is_member

    user = _current_user([HOME_MEMBER])

    assert not _is_member(user, "not-an-objectid")


def test_is_member_returns_false_when_user_has_no_homes():
    from app.services.lists import _is_member

    user = _current_user([])

    assert not _is_member(user, HOME_MEMBER)


# --- create ---------------------------------------------------------------


async def test_create_list_raises_404_when_home_missing(monkeypatch):
    async def fake_get_home(db, home_id):
        return None

    monkeypatch.setattr(lists_service.homes_repo, "get_home", fake_get_home)

    from app.schemas.list import ListCreate

    with pytest.raises(HTTPException) as exc:
        await lists_service.create_list(
            None, "missing", ListCreate(name="L"), _current_user([HOME_MEMBER])
        )

    assert exc.value.status_code == 404
    assert exc.value.detail == "Home not found"


async def test_create_list_raises_403_when_not_a_member(monkeypatch):
    async def fake_get_home(db, home_id):
        return {"id": home_id, "name": "H"}

    monkeypatch.setattr(lists_service.homes_repo, "get_home", fake_get_home)

    from app.schemas.list import ListCreate

    with pytest.raises(HTTPException) as exc:
        await lists_service.create_list(
            None, HOME_MEMBER, ListCreate(name="L"), _current_user([HOME_OTHER])
        )

    assert exc.value.status_code == 403


async def test_create_list_stores_home_id_as_objectid(monkeypatch):
    """The service must NOT pass a string home_id down to the repository; the
    ``lists.home_id`` field is an ``ObjectId`` per the data model. A string
    here would break index use and break symmetry on read.
    """
    captured = {}

    async def fake_get_home(db, home_id):
        return {"id": home_id, "name": "H"}

    async def fake_create_list(db, data):
        captured["data"] = data
        return {
            "id": LIST_ID,
            "name": data["name"],
            "home_id": str(data["home_id"]),
        }

    monkeypatch.setattr(lists_service.homes_repo, "get_home", fake_get_home)
    monkeypatch.setattr(lists_service.lists_repo, "create_list", fake_create_list)

    from bson import ObjectId
    from app.schemas.list import ListCreate

    result = await lists_service.create_list(
        None, HOME_MEMBER, ListCreate(name="Compra"), _current_user([HOME_MEMBER])
    )

    assert isinstance(captured["data"]["home_id"], ObjectId)
    assert captured["data"]["name"] == "Compra"
    assert result["home_id"] == HOME_MEMBER


# --- list by home ---------------------------------------------------------


async def test_list_lists_by_home_enforces_membership(monkeypatch):
    async def fake_get_home(db, home_id):
        return {"id": home_id, "name": "H"}

    monkeypatch.setattr(lists_service.homes_repo, "get_home", fake_get_home)

    with pytest.raises(HTTPException) as exc:
        await lists_service.list_lists_by_home(
            None, HOME_MEMBER, _current_user([HOME_OTHER])
        )

    assert exc.value.status_code == 403


async def test_list_lists_by_home_missing_is_404(monkeypatch):
    async def fake_get_home(db, home_id):
        return None

    monkeypatch.setattr(lists_service.homes_repo, "get_home", fake_get_home)

    with pytest.raises(HTTPException) as exc:
        await lists_service.list_lists_by_home(
            None, HOME_MEMBER, _current_user([HOME_MEMBER])
        )

    assert exc.value.status_code == 404


async def test_list_lists_by_home_delegates_when_member(monkeypatch):
    async def fake_get_home(db, home_id):
        return {"id": home_id}

    called_with = {}

    async def fake_list_by_home(db, home_id):
        called_with["home_id"] = home_id
        return [{"id": LIST_ID, "name": "L", "home_id": home_id}]

    monkeypatch.setattr(lists_service.homes_repo, "get_home", fake_get_home)
    monkeypatch.setattr(lists_service.lists_repo, "list_lists_by_home", fake_list_by_home)

    result = await lists_service.list_lists_by_home(
        None, HOME_MEMBER, _current_user([HOME_MEMBER])
    )

    assert called_with["home_id"] == HOME_MEMBER
    assert result == [{"id": LIST_ID, "name": "L", "home_id": HOME_MEMBER}]


# --- get / update / delete ------------------------------------------------


async def test_get_list_missing_returns_404(monkeypatch):
    async def fake_get_list(db, list_id):
        return None

    monkeypatch.setattr(lists_service.lists_repo, "get_list", fake_get_list)

    with pytest.raises(HTTPException) as exc:
        await lists_service.get_list(None, "missing", _current_user([]))

    assert exc.value.status_code == 404
    assert exc.value.detail == "List not found"


async def test_get_list_as_non_member_returns_404_not_403(monkeypatch):
    """No-leak invariant: a non-member asking for a list by id gets 404, not
    403, so the list's existence is not disclosed across household boundaries.
    """
    async def fake_get_list(db, list_id):
        return {"id": list_id, "name": "Secret", "home_id": HOME_MEMBER}

    monkeypatch.setattr(lists_service.lists_repo, "get_list", fake_get_list)

    with pytest.raises(HTTPException) as exc:
        await lists_service.get_list(
            None, LIST_ID, _current_user([HOME_OTHER])  # not in the list's home
        )

    assert exc.value.status_code == 404  # NOT 403
    assert exc.value.detail == "List not found"


async def test_get_list_returns_doc_when_member(monkeypatch):
    async def fake_get_list(db, list_id):
        return {"id": list_id, "name": "L", "home_id": HOME_MEMBER}

    monkeypatch.setattr(lists_service.lists_repo, "get_list", fake_get_list)

    result = await lists_service.get_list(None, LIST_ID, _current_user([HOME_MEMBER]))

    assert result == {"id": LIST_ID, "name": "L", "home_id": HOME_MEMBER}


async def test_update_list_loads_then_drops_nulls_and_delegates(monkeypatch):
    captured = {}

    async def fake_get_list(db, list_id):
        return {"id": list_id, "name": "Old", "home_id": HOME_MEMBER}

    async def fake_update(db, list_id, data):
        captured["data"] = data
        return {"id": list_id, "name": data.get("name", "Old"), "home_id": HOME_MEMBER}

    monkeypatch.setattr(lists_service.lists_repo, "get_list", fake_get_list)
    monkeypatch.setattr(lists_service.lists_repo, "update_list", fake_update)

    from app.schemas.list import ListUpdate

    await lists_service.update_list(
        None, LIST_ID, ListUpdate(name="New"), _current_user([HOME_MEMBER])
    )

    assert captured["data"] == {"name": "New"}


async def test_update_list_with_no_fields_returns_current_state(monkeypatch):
    update_calls = []

    async def fake_get_list(db, list_id):
        return {"id": list_id, "name": "Keep", "home_id": HOME_MEMBER}

    async def fake_get_list_again(db, list_id):
        # The service calls get_list a second time when there's nothing to
        # update — return the same doc.
        return {"id": list_id, "name": "Keep", "home_id": HOME_MEMBER}

    async def fake_update(db, list_id, data):
        update_calls.append(data)
        return {"id": list_id, "name": "Keep", "home_id": HOME_MEMBER}

    # The service calls get_list twice when the update is a no-op: once for the
    # membership check, once for the "return current state" branch. We route
    # both through the same fake by patching the function once.
    async def fake_get_list_unified(db, list_id):
        return {"id": list_id, "name": "Keep", "home_id": HOME_MEMBER}

    monkeypatch.setattr(lists_service.lists_repo, "get_list", fake_get_list_unified)
    monkeypatch.setattr(lists_service.lists_repo, "update_list", fake_update)

    from app.schemas.list import ListUpdate

    result = await lists_service.update_list(
        None, LIST_ID, ListUpdate(name=None), _current_user([HOME_MEMBER])
    )

    # null dropped → empty update → service returns current doc, no repo call.
    assert result == {"id": LIST_ID, "name": "Keep", "home_id": HOME_MEMBER}
    assert update_calls == []


async def test_update_list_as_non_member_returns_404(monkeypatch):
    """Same no-leak invariant as get_list — non-member hits 404, not 403."""
    async def fake_get_list(db, list_id):
        return {"id": list_id, "name": "L", "home_id": HOME_MEMBER}

    monkeypatch.setattr(lists_service.lists_repo, "get_list", fake_get_list)

    from app.schemas.list import ListUpdate

    with pytest.raises(HTTPException) as exc:
        await lists_service.update_list(
            None, LIST_ID, ListUpdate(name="X"), _current_user([HOME_OTHER])
        )

    assert exc.value.status_code == 404


async def test_update_list_missing_returns_404(monkeypatch):
    async def fake_get_list(db, list_id):
        return None

    monkeypatch.setattr(lists_service.lists_repo, "get_list", fake_get_list)

    from app.schemas.list import ListUpdate

    with pytest.raises(HTTPException) as exc:
        await lists_service.update_list(
            None, "missing", ListUpdate(name="X"), _current_user([])
        )

    assert exc.value.status_code == 404


async def test_delete_list_as_member_succeeds(monkeypatch):
    async def fake_get_list(db, list_id):
        return {"id": list_id, "name": "L", "home_id": HOME_MEMBER}

    async def fake_delete(db, list_id):
        return True

    monkeypatch.setattr(lists_service.lists_repo, "get_list", fake_get_list)
    monkeypatch.setattr(lists_service.lists_repo, "delete_list", fake_delete)

    await lists_service.delete_list(None, LIST_ID, _current_user([HOME_MEMBER]))


async def test_delete_list_as_non_member_raises_404(monkeypatch):
    async def fake_get_list(db, list_id):
        return {"id": list_id, "name": "L", "home_id": HOME_MEMBER}

    monkeypatch.setattr(lists_service.lists_repo, "get_list", fake_get_list)

    with pytest.raises(HTTPException) as exc:
        await lists_service.delete_list(None, LIST_ID, _current_user([HOME_OTHER]))

    assert exc.value.status_code == 404


async def test_delete_list_missing_raises_404(monkeypatch):
    async def fake_get_list(db, list_id):
        return None

    monkeypatch.setattr(lists_service.lists_repo, "get_list", fake_get_list)

    with pytest.raises(HTTPException) as exc:
        await lists_service.delete_list(None, "missing", _current_user([]))

    assert exc.value.status_code == 404


async def test_delete_list_repo_returns_false_after_member_check_is_404(monkeypatch):
    """If the list vanished between the membership check and the actual delete
    (concurrent delete), the service must surface 404 rather than silently succeed.
    """
    async def fake_get_list(db, list_id):
        return {"id": list_id, "name": "L", "home_id": HOME_MEMBER}

    async def fake_delete(db, list_id):
        return False  # someone beat us to it

    monkeypatch.setattr(lists_service.lists_repo, "get_list", fake_get_list)
    monkeypatch.setattr(lists_service.lists_repo, "delete_list", fake_delete)

    with pytest.raises(HTTPException) as exc:
        await lists_service.delete_list(None, LIST_ID, _current_user([HOME_MEMBER]))

    assert exc.value.status_code == 404