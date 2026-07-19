from httpx import ASGITransport, AsyncClient

from app.main import create_app
from tests.conftest import auth_headers

PREFIX = "/api/v1/categories"


async def _client():
    transport = ASGITransport(app=create_app())
    return AsyncClient(transport=transport, base_url="http://test")


# --- auth -----------------------------------------------------------------


async def test_create_requires_auth(test_db):
    async with await _client() as ac:
        resp = await ac.post(PREFIX, json={"name": "Comida"})
    assert resp.status_code == 401


async def test_list_requires_auth(test_db):
    async with await _client() as ac:
        resp = await ac.get(PREFIX)
    assert resp.status_code == 401


async def test_get_requires_auth(test_db):
    async with await _client() as ac:
        resp = await ac.get(f"{PREFIX}/507f1f77bcf86cd799439011")
    assert resp.status_code == 401


async def test_update_requires_auth(test_db):
    async with await _client() as ac:
        resp = await ac.patch(
            f"{PREFIX}/507f1f77bcf86cd799439011", json={"name": "X"}
        )
    assert resp.status_code == 401


async def test_delete_requires_auth(test_db):
    async with await _client() as ac:
        resp = await ac.delete(f"{PREFIX}/507f1f77bcf86cd799439011")
    assert resp.status_code == 401


# --- create ---------------------------------------------------------------


async def test_create_returns_201_with_id_and_name(test_db):
    async with await _client() as ac:
        headers = await auth_headers(ac, email="a@example.com")
        resp = await ac.post(PREFIX, json={"name": "Comida"}, headers=headers)
    assert resp.status_code == 201
    body = resp.json()
    assert body["name"] == "Comida"
    assert body["id"]
    assert "_id" not in body


async def test_create_rejects_empty_name(test_db):
    async with await _client() as ac:
        headers = await auth_headers(ac, email="a@example.com")
        resp = await ac.post(PREFIX, json={"name": ""}, headers=headers)
    assert resp.status_code == 422


async def test_create_rejects_overlong_name(test_db):
    async with await _client() as ac:
        headers = await auth_headers(ac, email="a@example.com")
        resp = await ac.post(
            PREFIX, json={"name": "x" * 51}, headers=headers
        )
    assert resp.status_code == 422


async def test_create_duplicate_name_is_409(test_db):
    async with await _client() as ac:
        headers = await auth_headers(ac, email="a@example.com")
        first = await ac.post(PREFIX, json={"name": "Comida"}, headers=headers)
        second = await ac.post(
            PREFIX, json={"name": "Comida"}, headers=headers
        )
    assert first.status_code == 201
    assert second.status_code == 409


# --- list -----------------------------------------------------------------


async def test_list_returns_alphabetical(test_db):
    async with await _client() as ac:
        headers = await auth_headers(ac, email="a@example.com")
        await ac.post(PREFIX, json={"name": "Ocio"}, headers=headers)
        await ac.post(PREFIX, json={"name": "Comida"}, headers=headers)
        await ac.post(PREFIX, json={"name": "Transporte"}, headers=headers)
        resp = await ac.get(PREFIX, headers=headers)
    assert resp.status_code == 200
    assert [c["name"] for c in resp.json()] == [
        "Comida",
        "Ocio",
        "Transporte",
    ]


async def test_list_empty_returns_empty_list(test_db):
    async with await _client() as ac:
        headers = await auth_headers(ac, email="a@example.com")
        resp = await ac.get(PREFIX, headers=headers)
    assert resp.status_code == 200
    assert resp.json() == []


# --- get ------------------------------------------------------------------


async def test_get_returns_category(test_db):
    async with await _client() as ac:
        headers = await auth_headers(ac, email="a@example.com")
        created = (
            await ac.post(PREFIX, json={"name": "Comida"}, headers=headers)
        ).json()
        resp = await ac.get(f"{PREFIX}/{created['id']}", headers=headers)
    assert resp.status_code == 200
    assert resp.json()["name"] == "Comida"


async def test_get_missing_is_404(test_db):
    async with await _client() as ac:
        headers = await auth_headers(ac, email="a@example.com")
        resp = await ac.get(
            f"{PREFIX}/507f1f77bcf86cd799439011", headers=headers
        )
    assert resp.status_code == 404


async def test_get_invalid_objectid_is_404(test_db):
    async with await _client() as ac:
        headers = await auth_headers(ac, email="a@example.com")
        resp = await ac.get(f"{PREFIX}/not-an-objectid", headers=headers)
    assert resp.status_code == 404


# --- update ---------------------------------------------------------------


async def test_update_name_returns_200_with_new_name(test_db):
    async with await _client() as ac:
        headers = await auth_headers(ac, email="a@example.com")
        created = (
            await ac.post(PREFIX, json={"name": "Old"}, headers=headers)
        ).json()
        resp = await ac.patch(
            f"{PREFIX}/{created['id']}",
            json={"name": "New"},
            headers=headers,
        )
    assert resp.status_code == 200
    assert resp.json()["name"] == "New"


async def test_update_ignores_null_name(test_db):
    async with await _client() as ac:
        headers = await auth_headers(ac, email="a@example.com")
        created = (
            await ac.post(PREFIX, json={"name": "Keep"}, headers=headers)
        ).json()
        resp = await ac.patch(
            f"{PREFIX}/{created['id']}", json={"name": None}, headers=headers
        )
    assert resp.status_code == 200
    assert resp.json()["name"] == "Keep"


async def test_update_to_existing_name_is_409(test_db):
    async with await _client() as ac:
        headers = await auth_headers(ac, email="a@example.com")
        await ac.post(PREFIX, json={"name": "Comida"}, headers=headers)
        other = (
            await ac.post(
                PREFIX, json={"name": "Transporte"}, headers=headers
            )
        ).json()
        resp = await ac.patch(
            f"{PREFIX}/{other['id']}",
            json={"name": "Comida"},
            headers=headers,
        )
    assert resp.status_code == 409


async def test_update_to_same_name_is_200_no_op(test_db):
    """Renaming a category to its current name is a no-op, not a 409 on itself."""
    async with await _client() as ac:
        headers = await auth_headers(ac, email="a@example.com")
        created = (
            await ac.post(PREFIX, json={"name": "Comida"}, headers=headers)
        ).json()
        resp = await ac.patch(
            f"{PREFIX}/{created['id']}",
            json={"name": "Comida"},
            headers=headers,
        )
    assert resp.status_code == 200
    assert resp.json()["name"] == "Comida"


async def test_update_missing_is_404(test_db):
    async with await _client() as ac:
        headers = await auth_headers(ac, email="a@example.com")
        resp = await ac.patch(
            f"{PREFIX}/507f1f77bcf86cd799439011",
            json={"name": "X"},
            headers=headers,
        )
    assert resp.status_code == 404


async def test_update_rejects_empty_name_when_provided(test_db):
    async with await _client() as ac:
        headers = await auth_headers(ac, email="a@example.com")
        created = (
            await ac.post(PREFIX, json={"name": "X"}, headers=headers)
        ).json()
        resp = await ac.patch(
            f"{PREFIX}/{created['id']}", json={"name": ""}, headers=headers
        )
    assert resp.status_code == 422


# --- delete ---------------------------------------------------------------


async def test_delete_existing_is_204(test_db):
    async with await _client() as ac:
        headers = await auth_headers(ac, email="a@example.com")
        created = (
            await ac.post(PREFIX, json={"name": "Bye"}, headers=headers)
        ).json()
        dele = await ac.delete(f"{PREFIX}/{created['id']}", headers=headers)
        follow = await ac.get(f"{PREFIX}/{created['id']}", headers=headers)
    assert dele.status_code == 204
    assert follow.status_code == 404


async def test_delete_missing_is_404(test_db):
    async with await _client() as ac:
        headers = await auth_headers(ac, email="a@example.com")
        resp = await ac.delete(
            f"{PREFIX}/507f1f77bcf86cd799439011", headers=headers
        )
    assert resp.status_code == 404


async def test_delete_invalid_objectid_is_404(test_db):
    async with await _client() as ac:
        headers = await auth_headers(ac, email="a@example.com")
        resp = await ac.delete(f"{PREFIX}/not-an-objectid", headers=headers)
    assert resp.status_code == 404