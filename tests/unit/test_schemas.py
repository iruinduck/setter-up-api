import pytest
from bson import ObjectId
from pydantic import ValidationError

from app.schemas.category import CategoryCreate, CategoryResponse, CategoryUpdate
from app.schemas.common import PyObjectId
from app.schemas.expense import (
    DividerEntry,
    ExpenseCreate,
    ExpenseResponse,
    ExpenseUpdate,
)
from app.schemas.home import HomeCreate, HomeResponse, HomeUpdate
from app.schemas.list import ListCreate, ListResponse, ListUpdate
from app.schemas.user import UserCreate, UserUpdate


# --- PyObjectId -----------------------------------------------------------


def test_pyobjectid_accepts_str_and_returns_str():
    from typing import Annotated, get_type_hints
    from pydantic import BaseModel

    class M(BaseModel):
        id: PyObjectId

    oid = ObjectId()
    m = M(id=str(oid))

    assert m.id == str(oid)
    assert isinstance(m.id, str)


def test_pyobjectid_accepts_objectid_directly():
    from pydantic import BaseModel

    class M(BaseModel):
        id: PyObjectId

    oid = ObjectId()
    m = M(id=oid)

    assert m.id == str(oid)


@pytest.mark.parametrize("garbage", ["not-an-id", "", "abc", "507f1f"])
def test_pyobjectid_rejects_invalid_strings(garbage):
    from pydantic import BaseModel

    class M(BaseModel):
        id: PyObjectId

    with pytest.raises(ValidationError):
        M(id=garbage)


# --- homes ----------------------------------------------------------------


def test_home_create_requires_name():
    with pytest.raises(ValidationError):
        HomeCreate()


def test_home_create_rejects_empty_name():
    with pytest.raises(ValidationError):
        HomeCreate(name="")


def test_home_create_rejects_overlong_name():
    with pytest.raises(ValidationError):
        HomeCreate(name="x" * 101)


def test_home_update_accepts_explicit_none():
    # The schema must accept None — it's the service's job to drop it. If the
    # schema rejected None, PATCH-with-null would return 422 instead of being
    # treated as a no-op.
    upd = HomeUpdate(name=None)

    assert upd.name is None


def test_home_update_accepts_omission():
    upd = HomeUpdate()

    assert upd.name is None


def test_home_update_rejects_empty_name_when_provided():
    with pytest.raises(ValidationError):
        HomeUpdate(name="")


def test_home_response_keeps_id_and_name():
    oid = ObjectId()
    resp = HomeResponse(id=str(oid), name="Casa")

    assert resp.id == str(oid)
    assert resp.name == "Casa"


# --- lists ----------------------------------------------------------------


def test_list_create_requires_name():
    with pytest.raises(ValidationError):
        ListCreate()


def test_list_create_rejects_empty_name():
    with pytest.raises(ValidationError):
        ListCreate(name="")


def test_list_update_accepts_explicit_none():
    upd = ListUpdate(name=None)

    assert upd.name is None


def test_list_response_requires_id_and_home_id():
    with pytest.raises(ValidationError):
        ListResponse(id=str(ObjectId()))  # missing home_id


def test_list_response_round_trip():
    oid = ObjectId()
    home_oid = ObjectId()
    resp = ListResponse(id=str(oid), name="Compra", home_id=str(home_oid))

    assert resp.id == str(oid)
    assert resp.home_id == str(home_oid)
    assert resp.name == "Compra"


# --- users ----------------------------------------------------------------


def test_user_create_requires_all_fields():
    with pytest.raises(ValidationError):
        UserCreate(name="Ana", email="a@b.com")  # missing password
    with pytest.raises(ValidationError):
        UserCreate(email="a@b.com", password="supersecret")  # missing name


def test_user_create_rejects_short_password():
    with pytest.raises(ValidationError):
        UserCreate(name="Ana", email="a@b.com", password="short")


def test_user_create_rejects_invalid_email():
    with pytest.raises(ValidationError):
        UserCreate(name="Ana", email="not-an-email", password="supersecret")


def test_user_update_accepts_explicit_none_for_all():
    upd = UserUpdate(name=None, email=None, password=None)

    assert upd.name is None
    assert upd.email is None
    assert upd.password is None


def test_user_update_rejects_short_password_when_provided():
    with pytest.raises(ValidationError):
        UserUpdate(password="short")


def test_user_update_rejects_invalid_email_when_provided():
    with pytest.raises(ValidationError):
        UserUpdate(email="not-an-email")


def test_user_create_normalises_email_casing_via_emailstr():
    # EmailStr runs the value through email_validator, which lowercases the
    # domain. We document this here so callers know the canonical form is
    # already enforced at the schema boundary — the unique index works on
    # normalised emails.
    payload = UserCreate(name="Ana", email="Ana@Example.com", password="supersecret")

    assert payload.email == "Ana@example.com"


# --- categories -----------------------------------------------------------


def test_category_create_requires_name():
    with pytest.raises(ValidationError):
        CategoryCreate()


def test_category_create_rejects_empty_name():
    with pytest.raises(ValidationError):
        CategoryCreate(name="")


def test_category_create_rejects_overlong_name():
    # 51 chars exceeds the 50-char cap that keeps picker labels short.
    with pytest.raises(ValidationError):
        CategoryCreate(name="x" * 51)


def test_category_create_accepts_max_length_name():
    name = "x" * 50
    cat = CategoryCreate(name=name)

    assert cat.name == name


def test_category_update_accepts_explicit_none():
    # The schema must accept None — it's the service's job to drop it. If the
    # schema rejected None, PATCH-with-null would return 422 instead of a
    # treated-as-no-op 200.
    upd = CategoryUpdate(name=None)

    assert upd.name is None


def test_category_update_accepts_omission():
    upd = CategoryUpdate()

    assert upd.name is None


def test_category_update_rejects_empty_name_when_provided():
    with pytest.raises(ValidationError):
        CategoryUpdate(name="")


def test_category_update_rejects_overlong_name_when_provided():
    with pytest.raises(ValidationError):
        CategoryUpdate(name="x" * 51)


def test_category_response_round_trip():
    oid = ObjectId()
    resp = CategoryResponse(id=str(oid), name="Comida")

    assert resp.id == str(oid)
    assert resp.name == "Comida"


# --- expenses -------------------------------------------------------------


def _valid_expense_create_payload(**overrides) -> dict:
    payload = {
        "description": "Supermercado",
        "total": 45.30,
        "paid_by": str(ObjectId()),
        "categories": [str(ObjectId())],
        "divided_by": [
            {"user_id": str(ObjectId()), "total": 22.65},
            {"user_id": str(ObjectId()), "total": 22.65},
        ],
    }
    payload.update(overrides)
    return payload


def test_expense_create_round_trip():
    payload = _valid_expense_create_payload(date="2026-07-19")

    expense = ExpenseCreate.model_validate(payload)

    assert expense.description == "Supermercado"
    assert expense.total == 45.30
    assert str(expense.date) == "2026-07-19"
    assert ObjectId.is_valid(expense.paid_by)
    assert len(expense.divided_by) == 2
    assert all(isinstance(d.total, float) for d in expense.divided_by)


def test_expense_create_allows_missing_date():
    payload = _valid_expense_create_payload()
    payload.pop("date", None)

    expense = ExpenseCreate.model_validate(payload)

    assert expense.date is None


def test_expense_create_requires_description():
    payload = _valid_expense_create_payload()
    payload["description"] = ""

    with pytest.raises(ValidationError):
        ExpenseCreate.model_validate(payload)


def test_expense_create_rejects_non_positive_total():
    payload = _valid_expense_create_payload(total=0)

    with pytest.raises(ValidationError):
        ExpenseCreate.model_validate(payload)


def test_expense_create_rejects_negative_total():
    payload = _valid_expense_create_payload(total=-1)

    with pytest.raises(ValidationError):
        ExpenseCreate.model_validate(payload)


def test_expense_create_rejects_divider_with_non_positive_total():
    payload = _valid_expense_create_payload(
        divided_by=[{"user_id": str(ObjectId()), "total": 0}]
    )

    with pytest.raises(ValidationError):
        ExpenseCreate.model_validate(payload)


def test_expense_create_rejects_invalid_paid_by_objectid():
    payload = _valid_expense_create_payload(paid_by="not-an-id")

    with pytest.raises(ValidationError):
        ExpenseCreate.model_validate(payload)


def test_expense_create_rejects_invalid_divider_user_id():
    payload = _valid_expense_create_payload(
        divided_by=[{"user_id": "not-an-id", "total": 1}]
    )

    with pytest.raises(ValidationError):
        ExpenseCreate.model_validate(payload)


def test_expense_update_accepts_explicit_none_for_all():
    upd = ExpenseUpdate(
        description=None,
        total=None,
        date=None,
        categories=None,
        paid_by=None,
        divided_by=None,
    )

    assert upd.description is None
    assert upd.total is None
    assert upd.date is None
    assert upd.categories is None
    assert upd.paid_by is None
    assert upd.divided_by is None


def test_expense_update_rejects_non_positive_total_when_provided():
    with pytest.raises(ValidationError):
        ExpenseUpdate(total=0)


def test_expense_update_rejects_empty_description_when_provided():
    with pytest.raises(ValidationError):
        ExpenseUpdate(description="")


def test_expense_update_accepts_omission():
    upd = ExpenseUpdate()

    assert upd.description is None
    assert upd.total is None
    assert upd.date is None
    assert upd.categories is None
    assert upd.paid_by is None
    assert upd.divided_by is None


def test_expense_response_round_trip_from_serialize_dict():
    """The repo's serialize_doc flattens ``_id``/``ObjectId`` to ``str`` and
    converts ``datetime`` to ISO 8601, so the response model must accept that
    dict directly. This pins the API boundary against any raw ``ObjectId``
    leaking into the JSON response.
    """
    oid = ObjectId()
    list_oid = ObjectId()
    user_a = ObjectId()
    user_b = ObjectId()
    cat_oid = ObjectId()
    doc = {
        "id": str(oid),
        "description": "Supermercado",
        "total": 45.30,
        "date": "2026-07-19T00:00:00+00:00",
        "list_id": str(list_oid),
        "categories": [str(cat_oid)],
        "paid_by": str(user_a),
        "divided_by": [
            {"user_id": str(user_a), "total": 22.65},
            {"user_id": str(user_b), "total": 22.65},
        ],
    }

    resp = ExpenseResponse.model_validate(doc)

    assert resp.id == str(oid)
    assert resp.list_id == str(list_oid)
    assert resp.paid_by == str(user_a)
    assert resp.categories == [str(cat_oid)]
    assert [d.user_id for d in resp.divided_by] == [str(user_a), str(user_b)]


def test_divider_entry_total_must_be_positive():
    with pytest.raises(ValidationError):
        DividerEntry(user_id=str(ObjectId()), total=0)