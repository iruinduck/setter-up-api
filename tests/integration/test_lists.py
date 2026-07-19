from httpx import ASGITransport, AsyncClient

from app.main import create_app
from tests.conftest import auth_headers, make_member, register_and_login

HOMES_PREFIX = "/api/v1/homes"
LISTS_PREFIX = "/api/v1/lists"


async def _client():
    transport = ASGITransport(app=create_app())
    return AsyncClient(transport=transport, base_url="http://test")


async def test_create_list_requires_auth(test_db):
    async with await _client() as ac:
        home = (await ac.post(f"{HOMES_PREFIX}", json={"name": "H"})).json()
        resp = await ac.post(f"{HOMES_PREFIX}/{home['id']}/lists", json={"name": "Compra"})
    assert resp.status_code == 401


async def test_create_list_for_non_member_is_403(test_db):
    async with await _client() as ac:
        # User creates a home but is NOT added as a member.
        headers, _ = await register_and_login(ac, email="owner@example.com")
        home = (await ac.post(f"{HOMES_PREFIX}", json={"name": "H"})).json()
        resp = await ac.post(
            f"{HOMES_PREFIX}/{home['id']}/lists",
            json={"name": "Compra"},
            headers=headers,
        )
    assert resp.status_code == 403


async def test_create_list_missing_home_is_404(test_db):
    async with await _client() as ac:
        headers = await auth_headers(ac, email="a@example.com")
        resp = await ac.post(
            f"{HOMES_PREFIX}/507f1f77bcf86cd799439011/lists",
            json={"name": "Compra"},
            headers=headers,
        )
    assert resp.status_code == 404


async def test_create_list_rejects_empty_name(test_db):
    async with await _client() as ac:
        headers, _, home_id = await make_member(ac, email="m@example.com")
        resp = await ac.post(
            f"{HOMES_PREFIX}/{home_id}/lists",
            json={"name": ""},
            headers=headers,
        )
    assert resp.status_code == 422


async def test_create_and_list_lists_happy_path(test_db):
    async with await _client() as ac:
        headers, _, home_id = await make_member(ac, email="m@example.com", home_name="Piso")

        first = await ac.post(
            f"{HOMES_PREFIX}/{home_id}/lists",
            json={"name": "Compra semanal"},
            headers=headers,
        )
        second = await ac.post(
            f"{HOMES_PREFIX}/{home_id}/lists",
            json={"name": "Reformas"},
            headers=headers,
        )
        lists = await ac.get(f"{HOMES_PREFIX}/{home_id}/lists", headers=headers)

    assert first.status_code == 201
    assert second.status_code == 201
    body_first = first.json()
    assert body_first["name"] == "Compra semanal"
    assert body_first["home_id"] == home_id
    assert "_id" not in body_first  # aliased to "id"

    assert lists.status_code == 200
    names = sorted(l["name"] for l in lists.json())
    assert names == ["Compra semanal", "Reformas"]


async def test_list_lists_for_non_member_is_403(test_db):
    async with await _client() as ac:
        # Owner creates a home but is not a member.
        headers, _ = await register_and_login(ac, email="owner@example.com")
        home = (await ac.post(f"{HOMES_PREFIX}", json={"name": "H"})).json()
        resp = await ac.get(f"{HOMES_PREFIX}/{home['id']}/lists", headers=headers)
    assert resp.status_code == 403


async def test_list_lists_missing_home_is_404(test_db):
    async with await _client() as ac:
        headers = await auth_headers(ac, email="a@example.com")
        resp = await ac.get(
            f"{HOMES_PREFIX}/507f1f77bcf86cd799439011/lists", headers=headers
        )
    assert resp.status_code == 404


async def test_list_lists_invalid_home_id_is_404(test_db):
    async with await _client() as ac:
        headers = await auth_headers(ac, email="a@example.com")
        resp = await ac.get(f"{HOMES_PREFIX}/not-an-id/lists", headers=headers)
    assert resp.status_code == 404


async def test_get_list_happy_path(test_db):
    async with await _client() as ac:
        headers, _, home_id = await make_member(ac, email="m@example.com")
        created = (await ac.post(
            f"{HOMES_PREFIX}/{home_id}/lists",
            json={"name": "Compra"},
            headers=headers,
        )).json()
        resp = await ac.get(f"{LISTS_PREFIX}/{created['id']}", headers=headers)
    assert resp.status_code == 200
    assert resp.json()["name"] == "Compra"
    assert resp.json()["home_id"] == home_id


async def test_get_list_missing_is_404(test_db):
    async with await _client() as ac:
        headers = await auth_headers(ac, email="a@example.com")
        resp = await ac.get(
            f"{LISTS_PREFIX}/507f1f77bcf86cd799439011", headers=headers
        )
    assert resp.status_code == 404


async def test_get_list_invalid_objectid_is_404(test_db):
    async with await _client() as ac:
        headers = await auth_headers(ac, email="a@example.com")
        resp = await ac.get(f"{LISTS_PREFIX}/not-an-objectid", headers=headers)
    assert resp.status_code == 404


async def test_get_list_as_non_member_is_404_not_403(test_db):
    """A non-member must not learn that a list exists — 404, not 403, so the
    resource's existence is not leaked across household boundaries.
    """
    async with await _client() as ac:
        # Member creates a home + list.
        member_headers, _, home_id = await make_member(
            ac, email="member@example.com", home_name="Hogar"
        )
        lst = (await ac.post(
            f"{HOMES_PREFIX}/{home_id}/lists",
            json={"name": "Secret"},
            headers=member_headers,
        )).json()

        # A second user — not a member — tries to GET the list by id.
        outsider_headers = await auth_headers(ac, email="outsider@example.com")
        resp = await ac.get(
            f"{LISTS_PREFIX}/{lst['id']}", headers=outsider_headers
        )
    assert resp.status_code == 404


async def test_update_list_name(test_db):
    async with await _client() as ac:
        headers, _, home_id = await make_member(ac, email="m@example.com")
        lst = (await ac.post(
            f"{HOMES_PREFIX}/{home_id}/lists",
            json={"name": "Old"},
            headers=headers,
        )).json()
        resp = await ac.patch(
            f"{LISTS_PREFIX}/{lst['id']}",
            json={"name": "New"},
            headers=headers,
        )
    assert resp.status_code == 200
    assert resp.json()["name"] == "New"


async def test_update_list_ignores_null_name(test_db):
    async with await _client() as ac:
        headers, _, home_id = await make_member(ac, email="m@example.com")
        lst = (await ac.post(
            f"{HOMES_PREFIX}/{home_id}/lists",
            json={"name": "Keep"},
            headers=headers,
        )).json()
        resp = await ac.patch(
            f"{LISTS_PREFIX}/{lst['id']}", json={"name": None}, headers=headers
        )
    assert resp.status_code == 200
    assert resp.json()["name"] == "Keep"


async def test_update_list_missing_is_404(test_db):
    async with await _client() as ac:
        headers = await auth_headers(ac, email="a@example.com")
        resp = await ac.patch(
            f"{LISTS_PREFIX}/507f1f77bcf86cd799439011",
            json={"name": "X"},
            headers=headers,
        )
    assert resp.status_code == 404


async def test_update_list_as_non_member_is_404(test_db):
    async with await _client() as ac:
        member_headers, _, home_id = await make_member(
            ac, email="member@example.com"
        )
        lst = (await ac.post(
            f"{HOMES_PREFIX}/{home_id}/lists",
            json={"name": "L"},
            headers=member_headers,
        )).json()
        outsider_headers = await auth_headers(ac, email="outsider@example.com")
        resp = await ac.patch(
            f"{LISTS_PREFIX}/{lst['id']}",
            json={"name": "Hacker"},
            headers=outsider_headers,
        )
    assert resp.status_code == 404


async def test_delete_list_happy_path(test_db):
    async with await _client() as ac:
        headers, _, home_id = await make_member(ac, email="m@example.com")
        lst = (await ac.post(
            f"{HOMES_PREFIX}/{home_id}/lists",
            json={"name": "Bye"},
            headers=headers,
        )).json()
        dele = await ac.delete(f"{LISTS_PREFIX}/{lst['id']}", headers=headers)
        follow = await ac.get(f"{LISTS_PREFIX}/{lst['id']}", headers=headers)
        lists_after = await ac.get(
            f"{HOMES_PREFIX}/{home_id}/lists", headers=headers
        )
    assert dele.status_code == 204
    assert follow.status_code == 404
    assert lists_after.json() == []


async def test_delete_list_missing_is_404(test_db):
    async with await _client() as ac:
        headers = await auth_headers(ac, email="a@example.com")
        resp = await ac.delete(
            f"{LISTS_PREFIX}/507f1f77bcf86cd799439011", headers=headers
        )
    assert resp.status_code == 404


async def test_delete_list_as_non_member_is_404(test_db):
    async with await _client() as ac:
        member_headers, _, home_id = await make_member(
            ac, email="member@example.com"
        )
        lst = (await ac.post(
            f"{HOMES_PREFIX}/{home_id}/lists",
            json={"name": "L"},
            headers=member_headers,
        )).json()
        outsider_headers = await auth_headers(ac, email="outsider@example.com")
        resp = await ac.delete(f"{LISTS_PREFIX}/{lst['id']}", headers=outsider_headers)
    assert resp.status_code == 404


async def test_lists_isolated_between_homes(test_db):
    """A user who is a member of two homes only sees each home's own lists."""
    from bson import ObjectId

    async with await _client() as ac:
        headers, user_id, home_a_id = await make_member(
            ac, email="m@example.com", home_name="A"
        )
        # Create a second home and grant membership via the API (using
        # ``make_member`` would create a second user; we want the same user in
        # both homes, so we add them to home B directly through the membership
        # endpoint).
        home_b = (await ac.post(f"{HOMES_PREFIX}", json={"name": "B"})).json()
        add = await ac.post(
            f"{HOMES_PREFIX}/{home_b['id']}/members/{user_id}", headers=headers
        )
        assert add.status_code == 201

        await ac.post(
            f"{HOMES_PREFIX}/{home_a_id}/lists",
            json={"name": "ListaA"},
            headers=headers,
        )
        await ac.post(
            f"{HOMES_PREFIX}/{home_b['id']}/lists",
            json={"name": "ListaB"},
            headers=headers,
        )

        lists_a = await ac.get(f"{HOMES_PREFIX}/{home_a_id}/lists", headers=headers)
        lists_b = await ac.get(
            f"{HOMES_PREFIX}/{home_b['id']}/lists", headers=headers
        )

    assert [l["name"] for l in lists_a.json()] == ["ListaA"]
    assert [l["name"] for l in lists_b.json()] == ["ListaB"]