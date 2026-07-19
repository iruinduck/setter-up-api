from httpx import ASGITransport, AsyncClient

from app.main import create_app
from tests.conftest import auth_headers, register_and_login

PREFIX = "/api/v1/auth"


async def _client():
    transport = ASGITransport(app=create_app())
    return AsyncClient(transport=transport, base_url="http://test")


_VALID = {"name": "Ana", "email": "ana@example.com", "password": "supersecret"}


async def test_register_returns_id_and_email(test_db):
    async with await _client() as ac:
        resp = await ac.post(f"{PREFIX}/register", json=_VALID)
    assert resp.status_code == 201
    body = resp.json()
    assert body["email"] == "ana@example.com"
    assert body["id"]
    # No token issued at registration time by design.
    assert "access_token" not in body


async def test_register_rejects_short_password(test_db):
    async with await _client() as ac:
        resp = await ac.post(
            f"{PREFIX}/register",
            json={"name": "Ana", "email": "a@b.com", "password": "short"},
        )
    assert resp.status_code == 422


async def test_register_rejects_invalid_email(test_db):
    async with await _client() as ac:
        resp = await ac.post(
            f"{PREFIX}/register",
            json={"name": "Ana", "email": "not-an-email", "password": "supersecret"},
        )
    assert resp.status_code == 422


async def test_register_duplicate_email_is_409(test_db):
    async with await _client() as ac:
        first = await ac.post(f"{PREFIX}/register", json=_VALID)
        second = await ac.post(
            f"{PREFIX}/register",
            json={"name": "Otra", "email": "ana@example.com", "password": "anotherpass"},
        )
    assert first.status_code == 201
    assert second.status_code == 409


async def test_login_returns_token(test_db):
    async with await _client() as ac:
        await ac.post(f"{PREFIX}/register", json=_VALID)
        resp = await ac.post(
            f"{PREFIX}/login",
            json={"email": "ana@example.com", "password": "supersecret"},
        )
    assert resp.status_code == 200
    body = resp.json()
    assert body["token_type"] == "bearer"
    assert body["access_token"]
    assert body["user_id"]


async def test_login_wrong_password_is_401(test_db):
    async with await _client() as ac:
        await ac.post(f"{PREFIX}/register", json=_VALID)
        resp = await ac.post(
            f"{PREFIX}/login",
            json={"email": "ana@example.com", "password": "wrongpassword"},
        )
    assert resp.status_code == 401
    # Generic message — must not leak which of email/password was wrong.
    assert "Incorrect email or password" in resp.json()["detail"]


async def test_login_unknown_email_is_401(test_db):
    async with await _client() as ac:
        resp = await ac.post(
            f"{PREFIX}/login",
            json={"email": "ghost@example.com", "password": "whatever"},
        )
    # Same message as wrong password — no user enumeration via timing or body.
    assert resp.status_code == 401
    assert resp.json()["detail"] == "Incorrect email or password"


async def test_password_is_not_leaked_in_responses(test_db):
    async with await _client() as ac:
        reg = await ac.post(f"{PREFIX}/register", json=_VALID)
        # No password fields in the registration response.
        assert "password" not in reg.json()
        assert "password_hash" not in reg.json()

        login = await ac.post(
            f"{PREFIX}/login",
            json={"email": "ana@example.com", "password": "supersecret"},
        )
        assert "password_hash" not in login.json()

        headers = {"Authorization": f"Bearer {login.json()['access_token']}"}
        me = await ac.get("/api/v1/users/me", headers=headers)
        assert me.status_code == 200
        assert "password_hash" not in me.json()
        assert "password" not in me.json()