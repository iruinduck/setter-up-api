import pytest
from bson import ObjectId
from fastapi import HTTPException

from app.services import expenses as expenses_service


# Real ObjectId strings: helper ``_is_member`` rejects anything that is not a
# valid ObjectId format, so tests must use canonical 24-hex-char ids.
HOME_MEMBER = "507f1f77bcf86cd799439011"
HOME_OTHER = "507f1f77bcf86cd799439022"
LIST_ID = "507f1f77bcf86cd799439033"
EXPENSE_ID = "507f1f77bcf86cd799439044"
USER_IN_HOME = "507f1f77bcf86cd799439055"
USER_OUTSIDE = "507f1f77bcf86cd799439066"
CAT_ID = "507f1f77bcf86cd799439077"


def _current_user(homes: list[str]) -> dict:
    """Build a fake ``current_user`` dict as produced by the auth dependency."""
    return {
        "id": "507f1f77bcf86cd799439099",
        "name": "Tester",
        "email": "t@example.com",
        "homes": homes,
    }


def _expense_response(**overrides) -> dict:
    """Mirror the dict shape produced by serialize_doc at the repo boundary."""
    doc = {
        "id": EXPENSE_ID,
        "description": "Supermercado",
        "total": 45.30,
        "date": "2026-07-19T00:00:00+00:00",
        "list_id": LIST_ID,
        "categories": [CAT_ID],
        "paid_by": USER_IN_HOME,
        "divided_by": [
            {"user_id": USER_IN_HOME, "total": 22.65},
        ],
    }
    doc.update(overrides)
    return doc


def _create_payload(**overrides) -> dict:
    """Build a JSON-shaped create payload mirroring ``ExpenseCreate``."""
    payload = {
        "description": "Supermercado",
        "total": 45.30,
        "paid_by": USER_IN_HOME,
        "categories": [CAT_ID],
        "divided_by": [{"user_id": USER_IN_HOME, "total": 22.65}],
    }
    payload.update(overrides)
    return payload


# --- membership helper ---------------------------------------------------


def test_is_member_returns_true_for_present_home_id():
    from app.services.expenses import _is_member

    user = _current_user([HOME_MEMBER, HOME_OTHER])

    assert _is_member(user, HOME_MEMBER)
    assert _is_member(user, HOME_OTHER)


def test_is_member_returns_false_for_missing_home_id():
    from app.services.expenses import _is_member

    user = _current_user([HOME_MEMBER])

    assert not _is_member(user, HOME_OTHER)


def test_is_member_returns_false_for_invalid_home_id():
    from app.services.expenses import _is_member

    user = _current_user([HOME_MEMBER])

    assert not _is_member(user, "not-an-objectid")


# --- create: list / membership gating ------------------------------------


async def test_create_expENSE_raises_404_when_list_missing(monkeypatch):
    """A non-existent list surfaces as 404 — keep the no-leak invariant from
    lists: missing list and foreign list both look the same to the caller.
    """
    async def fake_get_list(db, list_id):
        return None

    monkeypatch.setattr(expenses_service.lists_repo, "get_list", fake_get_list)

    from app.schemas.expense import ExpenseCreate

    with pytest.raises(HTTPException) as exc:
        await expenses_service.create_expense(
            None,
            LIST_ID,
            ExpenseCreate.model_validate(_create_payload()),
            _current_user([HOME_MEMBER]),
        )

    assert exc.value.status_code == 404
    assert exc.value.detail == "List not found"


async def test_create_expense_as_non_member_raises_404(monkeypatch):
    """No-leak invariant: a non-member must not learn the list exists."""
    async def fake_get_list(db, list_id):
        return {"id": list_id, "name": "L", "home_id": HOME_MEMBER}

    monkeypatch.setattr(expenses_service.lists_repo, "get_list", fake_get_list)

    from app.schemas.expense import ExpenseCreate

    with pytest.raises(HTTPException) as exc:
        await expenses_service.create_expense(
            None,
            LIST_ID,
            ExpenseCreate.model_validate(_create_payload()),
            _current_user([HOME_OTHER]),
        )

    assert exc.value.status_code == 404  # NOT 403
    assert exc.value.detail == "List not found"


# --- create: paid_by / categories / divided_by validation ----------------


async def test_create_expense_rejects_paid_by_not_in_home(monkeypatch):
    async def fake_get_list(db, list_id):
        return {"id": list_id, "name": "L", "home_id": HOME_MEMBER}

    async def fake_get_user(db, user_id):
        # Outside user exists but is not a member.
        return {"id": user_id, "homes": [HOME_OTHER]}

    monkeypatch.setattr(expenses_service.lists_repo, "get_list", fake_get_list)
    monkeypatch.setattr(expenses_service.users_repo, "get_user", fake_get_user)

    from app.schemas.expense import ExpenseCreate

    payload = _create_payload(paid_by=USER_OUTSIDE)
    with pytest.raises(HTTPException) as exc:
        await expenses_service.create_expense(
            None,
            LIST_ID,
            ExpenseCreate.model_validate(payload),
            _current_user([HOME_MEMBER]),
        )

    assert exc.value.status_code == 400
    assert "paid_by" in exc.value.detail


async def test_create_expense_rejects_paid_by_unknown_user(monkeypatch):
    async def fake_get_list(db, list_id):
        return {"id": list_id, "name": "L", "home_id": HOME_MEMBER}

    async def fake_get_user(db, user_id):
        return None

    monkeypatch.setattr(expenses_service.lists_repo, "get_list", fake_get_list)
    monkeypatch.setattr(expenses_service.users_repo, "get_user", fake_get_user)

    from app.schemas.expense import ExpenseCreate

    with pytest.raises(HTTPException) as exc:
        await expenses_service.create_expense(
            None,
            LIST_ID,
            ExpenseCreate.model_validate(_create_payload()),
            _current_user([HOME_MEMBER]),
        )

    assert exc.value.status_code == 400


async def test_create_expense_rejects_unknown_category(monkeypatch):
    async def fake_get_list(db, list_id):
        return {"id": list_id, "name": "L", "home_id": HOME_MEMBER}

    async def fake_get_user(db, user_id):
        return {"id": user_id, "homes": [HOME_MEMBER]}

    async def fake_get_category(db, category_id):
        return None  # category does not exist

    monkeypatch.setattr(expenses_service.lists_repo, "get_list", fake_get_list)
    monkeypatch.setattr(expenses_service.users_repo, "get_user", fake_get_user)
    monkeypatch.setattr(
        expenses_service.categories_repo, "get_category", fake_get_category
    )

    from app.schemas.expense import ExpenseCreate

    with pytest.raises(HTTPException) as exc:
        await expenses_service.create_expense(
            None,
            LIST_ID,
            ExpenseCreate.model_validate(_create_payload()),
            _current_user([HOME_MEMBER]),
        )

    assert exc.value.status_code == 400
    assert "categor" in exc.value.detail.lower()


async def test_create_expense_rejects_divided_by_user_not_in_home(monkeypatch):
    async def fake_get_list(db, list_id):
        return {"id": list_id, "name": "L", "home_id": HOME_MEMBER}

    async def fake_get_user(db, user_id):
        # paid_by is a member; the divided_by user is not.
        if user_id == USER_IN_HOME:
            return {"id": user_id, "homes": [HOME_MEMBER]}
        return {"id": user_id, "homes": [HOME_OTHER]}

    async def fake_get_category(db, category_id):
        return {"id": category_id, "name": "Comida"}

    monkeypatch.setattr(expenses_service.lists_repo, "get_list", fake_get_list)
    monkeypatch.setattr(expenses_service.users_repo, "get_user", fake_get_user)
    monkeypatch.setattr(
        expenses_service.categories_repo, "get_category", fake_get_category
    )

    from app.schemas.expense import ExpenseCreate

    payload = _create_payload(
        divided_by=[{"user_id": USER_OUTSIDE, "total": 22.65}],
    )
    with pytest.raises(HTTPException) as exc:
        await expenses_service.create_expense(
            None,
            LIST_ID,
            ExpenseCreate.model_validate(payload),
            _current_user([HOME_MEMBER]),
        )

    assert exc.value.status_code == 400
    assert "divided_by" in exc.value.detail


async def test_create_expense_rejects_duplicate_divided_by_user(monkeypatch):
    async def fake_get_list(db, list_id):
        return {"id": list_id, "name": "L", "home_id": HOME_MEMBER}

    async def fake_get_user(db, user_id):
        return {"id": user_id, "homes": [HOME_MEMBER]}

    async def fake_get_category(db, category_id):
        return {"id": category_id, "name": "Comida"}

    monkeypatch.setattr(expenses_service.lists_repo, "get_list", fake_get_list)
    monkeypatch.setattr(expenses_service.users_repo, "get_user", fake_get_user)
    monkeypatch.setattr(
        expenses_service.categories_repo, "get_category", fake_get_category
    )

    from app.schemas.expense import ExpenseCreate

    payload = _create_payload(
        divided_by=[
            {"user_id": USER_IN_HOME, "total": 11.0},
            {"user_id": USER_IN_HOME, "total": 11.0},
        ],
    )
    with pytest.raises(HTTPException) as exc:
        await expenses_service.create_expense(
            None,
            LIST_ID,
            ExpenseCreate.model_validate(payload),
            _current_user([HOME_MEMBER]),
        )

    assert exc.value.status_code == 400
    assert "unique" in exc.value.detail


async def test_create_expense_defaults_date_to_today(monkeypatch):
    from datetime import date

    async def fake_get_list(db, list_id):
        return {"id": list_id, "name": "L", "home_id": HOME_MEMBER}

    async def fake_get_user(db, user_id):
        return {"id": user_id, "homes": [HOME_MEMBER]}

    async def fake_get_category(db, category_id):
        return {"id": category_id, "name": "Comida"}

    captured = {}

    async def fake_create(db, data):
        captured["data"] = data
        return _expense_response(date=data["date"].isoformat())

    monkeypatch.setattr(expenses_service.lists_repo, "get_list", fake_get_list)
    monkeypatch.setattr(expenses_service.users_repo, "get_user", fake_get_user)
    monkeypatch.setattr(
        expenses_service.categories_repo, "get_category", fake_get_category
    )
    monkeypatch.setattr(
        expenses_service.expenses_repo, "create_expense", fake_create
    )

    from app.schemas.expense import ExpenseCreate

    payload = _create_payload()
    payload.pop("date", None)
    await expenses_service.create_expense(
        None,
        LIST_ID,
        ExpenseCreate.model_validate(payload),
        _current_user([HOME_MEMBER]),
    )

    assert captured["data"]["date"].date() == date.today()


async def test_create_expense_passes_objectids_to_repo(monkeypatch):
    """The repo document must keep ``ObjectId`` for reference fields so the
    ``expenses.list_id``/``paid_by``/``categories``/``divided_by.user_id``
    indexes match the documents on read. The service is the conversion point
    — never let strings leak down to the DB layer.
    """
    async def fake_get_list(db, list_id):
        return {"id": list_id, "name": "L", "home_id": HOME_MEMBER}

    async def fake_get_user(db, user_id):
        return {"id": user_id, "homes": [HOME_MEMBER]}

    async def fake_get_category(db, category_id):
        return {"id": category_id, "name": "Comida"}

    captured = {}

    async def fake_create(db, data):
        captured["data"] = data
        return _expense_response()

    monkeypatch.setattr(expenses_service.lists_repo, "get_list", fake_get_list)
    monkeypatch.setattr(expenses_service.users_repo, "get_user", fake_get_user)
    monkeypatch.setattr(
        expenses_service.categories_repo, "get_category", fake_get_category
    )
    monkeypatch.setattr(
        expenses_service.expenses_repo, "create_expense", fake_create
    )

    from app.schemas.expense import ExpenseCreate

    payload = _create_payload(date="2026-07-19")
    await expenses_service.create_expense(
        None,
        LIST_ID,
        ExpenseCreate.model_validate(payload),
        _current_user([HOME_MEMBER]),
    )

    data = captured["data"]
    assert isinstance(data["list_id"], ObjectId)
    assert isinstance(data["paid_by"], ObjectId)
    assert all(isinstance(c, ObjectId) for c in data["categories"])
    assert isinstance(data["divided_by"][0]["user_id"], ObjectId)
    # The date becomes a UTC datetime for storage, not a naive date.
    assert data["date"].tzinfo is not None


# --- list by list ---------------------------------------------------------


async def test_list_expenses_by_list_enforces_membership(monkeypatch):
    async def fake_get_list(db, list_id):
        return {"id": list_id, "name": "L", "home_id": HOME_MEMBER}

    monkeypatch.setattr(expenses_service.lists_repo, "get_list", fake_get_list)

    with pytest.raises(HTTPException) as exc:
        await expenses_service.list_expenses_by_list(
            None, LIST_ID, _current_user([HOME_OTHER])
        )

    assert exc.value.status_code == 404


async def test_list_expenses_by_list_missing_returns_404(monkeypatch):
    async def fake_get_list(db, list_id):
        return None

    monkeypatch.setattr(expenses_service.lists_repo, "get_list", fake_get_list)

    with pytest.raises(HTTPException) as exc:
        await expenses_service.list_expenses_by_list(
            None, LIST_ID, _current_user([HOME_MEMBER])
        )

    assert exc.value.status_code == 404


async def test_list_expenses_by_list_delegates_when_member(monkeypatch):
    async def fake_get_list(db, list_id):
        return {"id": list_id, "name": "L", "home_id": HOME_MEMBER}

    called_with = {}

    async def fake_list_by_list(db, list_id):
        called_with["list_id"] = list_id
        return [_expense_response()]

    monkeypatch.setattr(expenses_service.lists_repo, "get_list", fake_get_list)
    monkeypatch.setattr(
        expenses_service.expenses_repo,
        "list_expenses_by_list",
        fake_list_by_list,
    )

    result = await expenses_service.list_expenses_by_list(
        None, LIST_ID, _current_user([HOME_MEMBER])
    )

    assert called_with["list_id"] == LIST_ID
    assert result == [_expense_response()]


# --- get / update / delete ------------------------------------------------


async def test_get_expense_missing_returns_404(monkeypatch):
    async def fake_get_expense(db, expense_id):
        return None

    monkeypatch.setattr(
        expenses_service.expenses_repo, "get_expense", fake_get_expense
    )

    with pytest.raises(HTTPException) as exc:
        await expenses_service.get_expense(None, "missing", _current_user([]))

    assert exc.value.status_code == 404
    assert exc.value.detail == "Expense not found"


async def test_get_expense_as_non_member_returns_404_not_403(monkeypatch):
    """No-leak invariant: a non-member must not learn the expense exists."""
    async def fake_get_expense(db, expense_id):
        return _expense_response()

    async def fake_get_list(db, list_id):
        # The list "exists" for the service's re-validation, but the user is
        # not on its home — the service should still 404 to avoid leaking.
        return {"id": list_id, "name": "L", "home_id": HOME_MEMBER}

    monkeypatch.setattr(
        expenses_service.expenses_repo, "get_expense", fake_get_expense
    )
    monkeypatch.setattr(expenses_service.lists_repo, "get_list", fake_get_list)

    with pytest.raises(HTTPException) as exc:
        await expenses_service.get_expense(
            None, EXPENSE_ID, _current_user([HOME_OTHER])
        )

    assert exc.value.status_code == 404  # NOT 403
    assert exc.value.detail == "List not found"


async def test_get_expense_returns_doc_when_member(monkeypatch):
    async def fake_get_expense(db, expense_id):
        return _expense_response()

    async def fake_get_list(db, list_id):
        return {"id": list_id, "name": "L", "home_id": HOME_MEMBER}

    monkeypatch.setattr(
        expenses_service.expenses_repo, "get_expense", fake_get_expense
    )
    monkeypatch.setattr(expenses_service.lists_repo, "get_list", fake_get_list)

    result = await expenses_service.get_expense(
        None, EXPENSE_ID, _current_user([HOME_MEMBER])
    )

    assert result["id"] == EXPENSE_ID


async def test_update_expense_loads_then_drops_nulls_and_delegates(monkeypatch):
    captured = {}

    async def fake_get_expense(db, expense_id):
        return _expense_response()

    async def fake_get_list(db, list_id):
        return {"id": list_id, "name": "L", "home_id": HOME_MEMBER}

    async def fake_update(db, expense_id, data):
        captured["data"] = data
        return _expense_response(description=data.get("description", "Old"))

    monkeypatch.setattr(
        expenses_service.expenses_repo, "get_expense", fake_get_expense
    )
    monkeypatch.setattr(expenses_service.lists_repo, "get_list", fake_get_list)
    monkeypatch.setattr(
        expenses_service.expenses_repo, "update_expense", fake_update
    )

    from app.schemas.expense import ExpenseUpdate

    await expenses_service.update_expense(
        None,
        EXPENSE_ID,
        ExpenseUpdate(description="New"),
        _current_user([HOME_MEMBER]),
    )

    assert captured["data"] == {"description": "New"}


async def test_update_expense_no_fields_returns_current_doc(monkeypatch):
    update_calls = []

    async def fake_get_expense(db, expense_id):
        return _expense_response(description="Keep")

    async def fake_get_list(db, list_id):
        return {"id": list_id, "name": "L", "home_id": HOME_MEMBER}

    async def fake_update(db, expense_id, data):
        update_calls.append(data)
        return _expense_response()

    monkeypatch.setattr(
        expenses_service.expenses_repo, "get_expense", fake_get_expense
    )
    monkeypatch.setattr(expenses_service.lists_repo, "get_list", fake_get_list)
    monkeypatch.setattr(
        expenses_service.expenses_repo, "update_expense", fake_update
    )

    from app.schemas.expense import ExpenseUpdate

    result = await expenses_service.update_expense(
        None,
        EXPENSE_ID,
        ExpenseUpdate(description=None, total=None),
        _current_user([HOME_MEMBER]),
    )

    assert result["description"] == "Keep"
    assert update_calls == []


async def test_update_expense_paid_by_revalidated_against_home(monkeypatch):
    async def fake_get_expense(db, expense_id):
        return _expense_response()

    async def fake_get_list(db, list_id):
        return {"id": list_id, "name": "L", "home_id": HOME_MEMBER}

    async def fake_get_user(db, user_id):
        return {"id": user_id, "homes": [HOME_OTHER]}

    monkeypatch.setattr(
        expenses_service.expenses_repo, "get_expense", fake_get_expense
    )
    monkeypatch.setattr(expenses_service.lists_repo, "get_list", fake_get_list)
    monkeypatch.setattr(expenses_service.users_repo, "get_user", fake_get_user)

    from app.schemas.expense import ExpenseUpdate

    with pytest.raises(HTTPException) as exc:
        await expenses_service.update_expense(
            None,
            EXPENSE_ID,
            ExpenseUpdate(paid_by=USER_OUTSIDE),
            _current_user([HOME_MEMBER]),
        )

    assert exc.value.status_code == 400


async def test_update_expense_categories_revalidated_against_db(monkeypatch):
    async def fake_get_expense(db, expense_id):
        return _expense_response()

    async def fake_get_list(db, list_id):
        return {"id": list_id, "name": "L", "home_id": HOME_MEMBER}

    async def fake_get_category(db, category_id):
        return None

    monkeypatch.setattr(
        expenses_service.expenses_repo, "get_expense", fake_get_expense
    )
    monkeypatch.setattr(expenses_service.lists_repo, "get_list", fake_get_list)
    monkeypatch.setattr(
        expenses_service.categories_repo, "get_category", fake_get_category
    )

    new_cat = str(ObjectId())
    from app.schemas.expense import ExpenseUpdate

    with pytest.raises(HTTPException) as exc:
        await expenses_service.update_expense(
            None,
            EXPENSE_ID,
            ExpenseUpdate(categories=[new_cat]),
            _current_user([HOME_MEMBER]),
        )

    assert exc.value.status_code == 400


async def test_update_expense_divided_by_revalidated_against_home(monkeypatch):
    async def fake_get_expense(db, expense_id):
        return _expense_response()

    async def fake_get_list(db, list_id):
        return {"id": list_id, "name": "L", "home_id": HOME_MEMBER}

    async def fake_get_user(db, user_id):
        return {"id": user_id, "homes": [HOME_OTHER]}

    monkeypatch.setattr(
        expenses_service.expenses_repo, "get_expense", fake_get_expense
    )
    monkeypatch.setattr(expenses_service.lists_repo, "get_list", fake_get_list)
    monkeypatch.setattr(expenses_service.users_repo, "get_user", fake_get_user)

    from app.schemas.expense import ExpenseUpdate

    with pytest.raises(HTTPException) as exc:
        await expenses_service.update_expense(
            None,
            EXPENSE_ID,
            ExpenseUpdate(divided_by=[{"user_id": USER_OUTSIDE, "total": 11.0}]),
            _current_user([HOME_MEMBER]),
        )

    assert exc.value.status_code == 400


async def test_update_expense_as_non_member_returns_404(monkeypatch):
    async def fake_get_expense(db, expense_id):
        return _expense_response()

    async def fake_get_list(db, list_id):
        return {"id": list_id, "name": "L", "home_id": HOME_MEMBER}

    monkeypatch.setattr(
        expenses_service.expenses_repo, "get_expense", fake_get_expense
    )
    monkeypatch.setattr(expenses_service.lists_repo, "get_list", fake_get_list)

    from app.schemas.expense import ExpenseUpdate

    with pytest.raises(HTTPException) as exc:
        await expenses_service.update_expense(
            None,
            EXPENSE_ID,
            ExpenseUpdate(description="X"),
            _current_user([HOME_OTHER]),
        )

    assert exc.value.status_code == 404


async def test_update_expense_missing_returns_404(monkeypatch):
    async def fake_get_expense(db, expense_id):
        return None

    monkeypatch.setattr(
        expenses_service.expenses_repo, "get_expense", fake_get_expense
    )

    from app.schemas.expense import ExpenseUpdate

    with pytest.raises(HTTPException) as exc:
        await expenses_service.update_expense(
            None,
            "missing",
            ExpenseUpdate(description="X"),
            _current_user([]),
        )

    assert exc.value.status_code == 404


async def test_update_expense_repo_returns_none_is_404(monkeypatch):
    """Race guard: if the expense vanishes between load and update, surface
    404 instead of silently succeeding.
    """
    async def fake_get_expense(db, expense_id):
        return _expense_response()

    async def fake_get_list(db, list_id):
        return {"id": list_id, "name": "L", "home_id": HOME_MEMBER}

    async def fake_update(db, expense_id, data):
        return None

    monkeypatch.setattr(
        expenses_service.expenses_repo, "get_expense", fake_get_expense
    )
    monkeypatch.setattr(expenses_service.lists_repo, "get_list", fake_get_list)
    monkeypatch.setattr(
        expenses_service.expenses_repo, "update_expense", fake_update
    )

    from app.schemas.expense import ExpenseUpdate

    with pytest.raises(HTTPException) as exc:
        await expenses_service.update_expense(
            None,
            EXPENSE_ID,
            ExpenseUpdate(description="X"),
            _current_user([HOME_MEMBER]),
        )

    assert exc.value.status_code == 404


async def test_delete_expense_as_member_succeeds(monkeypatch):
    async def fake_get_expense(db, expense_id):
        return _expense_response()

    async def fake_get_list(db, list_id):
        return {"id": list_id, "name": "L", "home_id": HOME_MEMBER}

    async def fake_delete(db, expense_id):
        return True

    monkeypatch.setattr(
        expenses_service.expenses_repo, "get_expense", fake_get_expense
    )
    monkeypatch.setattr(expenses_service.lists_repo, "get_list", fake_get_list)
    monkeypatch.setattr(
        expenses_service.expenses_repo, "delete_expense", fake_delete
    )

    await expenses_service.delete_expense(
        None, EXPENSE_ID, _current_user([HOME_MEMBER])
    )


async def test_delete_expense_as_non_member_raises_404(monkeypatch):
    async def fake_get_expense(db, expense_id):
        return _expense_response()

    async def fake_get_list(db, list_id):
        return {"id": list_id, "name": "L", "home_id": HOME_MEMBER}

    monkeypatch.setattr(
        expenses_service.expenses_repo, "get_expense", fake_get_expense
    )
    monkeypatch.setattr(expenses_service.lists_repo, "get_list", fake_get_list)

    with pytest.raises(HTTPException) as exc:
        await expenses_service.delete_expense(
            None, EXPENSE_ID, _current_user([HOME_OTHER])
        )

    assert exc.value.status_code == 404


async def test_delete_expense_missing_raises_404(monkeypatch):
    async def fake_get_expense(db, expense_id):
        return None

    monkeypatch.setattr(
        expenses_service.expenses_repo, "get_expense", fake_get_expense
    )

    with pytest.raises(HTTPException) as exc:
        await expenses_service.delete_expense(
            None, "missing", _current_user([])
        )

    assert exc.value.status_code == 404


async def test_delete_expense_repo_false_after_member_check_is_404(monkeypatch):
    async def fake_get_expense(db, expense_id):
        return _expense_response()

    async def fake_get_list(db, list_id):
        return {"id": list_id, "name": "L", "home_id": HOME_MEMBER}

    async def fake_delete(db, expense_id):
        return False

    monkeypatch.setattr(
        expenses_service.expenses_repo, "get_expense", fake_get_expense
    )
    monkeypatch.setattr(expenses_service.lists_repo, "get_list", fake_get_list)
    monkeypatch.setattr(
        expenses_service.expenses_repo, "delete_expense", fake_delete
    )

    with pytest.raises(HTTPException) as exc:
        await expenses_service.delete_expense(
            None, EXPENSE_ID, _current_user([HOME_MEMBER])
        )

    assert exc.value.status_code == 404