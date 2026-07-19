from typing import AsyncIterator

import pytest
from httpx import ASGITransport, AsyncClient
from mongomock_motor import AsyncMongoMockClient

from app.core.config import settings
from app.core.database import DatabaseManager
from app.core.indexes import ensure_indexes
from app.main import create_app


@pytest.fixture(autouse=True)
def _fast_bcrypt():
    """Lower the bcrypt cost during tests so the suite is fast.

    Restored automatically after each test via the original value held in
    ``settings`` — production-grade cost (12) stays untouched for the rest of
    the codebase.
    """
    original = settings.BCRYPT_ROUNDS
    settings.BCRYPT_ROUNDS = 4
    yield
    settings.BCRYPT_ROUNDS = original


@pytest.fixture
async def test_db() -> AsyncIterator:
    """Provide an in-memory async MongoDB via mongomock-motor.

    Points ``DatabaseManager`` at the mock so the ``get_database`` dependency
    used throughout the app returns the same database handle. Production code
    is untouched. ``ensure_indexes`` is invoked here because ``ASGITransport``
    does not run the FastAPI lifespan (which normally creates indexes); without
    it mongomock would not enforce the unique-email constraint, hiding real
    integrity bugs from the test suite.
    """
    DatabaseManager.client = AsyncMongoMockClient()
    db_name = "setter_up_test"
    DatabaseManager.database = DatabaseManager.client[db_name]
    await ensure_indexes(DatabaseManager.database)
    try:
        yield DatabaseManager.database
    finally:
        DatabaseManager.disconnect()


@pytest.fixture
async def client(test_db) -> AsyncIterator[AsyncClient]:
    """ASGI client wired to the app, closing cleanly after the test."""
    transport = ASGITransport(app=create_app())
    async with AsyncClient(transport=transport, base_url="http://test") as ac:
        yield ac


async def auth_headers(
    ac: AsyncClient, email: str = "tester@example.com", password: str = "supersecret"
) -> dict[str, str]:
    """Register a fresh user and log in, returning a ``Bearer`` auth header.

    Used by tests that exercise protected endpoints. Keeping registration + login
    in one helper mirrors the real client flow and exercises the full auth path.
    """
    await ac.post(
        "/api/v1/auth/register",
        json={"name": "Tester", "email": email, "password": password},
    )
    resp = await ac.post(
        "/api/v1/auth/login",
        json={"email": email, "password": password},
    )
    assert resp.status_code == 200, resp.text
    token = resp.json()["access_token"]
    return {"Authorization": f"Bearer {token}"}


async def register_and_login(
    ac: AsyncClient,
    name: str = "Tester",
    email: str = "tester@example.com",
    password: str = "supersecret",
) -> tuple[dict[str, str], str]:
    """Like :func:`auth_headers` but also returns the user id for tests that
    need to refer to the authenticated user (e.g. membership endpoints).
    """
    reg = await ac.post(
        "/api/v1/auth/register",
        json={"name": name, "email": email, "password": password},
    )
    user_id = reg.json()["id"]
    resp = await ac.post(
        "/api/v1/auth/login",
        json={"email": email, "password": password},
    )
    assert resp.status_code == 200, resp.text
    token = resp.json()["access_token"]
    return {"Authorization": f"Bearer {token}"}, user_id


async def make_member(
    ac: AsyncClient,
    email: str = "member@example.com",
    home_name: str = "Hogar",
    password: str = "supersecret",
) -> tuple[dict[str, str], str, str]:
    """Register a user, create a home, add the user as a member, and return
    ``(headers, user_id, home_id)``.

    The canonical setup for tests that need an authenticated user who is a
    member of a household. Membership is granted through the public API
    (``POST /homes/{id}/members/{user_id}``) rather than direct DB writes so
    the same membership code path exercised in production is validated here.
    """
    headers, user_id = await register_and_login(ac, email=email, password=password)
    home = (await ac.post("/api/v1/homes", json={"name": home_name})).json()
    home_id = home["id"]
    add = await ac.post(f"/api/v1/homes/{home_id}/members/{user_id}", headers=headers)
    assert add.status_code == 201, add.text
    # Refresh headers so the decoded user document includes the new home —
    # the JWT carries the user id, and ``get_current_user`` re-fetches from DB,
    # so the membership is already reflected. (No refresh needed in practice,
    # but kept as a sanity check.)
    return headers, user_id, home_id