from httpx import ASGITransport, AsyncClient

from app.main import create_app
from tests.conftest import auth_headers, make_member, register_and_login

LISTS_PREFIX = "/api/v1/lists"
HOMES_PREFIX = "/api/v1/homes"
CATEGORIES_PREFIX = "/api/v1/categories"
EXPENSES_PREFIX = "/api/v1/expenses"


async def _client():
    transport = ASGITransport(app=create_app())
    return AsyncClient(transport=transport, base_url="http://test")


async def _setup_list_with_categories(
    ac: AsyncClient,
    email: str = "owner@example.com",
    home_name: str = "Piso",
    list_name: str = "Compra semanal",
    categories: tuple[str, ...] = ("Comida",),
) -> tuple[dict, str, list[str], str]:
    """Create a home+list, add the creator as a member, and create the given
    categories. Returns ``(headers, home_id, list_id, [category_ids], user_id)``.

    Boiled-down version of the typicin  client setup for an expense test:
    membership, a list, and at least one category to reference.
    """
    headers, user_id, home_id = await make_member(
        ac, email=email, home_name=home_name
    )
    lst = (
        await ac.post(
            f"{HOMES_PREFIX}/{home_id}/lists",
            json={"name": list_name},
            headers=headers,
        )
    ).json()
    list_id = lst["id"]
    category_ids = []
    for name in categories:
        cat = (
            await ac.post(
                f"{CATEGORIES_PREFIX}", json={"name": name}, headers=headers
            )
        ).json()
        category_ids.append(cat["id"])
    return headers, home_id, list_id, category_ids, user_id


async def _add_second_member(
    ac: AsyncClient,
    owner_headers: dict,
    home_id: str,
    email: str = "second@example.com",
) -> tuple[dict, str]:
    """Register a second user and grant them membership to the home.

    Returns ``(headers, user_id)``. Used for ``paid_by``/``divided_by`` tests
    where the second member must be a legitimate household participant.
    """
    second_headers, second_user_id = await register_and_login(ac, email=email)
    add = await ac.post(
        f"{HOMES_PREFIX}/{home_id}/members/{second_user_id}",
        headers=owner_headers,
    )
    assert add.status_code == 201, add.text
    return second_headers, second_user_id


# --- auth -----------------------------------------------------------------


async def test_create_expense_requires_auth(test_db):
    async with await _client() as ac:
        # No home/list setup needed: the auth check runs first.
        resp = await ac.post(
            f"{LISTS_PREFIX}/507f1f77bcf86cd799439011/expenses",
            json={"description": "X", "total": 1, "paid_by": "507f1f77bcf86cd799439099"},
        )
    assert resp.status_code == 401


async def test_list_expenses_requires_auth(test_db):
    async with await _client() as ac:
        resp = await ac.get(
            f"{LISTS_PREFIX}/507f1f77bcf86cd799439011/expenses"
        )
    assert resp.status_code == 401


async def test_get_expense_requires_auth(test_db):
    async with await _client() as ac:
        resp = await ac.get(f"{EXPENSES_PREFIX}/507f1f77bcf86cd799439099")
    assert resp.status_code == 401


async def test_update_expense_requires_auth(test_db):
    async with await _client() as ac:
        resp = await ac.patch(
            f"{EXPENSES_PREFIX}/507f1f77bcf86cd799439099",
            json={"description": "X"},
        )
    assert resp.status_code == 401


async def test_delete_expense_requires_auth(test_db):
    async with await _client() as ac:
        resp = await ac.delete(
            f"{EXPENSES_PREFIX}/507f1f77bcf86cd799439099"
        )
    assert resp.status_code == 401


# --- create ---------------------------------------------------------------


async def test_create_expense_happy_path(test_db):
    async with await _client() as ac:
        headers, home_id, list_id, cat_ids, user_id = (
            await _setup_list_with_categories(ac)
        )

        resp = await ac.post(
            f"{LISTS_PREFIX}/{list_id}/expenses",
            json={
                "description": "Supermercado",
                "total": 45.30,
                "date": "2026-07-19",
                "categories": cat_ids,
                "paid_by": user_id,
                "divided_by": [{"user_id": user_id, "total": 45.30}],
            },
            headers=headers,
        )

    assert resp.status_code == 201, resp.text
    body = resp.json()
    assert body["description"] == "Supermercado"
    assert body["total"] == 45.30
    assert body["date"] == "2026-07-19"
    assert body["list_id"] == list_id
    assert body["paid_by"] == user_id
    assert body["categories"] == cat_ids
    assert [d["user_id"] for d in body["divided_by"]] == [user_id]
    assert "_id" not in body
    # ObjectIds are strings in the response — never raw ObjectId objects.
    assert all(isinstance(c, str) for c in body["categories"])
    assert all(isinstance(d["user_id"], str) for d in body["divided_by"])


async def test_create_expense_defaults_date_to_today(test_db):
    from datetime import date

    async with await _client() as ac:
        headers, _, list_id, cat_ids, user_id = (
            await _setup_list_with_categories(ac)
        )
        resp = await ac.post(
            f"{LISTS_PREFIX}/{list_id}/expenses",
            json={
                "description": "Sin fecha",
                "total": 10,
                "paid_by": user_id,
                "categories": cat_ids,
            },
            headers=headers,
        )

    assert resp.status_code == 201
    assert resp.json()["date"] == date.today().isoformat()


async def test_create_expense_rejects_empty_description(test_db):
    async with await _client() as ac:
        headers, _, list_id, _, user_id = await _setup_list_with_categories(ac)
        resp = await ac.post(
            f"{LISTS_PREFIX}/{list_id}/expenses",
            json={
                "description": "",
                "total": 10,
                "paid_by": user_id,
            },
            headers=headers,
        )
    assert resp.status_code == 422


async def test_create_expense_rejects_zero_total(test_db):
    async with await _client() as ac:
        headers, _, list_id, _, user_id = await _setup_list_with_categories(ac)
        resp = await ac.post(
            f"{LISTS_PREFIX}/{list_id}/expenses",
            json={
                "description": "X",
                "total": 0,
                "paid_by": user_id,
            },
            headers=headers,
        )
    assert resp.status_code == 422


async def test_create_expense_missing_list_is_404(test_db):
    async with await _client() as ac:
        headers = await auth_headers(ac, email="a@example.com")
        resp = await ac.post(
            f"{LISTS_PREFIX}/507f1f77bcf86cd799439011/expenses",
            json={
                "description": "X",
                "total": 1,
                "paid_by": "507f1f77bcf86cd799439099",
            },
            headers=headers,
        )
    assert resp.status_code == 404


async def test_create_expense_as_non_member_is_404(test_db):
    """No-leak: a non-member must not learn the list exists — 404, not 403."""
    async with await _client() as ac:
        headers, home_id, list_id, _, user_id = (
            await _setup_list_with_categories(ac, email="owner@example.com")
        )
        outsider = await auth_headers(ac, email="outsider@example.com")
        resp = await ac.post(
            f"{LISTS_PREFIX}/{list_id}/expenses",
            json={
                "description": "X",
                "total": 1,
                "paid_by": user_id,
            },
            headers=outsider,
        )
    assert resp.status_code == 404


async def test_create_expense_rejects_paid_by_not_in_home(test_db):
    async with await _client() as ac:
        headers, home_id, list_id, cat_ids, user_id = (
            await _setup_list_with_categories(ac)
        )
        # An authenticated user who is NOT a member of the home.
        outsider_headers, outsider_id = await register_and_login(
            ac, email="outsider@example.com"
        )
        resp = await ac.post(
            f"{LISTS_PREFIX}/{list_id}/expenses",
            json={
                "description": "X",
                "total": 10,
                "paid_by": outsider_id,
                "categories": cat_ids,
            },
            headers=headers,
        )
    assert resp.status_code == 400
    assert "paid_by" in resp.json()["detail"]


async def test_create_expense_rejects_unknown_category(test_db):
    async with await _client() as ac:
        headers, _, list_id, _, user_id = (
            await _setup_list_with_categories(ac)
        )
        bogus = "507f1f77bcf86cd799439999"
        resp = await ac.post(
            f"{LISTS_PREFIX}/{list_id}/expenses",
            json={
                "description": "X",
                "total": 10,
                "paid_by": user_id,
                "categories": [bogus],
            },
            headers=headers,
        )
    assert resp.status_code == 400


async def test_create_expense_rejects_duplicate_divided_by_user(test_db):
    async with await _client() as ac:
        headers, home_id, list_id, cat_ids, user_id = (
            await _setup_list_with_categories(ac)
        )
        resp = await ac.post(
            f"{LISTS_PREFIX}/{list_id}/expenses",
            json={
                "description": "X",
                "total": 20,
                "paid_by": user_id,
                "categories": cat_ids,
                "divided_by": [
                    {"user_id": user_id, "total": 10},
                    {"user_id": user_id, "total": 10},
                ],
            },
            headers=headers,
        )
    assert resp.status_code == 400
    assert "divided_by" in resp.json()["detail"]


async def test_create_expense_with_second_member_divided_by_succeeds(test_db):
    async with await _client() as ac:
        headers, home_id, list_id, cat_ids, owner_id = (
            await _setup_list_with_categories(ac)
        )
        _, second_id = await _add_second_member(
            ac, headers, home_id, email="second@example.com"
        )
        resp = await ac.post(
            f"{LISTS_PREFIX}/{list_id}/expenses",
            json={
                "description": "Cena",
                "total": 30,
                "paid_by": owner_id,
                "categories": cat_ids,
                "divided_by": [
                    {"user_id": owner_id, "total": 15},
                    {"user_id": second_id, "total": 15},
                ],
            },
            headers=headers,
        )
    assert resp.status_code == 201
    body = resp.json()
    assert sorted(d["user_id"] for d in body["divided_by"]) == sorted(
        [owner_id, second_id]
    )


# --- list -----------------------------------------------------------------


async def test_list_expenses_returns_only_expenses_for_list(test_db):
    async with await _client() as ac:
        headers, home_id, list_id, cat_ids, user_id = (
            await _setup_list_with_categories(ac, email="m@example.com")
        )
        await ac.post(
            f"{LISTS_PREFIX}/{list_id}/expenses",
            json={
                "description": "A",
                "total": 5,
                "paid_by": user_id,
            },
            headers=headers,
        )
        await ac.post(
            f"{LISTS_PREFIX}/{list_id}/expenses",
            json={
                "description": "B",
                "total": 7,
                "paid_by": user_id,
            },
            headers=headers,
        )
        # A second list, also with one expense — must not appear.
        other_list = (
            await ac.post(
                f"{HOMES_PREFIX}/{home_id}/lists",
                json={"name": "Otra"},
                headers=headers,
            )
        ).json()
        await ac.post(
            f"{LISTS_PREFIX}/{other_list['id']}/expenses",
            json={
                "description": "C",
                "total": 9,
                "paid_by": user_id,
            },
            headers=headers,
        )

        resp = await ac.get(
            f"{LISTS_PREFIX}/{list_id}/expenses", headers=headers
        )

    assert resp.status_code == 200
    assert sorted(e["description"] for e in resp.json()) == ["A", "B"]


async def test_list_expenses_empty_returns_empty_list(test_db):
    async with await _client() as ac:
        headers, _, list_id, _, _ = await _setup_list_with_categories(ac)
        resp = await ac.get(
            f"{LISTS_PREFIX}/{list_id}/expenses", headers=headers
        )
    assert resp.status_code == 200
    assert resp.json() == []


async def test_list_expenses_missing_list_is_404(test_db):
    async with await _client() as ac:
        headers = await auth_headers(ac, email="a@example.com")
        resp = await ac.get(
            f"{LISTS_PREFIX}/507f1f77bcf86cd799439011/expenses",
            headers=headers,
        )
    assert resp.status_code == 404


async def test_list_expenses_as_non_member_is_404(test_db):
    async with await _client() as ac:
        _, _, list_id, _, _ = await _setup_list_with_categories(
            ac, email="owner@example.com"
        )
        outsider = await auth_headers(ac, email="outsider@example.com")
        resp = await ac.get(
            f"{LISTS_PREFIX}/{list_id}/expenses", headers=outsider
        )
    assert resp.status_code == 404


# --- get ------------------------------------------------------------------


async def test_get_expense_happy_path(test_db):
    async with await _client() as ac:
        headers, _, list_id, cat_ids, user_id = (
            await _setup_list_with_categories(ac)
        )
        created = (
            await ac.post(
                f"{LISTS_PREFIX}/{list_id}/expenses",
                json={
                    "description": "X",
                    "total": 1,
                    "categories": cat_ids,
                    "paid_by": user_id,
                },
                headers=headers,
            )
        ).json()
        resp = await ac.get(
            f"{EXPENSES_PREFIX}/{created['id']}", headers=headers
        )

    assert resp.status_code == 200
    assert resp.json()["id"] == created["id"]
    assert resp.json()["list_id"] == list_id


async def test_get_expense_missing_is_404(test_db):
    async with await _client() as ac:
        headers = await auth_headers(ac, email="a@example.com")
        resp = await ac.get(
            f"{EXPENSES_PREFIX}/507f1f77bcf86cd799439011", headers=headers
        )
    assert resp.status_code == 404


async def test_get_expense_invalid_objectid_is_404(test_db):
    async with await _client() as ac:
        headers = await auth_headers(ac, email="a@example.com")
        resp = await ac.get(
            f"{EXPENSES_PREFIX}/not-an-objectid", headers=headers
        )
    assert resp.status_code == 404


async def test_get_expense_as_non_member_is_404(test_db):
    async with await _client() as ac:
        headers, _, list_id, _, user_id = await _setup_list_with_categories(
            ac, email="owner@example.com"
        )
        created = (
            await ac.post(
                f"{LISTS_PREFIX}/{list_id}/expenses",
                json={
                    "description": "Secret",
                    "total": 1,
                    "paid_by": user_id,
                },
                headers=headers,
            )
        ).json()
        outsider = await auth_headers(ac, email="outsider@example.com")
        resp = await ac.get(
            f"{EXPENSES_PREFIX}/{created['id']}", headers=outsider
        )
    assert resp.status_code == 404


# --- update ---------------------------------------------------------------


async def test_update_expense_description_and_total(test_db):
    async with await _client() as ac:
        headers, _, list_id, _, user_id = await _setup_list_with_categories(ac)
        created = (
            await ac.post(
                f"{LISTS_PREFIX}/{list_id}/expenses",
                json={
                    "description": "Old",
                    "total": 5,
                    "paid_by": user_id,
                },
                headers=headers,
            )
        ).json()
        resp = await ac.patch(
            f"{EXPENSES_PREFIX}/{created['id']}",
            json={"description": "New", "total": 99.9},
            headers=headers,
        )

    assert resp.status_code == 200
    assert resp.json()["description"] == "New"
    assert resp.json()["total"] == 99.9


async def test_update_expense_ignores_nulls(test_db):
    async with await _client() as ac:
        headers, _, list_id, _, user_id = await _setup_list_with_categories(ac)
        created = (
            await ac.post(
                f"{LISTS_PREFIX}/{list_id}/expenses",
                json={
                    "description": "Keep",
                    "total": 5,
                    "paid_by": user_id,
                },
                headers=headers,
            )
        ).json()
        resp = await ac.patch(
            f"{EXPENSES_PREFIX}/{created['id']}",
            json={
                "description": None,
                "total": None,
                "date": None,
                "categories": None,
                "paid_by": None,
                "divided_by": None,
            },
            headers=headers,
        )

    assert resp.status_code == 200
    body = resp.json()
    assert body["description"] == "Keep"
    assert body["total"] == 5


async def test_update_expense_replaces_divided_by_wholesale(test_db):
    async with await _client() as ac:
        headers, home_id, list_id, cat_ids, owner_id = (
            await _setup_list_with_categories(ac)
        )
        _, second_id = await _add_second_member(
            ac, headers, home_id, email="second@example.com"
        )
        created = (
            await ac.post(
                f"{LISTS_PREFIX}/{list_id}/expenses",
                json={
                    "description": "X",
                    "total": 10,
                    "paid_by": owner_id,
                    "categories": cat_ids,
                    "divided_by": [{"user_id": owner_id, "total": 10}],
                },
                headers=headers,
            )
        ).json()
        resp = await ac.patch(
            f"{EXPENSES_PREFIX}/{created['id']}",
            json={
                "divided_by": [
                    {"user_id": owner_id, "total": 5},
                    {"user_id": second_id, "total": 5},
                ]
            },
            headers=headers,
        )

    assert resp.status_code == 200
    body = resp.json()
    assert sorted(d["user_id"] for d in body["divided_by"]) == sorted(
        [owner_id, second_id]
    )


async def test_update_expense_clears_categories_with_empty_array(test_db):
    async with await _client() as ac:
        headers, _, list_id, cat_ids, user_id = (
            await _setup_list_with_categories(ac)
        )
        created = (
            await ac.post(
                f"{LISTS_PREFIX}/{list_id}/expenses",
                json={
                    "description": "X",
                    "total": 5,
                    "paid_by": user_id,
                    "categories": cat_ids,
                },
                headers=headers,
            )
        ).json()
        resp = await ac.patch(
            f"{EXPENSES_PREFIX}/{created['id']}",
            json={"categories": []},
            headers=headers,
        )

    assert resp.status_code == 200
    assert resp.json()["categories"] == []


async def test_update_expense_rejects_paid_by_not_in_home(test_db):
    async with await _client() as ac:
        headers, home_id, list_id, _, user_id = (
            await _setup_list_with_categories(ac)
        )
        created = (
            await ac.post(
                f"{LISTS_PREFIX}/{list_id}/expenses",
                json={
                    "description": "X",
                    "total": 5,
                    "paid_by": user_id,
                },
                headers=headers,
            )
        ).json()
        _, outsider_id = await register_and_login(
            ac, email="outsider@example.com"
        )
        resp = await ac.patch(
            f"{EXPENSES_PREFIX}/{created['id']}",
            json={"paid_by": outsider_id},
            headers=headers,
        )
    assert resp.status_code == 400


async def test_update_expense_as_non_member_is_404(test_db):
    async with await _client() as ac:
        headers, _, list_id, _, user_id = await _setup_list_with_categories(
            ac, email="owner@example.com"
        )
        created = (
            await ac.post(
                f"{LISTS_PREFIX}/{list_id}/expenses",
                json={
                    "description": "X",
                    "total": 5,
                    "paid_by": user_id,
                },
                headers=headers,
            )
        ).json()
        outsider = await auth_headers(ac, email="outsider@example.com")
        resp = await ac.patch(
            f"{EXPENSES_PREFIX}/{created['id']}",
            json={"description": "Hacker"},
            headers=outsider,
        )
    assert resp.status_code == 404


async def test_update_expense_missing_is_404(test_db):
    async with await _client() as ac:
        headers = await auth_headers(ac, email="a@example.com")
        resp = await ac.patch(
            f"{EXPENSES_PREFIX}/507f1f77bcf86cd799439011",
            json={"description": "X"},
            headers=headers,
        )
    assert resp.status_code == 404


# --- delete ---------------------------------------------------------------


async def test_delete_expense_happy_path(test_db):
    async with await _client() as ac:
        headers, _, list_id, _, user_id = await _setup_list_with_categories(ac)
        created = (
            await ac.post(
                f"{LISTS_PREFIX}/{list_id}/expenses",
                json={
                    "description": "Bye",
                    "total": 5,
                    "paid_by": user_id,
                },
                headers=headers,
            )
        ).json()
        dele = await ac.delete(
            f"{EXPENSES_PREFIX}/{created['id']}", headers=headers
        )
        follow = await ac.get(
            f"{EXPENSES_PREFIX}/{created['id']}", headers=headers
        )
        list_after = await ac.get(
            f"{LISTS_PREFIX}/{list_id}/expenses", headers=headers
        )

    assert dele.status_code == 204
    assert follow.status_code == 404
    assert list_after.json() == []


async def test_delete_expense_missing_is_404(test_db):
    async with await _client() as ac:
        headers = await auth_headers(ac, email="a@example.com")
        resp = await ac.delete(
            f"{EXPENSES_PREFIX}/507f1f77bcf86cd799439011", headers=headers
        )
    assert resp.status_code == 404


async def test_delete_expense_as_non_member_is_404(test_db):
    async with await _client() as ac:
        headers, _, list_id, _, user_id = await _setup_list_with_categories(
            ac, email="owner@example.com"
        )
        created = (
            await ac.post(
                f"{LISTS_PREFIX}/{list_id}/expenses",
                json={
                    "description": "X",
                    "total": 5,
                    "paid_by": user_id,
                },
                headers=headers,
            )
        ).json()
        outsider = await auth_headers(ac, email="outsider@example.com")
        resp = await ac.delete(
            f"{EXPENSES_PREFIX}/{created['id']}", headers=outsider
        )
    assert resp.status_code == 404


async def test_delete_expense_invalid_objectid_is_404(test_db):
    async with await _client() as ac:
        headers = await auth_headers(ac, email="a@example.com")
        resp = await ac.delete(
            f"{EXPENSES_PREFIX}/not-an-objectid", headers=headers
        )
    assert resp.status_code == 404


# --- isolation between lists ----------------------------------------------


async def test_expenses_isolated_between_lists(test_db):
    async with await _client() as ac:
        headers, user_id, home_id = await make_member(
            ac, email="m@example.com", home_name="Hogar"
        )
        list_a = (
            await ac.post(
                f"{HOMES_PREFIX}/{home_id}/lists",
                json={"name": "ListaA"},
                headers=headers,
            )
        ).json()
        list_b = (
            await ac.post(
                f"{HOMES_PREFIX}/{home_id}/lists",
                json={"name": "ListaB"},
                headers=headers,
            )
        ).json()
        await ac.post(
            f"{LISTS_PREFIX}/{list_a['id']}/expenses",
            json={"description": "A1", "total": 5, "paid_by": user_id},
            headers=headers,
        )
        await ac.post(
            f"{LISTS_PREFIX}/{list_b['id']}/expenses",
            json={"description": "B1", "total": 5, "paid_by": user_id},
            headers=headers,
        )

        ea = await ac.get(
            f"{LISTS_PREFIX}/{list_a['id']}/expenses", headers=headers
        )
        eb = await ac.get(
            f"{LISTS_PREFIX}/{list_b['id']}/expenses", headers=headers
        )

    assert [e["description"] for e in ea.json()] == ["A1"]
    assert [e["description"] for e in eb.json()] == ["B1"]


async def test_no_raw_objectid_in_response(test_db):
    async with await _client() as ac:
        headers, _, list_id, cat_ids, user_id = (
            await _setup_list_with_categories(ac, categories=("Comida", "Ocio"))
        )
        resp = await ac.post(
            f"{LISTS_PREFIX}/{list_id}/expenses",
            json={
                "description": "X",
                "total": 10,
                "paid_by": user_id,
                "categories": cat_ids,
                "divided_by": [{"user_id": user_id, "total": 10}],
            },
            headers=headers,
        )
        get_resp = await ac.get(
            f"{EXPENSES_PREFIX}/{resp.json()['id']}", headers=headers
        )

    body = get_resp.json()
    text = get_resp.text
    # No 24-hex-char ObjectId appears outside of the stringified id fields —
    # i.e., no raw {"$oid": "..."} leak (the watermark for unserialized Mongo
    # documents). Every id-like value is just a plain JSON string.
    assert "_id" not in body
    assert "$oid" not in text