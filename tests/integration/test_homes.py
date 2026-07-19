from httpx import ASGITransport, AsyncClient

from app.main import create_app
from tests.conftest import auth_headers, register_and_login

PREFIX = "/api/v1/homes"


async def _client():
    transport = ASGITransport(app=create_app())
    return AsyncClient(transport=transport, base_url="http://test")


async def test_create_home(test_db):
    async with await _client() as ac:
        resp = await ac.post(PREFIX, json={"name": "Piso Centro"})
    assert resp.status_code == 201
    body = resp.json()
    assert body["name"] == "Piso Centro"
    assert "_id" not in body  # aliased to "id"
    assert body["id"]


async def test_create_home_rejects_empty_name(test_db):
    async with await _client() as ac:
        resp = await ac.post(PREFIX, json={"name": ""})
    assert resp.status_code == 422


async def test_list_homes(test_db):
    async with await _client() as ac:
        await ac.post(PREFIX, json={"name": "Casa"})
        await ac.post(PREFIX, json={"name": "Piso"})
        resp = await ac.get(PREFIX)
    assert resp.status_code == 200
    names = sorted(h["name"] for h in resp.json())
    assert names == ["Casa", "Piso"]


async def test_get_home(test_db):
    async with await _client() as ac:
        created = (await ac.post(PREFIX, json={"name": "Loft"})).json()
        resp = await ac.get(f"{PREFIX}/{created['id']}")
    assert resp.status_code == 200
    assert resp.json()["name"] == "Loft"


async def test_get_home_invalid_objectid_is_404(test_db):
    async with await _client() as ac:
        resp = await ac.get(f"{PREFIX}/not-a-valid-id")
    assert resp.status_code == 404


async def test_get_home_missing_is_404(test_db):
    async with await _client() as ac:
        resp = await ac.get(f"{PREFIX}/507f1f77bcf86cd799439011")
    assert resp.status_code == 404


async def test_update_home_partial(test_db):
    async with await _client() as ac:
        created = (await ac.post(PREFIX, json={"name": "Old"})).json()
        resp = await ac.patch(
            f"{PREFIX}/{created['id']}", json={"name": "New"}
        )
    assert resp.status_code == 200
    assert resp.json()["name"] == "New"


async def test_update_home_ignores_null_name(test_db):
    async with await _client() as ac:
        created = (await ac.post(PREFIX, json={"name": "Keep"})).json()
        resp = await ac.patch(f"{PREFIX}/{created['id']}", json={"name": None})
    assert resp.status_code == 200
    assert resp.json()["name"] == "Keep"


async def test_update_home_missing_is_404(test_db):
    async with await _client() as ac:
        resp = await ac.patch(
            f"{PREFIX}/507f1f77bcf86cd799439011", json={"name": "X"}
        )
    assert resp.status_code == 404


async def test_delete_home(test_db):
    async with await _client() as ac:
        created = (await ac.post(PREFIX, json={"name": "Bye"})).json()
        dele = await ac.delete(f"{PREFIX}/{created['id']}")
        follow = await ac.get(f"{PREFIX}/{created['id']}")
    assert dele.status_code == 204
    assert follow.status_code == 404


async def test_delete_home_missing_is_404(test_db):
    async with await _client() as ac:
        resp = await ac.delete(f"{PREFIX}/507f1f77bcf86cd799439011")
    assert resp.status_code == 404


async def test_list_home_members_requires_auth(test_db):
    async with await _client() as ac:
        created = (await ac.post(PREFIX, json={"name": "Casa"})).json()
        resp = await ac.get(f"{PREFIX}/{created['id']}/members")
    assert resp.status_code == 401


async def test_list_home_members_inverse_query(test_db):
    async with await _client() as ac:
        headers = await auth_headers(ac)
        created = (await ac.post(PREFIX, json={"name": "Compartido"})).json()
        home_id = created["id"]

    # Seed two users pointing at the home via the DB to exercise the inverse
    # membership query, plus a third user not in the home.
    await test_db.users.insert_many(
        [
            {"name": "Ana", "email": "ana@mail.com", "homes": [home_id]},
            {"name": "Beto", "email": "beto@mail.com", "homes": [home_id]},
            {"name": "Solo", "email": "solo@mail.com", "homes": []},
        ]
    )

    async with await _client() as ac:
        resp = await ac.get(f"{PREFIX}/{home_id}/members", headers=headers)
    assert resp.status_code == 200
    members = resp.json()
    names = sorted(m["name"] for m in members)
    assert names == ["Ana", "Beto"]  # "Solo" not in this home
    # homes array serialized to strings, not raw ObjectId
    assert all(isinstance(h, str) for h in members[0]["homes"])


async def test_list_home_members_missing_home_is_404(test_db):
    async with await _client() as ac:
        headers = await auth_headers(ac)
        resp = await ac.get(
            f"{PREFIX}/507f1f77bcf86cd799439011/members", headers=headers
        )
    assert resp.status_code == 404


async def test_list_home_members_empty_is_empty_list(test_db):
    async with await _client() as ac:
        headers = await auth_headers(ac)
        created = (await ac.post(PREFIX, json={"name": "SoloCasa"})).json()
        resp = await ac.get(f"{PREFIX}/{created['id']}/members", headers=headers)
    assert resp.status_code == 200
    assert resp.json() == []


async def test_add_member_then_idempotent_then_list(test_db):
    async with await _client() as ac:
        headers, user_id = await register_and_login(ac, email="mem@example.com")
        home = (await ac.post(PREFIX, json={"name": "Hogar"})).json()
        home_id = home["id"]

        first = await ac.post(
            f"{PREFIX}/{home_id}/members/{user_id}", headers=headers
        )
        second = await ac.post(
            f"{PREFIX}/{home_id}/members/{user_id}", headers=headers
        )
        members = await ac.get(
            f"{PREFIX}/{home_id}/members", headers=headers
        )
        me = await ac.get("/api/v1/users/me", headers=headers)

    assert first.status_code == 201
    # Re-adding the same user is a no-op → 200.
    assert second.status_code == 200
    assert members.status_code == 200
    member_ids = [m["id"] for m in members.json()]
    assert member_ids == [user_id]
    # The user's own record now lists the home.
    assert home_id in me.json()["homes"]


async def test_add_member_missing_home_is_404(test_db):
    async with await _client() as ac:
        headers, user_id = await register_and_login(ac, email="mem2@example.com")
        resp = await ac.post(
            f"{PREFIX}/507f1f77bcf86cd799439011/members/{user_id}",
            headers=headers,
        )
    assert resp.status_code == 404


async def test_add_member_missing_user_is_404(test_db):
    async with await _client() as ac:
        headers = await auth_headers(ac, email="mem3@example.com")
        home = (await ac.post(PREFIX, json={"name": "H"})).json()
        resp = await ac.post(
            f"{PREFIX}/{home['id']}/members/507f1f77bcf86cd799439011",
            headers=headers,
        )
    assert resp.status_code == 404


async def test_add_member_invalid_user_id_is_404(test_db):
    async with await _client() as ac:
        headers = await auth_headers(ac, email="mem4@example.com")
        home = (await ac.post(PREFIX, json={"name": "H"})).json()
        resp = await ac.post(
            f"{PREFIX}/{home['id']}/members/not-an-objectid",
            headers=headers,
        )
    assert resp.status_code == 404


async def test_remove_member_idempotent(test_db):
    async with await _client() as ac:
        headers, user_id = await register_and_login(ac, email="rm@example.com")
        home = (await ac.post(PREFIX, json={"name": "Hogar"})).json()
        home_id = home["id"]

        await ac.post(f"{PREFIX}/{home_id}/members/{user_id}", headers=headers)
        first = await ac.delete(
            f"{PREFIX}/{home_id}/members/{user_id}", headers=headers
        )
        # Removing again is a no-op but still 204 (idempotent DELETE).
        second = await ac.delete(
            f"{PREFIX}/{home_id}/members/{user_id}", headers=headers
        )
        members = await ac.get(
            f"{PREFIX}/{home_id}/members", headers=headers
        )

    assert first.status_code == 204
    assert second.status_code == 204
    assert members.json() == []


async def test_remove_member_missing_home_is_404(test_db):
    async with await _client() as ac:
        headers, user_id = await register_and_login(ac, email="rm2@example.com")
        resp = await ac.delete(
            f"{PREFIX}/507f1f77bcf86cd799439011/members/{user_id}",
            headers=headers,
        )
    assert resp.status_code == 404