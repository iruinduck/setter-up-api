import pytest
from fastapi import HTTPException
from pymongo.errors import DuplicateKeyError

from app.services import users as users_service


# --- create ---------------------------------------------------------------


async def test_create_user_hashes_password_and_starts_with_empty_homes(monkeypatch):
    """The service must hash the password and inject ``homes=[]`` before the
    repo sees the document. Repositories must never receive plaintext.
    """
    captured = {}

    async def fake_create(db, data):
        captured["data"] = data
        return {
            "id": "u1",
            "name": data["name"],
            "email": data["email"],
            "homes": data["homes"],
        }

    monkeypatch.setattr(users_service.users_repo, "create_user", fake_create)

    from app.schemas.user import UserCreate

    result = await users_service.create_user(
        None, UserCreate(name="Ana", email="ana@x.com", password="supersecret")
    )

    assert result["homes"] == []
    # Password is hashed and never persisted as plaintext.
    assert captured["data"]["password_hash"] != "supersecret"
    assert captured["data"]["password_hash"].startswith("$2")
    assert "password" not in captured["data"]
    assert captured["data"]["homes"] == []


async def test_create_user_duplicate_email_raises_409(monkeypatch):
    async def fake_create(db, data):
        raise DuplicateKeyError("dup")

    monkeypatch.setattr(users_service.users_repo, "create_user", fake_create)

    from app.schemas.user import UserCreate

    with pytest.raises(HTTPException) as exc:
        await users_service.create_user(
            None, UserCreate(name="A", email="dup@x.com", password="supersecret")
        )

    assert exc.value.status_code == 409
    assert exc.value.detail == "Email already registered"


# --- get / list / delete --------------------------------------------------


async def test_get_user_raises_404_when_missing(monkeypatch):
    async def fake_get(db, user_id):
        return None

    monkeypatch.setattr(users_service.users_repo, "get_user", fake_get)

    with pytest.raises(HTTPException) as exc:
        await users_service.get_user(None, "missing")

    assert exc.value.status_code == 404
    assert exc.value.detail == "User not found"


async def test_delete_user_raises_404_when_missing(monkeypatch):
    async def fake_delete(db, user_id):
        return False

    monkeypatch.setattr(users_service.users_repo, "delete_user", fake_delete)

    with pytest.raises(HTTPException) as exc:
        await users_service.delete_user(None, "missing")

    assert exc.value.status_code == 404


# --- update ---------------------------------------------------------------


async def test_update_user_drops_nulls_and_rehashes_password(monkeypatch):
    captured = {}

    async def fake_get(db, user_id):
        return {"id": user_id, "name": "Ana", "email": "ana@x.com", "homes": []}

    async def fake_update(db, user_id, data):
        captured["data"] = data
        return (
            {"id": user_id, "name": data.get("name", "Ana"), "email": data.get("email", "ana@x.com"), "homes": []},
            False,
        )

    monkeypatch.setattr(users_service.users_repo, "get_user", fake_get)
    monkeypatch.setattr(users_service.users_repo, "update_user", fake_update)

    from app.schemas.user import UserUpdate

    result = await users_service.update_user(
        None,
        "u1",
        UserUpdate(name=None, email=None, password="brandnewpass"),
    )

    # password is re-hashed under password_hash; plaintext never sent down.
    assert "password" not in captured["data"]
    assert captured["data"]["password_hash"].startswith("$2")
    assert captured["data"]["password_hash"] != "brandnewpass"
    # No name/email changes because they were explicitly None.
    assert "name" not in captured["data"]
    assert "email" not in captured["data"]


async def test_update_user_with_no_fields_returns_current_state(monkeypatch):
    update_calls = []

    async def fake_get(db, user_id):
        return {"id": user_id, "name": "Ana", "email": "ana@x.com", "homes": []}

    async def fake_update(db, user_id, data):
        update_calls.append(data)
        return {"id": user_id}

    monkeypatch.setattr(users_service.users_repo, "get_user", fake_get)
    monkeypatch.setattr(users_service.users_repo, "update_user", fake_update)

    from app.schemas.user import UserUpdate

    result = await users_service.update_user(None, "u1", UserUpdate())

    assert result == {"id": "u1", "name": "Ana", "email": "ana@x.com", "homes": []}
    assert update_calls == []  # nothing to update → repo not called


async def test_update_user_missing_raises_404(monkeypatch):
    async def fake_get(db, user_id):
        return None

    async def fake_update(db, user_id, data):
        return None, False

    monkeypatch.setattr(users_service.users_repo, "get_user", fake_get)
    monkeypatch.setattr(users_service.users_repo, "update_user", fake_update)

    from app.schemas.user import UserUpdate

    with pytest.raises(HTTPException) as exc:
        await users_service.update_user(None, "missing", UserUpdate(name="X"))

    assert exc.value.status_code == 404


async def test_update_user_email_to_taken_address_raises_409_before_update(monkeypatch):
    """The pre-check is the no-leak path: if the email is already taken, the
    service must raise 409 before touching the document via ``update_user``.
    """
    update_calls = []

    async def fake_get(db, user_id):
        return {"id": user_id, "name": "A", "email": "a@x.com", "homes": []}

    async def fake_get_by_email(db, email):
        # The "already taken" email has an owner.
        return {"id": "other", "email": email}

    async def fake_update(db, user_id, data):
        update_calls.append(data)
        return {"id": user_id, "email": data["email"]}, False

    monkeypatch.setattr(users_service.users_repo, "get_user", fake_get)
    monkeypatch.setattr(users_service.users_repo, "get_user_by_email", fake_get_by_email)
    monkeypatch.setattr(users_service.users_repo, "update_user", fake_update)

    from app.schemas.user import UserUpdate

    with pytest.raises(HTTPException) as exc:
        await users_service.update_user(None, "u1", UserUpdate(email="taken@x.com"))

    assert exc.value.status_code == 409
    assert update_calls == []  # never reached the repository update


async def test_update_user_email_unchanged_does_not_precheck(monkeypatch):
    """Patching with the same email as the user already has must not 409 and
    must not perform an availability lookup — that would be a wasted query and
    could falsely prevent no-op updates.
    """
    by_email_calls = []

    async def fake_get(db, user_id):
        return {"id": user_id, "name": "A", "email": "a@x.com", "homes": []}

    async def fake_get_by_email(db, email):
        by_email_calls.append(email)
        return None

    async def fake_update(db, user_id, data):
        return {"id": user_id, "email": "a@x.com"}, False

    monkeypatch.setattr(users_service.users_repo, "get_user", fake_get)
    monkeypatch.setattr(users_service.users_repo, "get_user_by_email", fake_get_by_email)
    monkeypatch.setattr(users_service.users_repo, "update_user", fake_update)

    from app.schemas.user import UserUpdate

    await users_service.update_user(None, "u1", UserUpdate(email="a@x.com"))

    assert by_email_calls == []


async def test_update_user_repo_reports_conflict_raises_409(monkeypatch):
    """If the unique-index race catches the conflict at the repo layer (the
    pre-check raced against a concurrent insert), the service still surfaces 409.
    """
    async def fake_get(db, user_id):
        return {"id": user_id, "name": "A", "email": "a@x.com", "homes": []}

    async def fake_get_by_email(db, email):
        # Pre-check finds no owner — the race happens between here and the
        # actual update, so the repo's update_user then reports conflict=True.
        return None

    async def fake_update(db, user_id, data):
        return ({"id": user_id, "email": "a@x.com"}, True)

    monkeypatch.setattr(users_service.users_repo, "get_user", fake_get)
    monkeypatch.setattr(users_service.users_repo, "get_user_by_email", fake_get_by_email)
    monkeypatch.setattr(users_service.users_repo, "update_user", fake_update)

    from app.schemas.user import UserUpdate

    with pytest.raises(HTTPException) as exc:
        await users_service.update_user(None, "u1", UserUpdate(email="new@x.com"))

    assert exc.value.status_code == 409


# --- authenticate ---------------------------------------------------------


async def test_authenticate_returns_user_when_credentials_match(monkeypatch):
    from app.core.security import hash_password

    stored_hash = hash_password("supersecret")

    async def fake_get_by_email(db, email):
        assert email == "ana@x.com"
        return {"id": "u1", "email": email, "password_hash": stored_hash}

    monkeypatch.setattr(users_service.users_repo, "get_user_by_email", fake_get_by_email)

    user = await users_service.authenticate(None, "ana@x.com", "supersecret")

    assert user is not None
    assert user["id"] == "u1"


async def test_authenticate_returns_none_when_user_missing(monkeypatch):
    async def fake_get_by_email(db, email):
        return None

    monkeypatch.setattr(users_service.users_repo, "get_user_by_email", fake_get_by_email)

    assert await users_service.authenticate(None, "ghost@x.com", "whatever") is None


async def test_authenticate_returns_none_when_password_wrong(monkeypatch):
    from app.core.security import hash_password

    stored_hash = hash_password("supersecret")

    async def fake_get_by_email(db, email):
        return {"id": "u1", "email": email, "password_hash": stored_hash}

    monkeypatch.setattr(users_service.users_repo, "get_user_by_email", fake_get_by_email)

    # Same None return as "user missing" — no user-enumeration via behaviour.
    assert await users_service.authenticate(None, "ana@x.com", "wrongpass") is None


async def test_authenticate_returns_none_when_password_hash_malformed(monkeypatch):
    """A corrupt hash on the DB row must not 500 the auth flow — it is treated
    as a credential failure so the caller just sees 401.
    """
    async def fake_get_by_email(db, email):
        return {"id": "u1", "email": email, "password_hash": "not-a-real-hash"}

    monkeypatch.setattr(users_service.users_repo, "get_user_by_email", fake_get_by_email)

    assert await users_service.authenticate(None, "ana@x.com", "any") is None