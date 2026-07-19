from datetime import datetime, timedelta, timezone

import jwt

from app.core import security
from app.core.config import settings


# --- hashing ---------------------------------------------------------------


def test_hash_password_returns_a_distinct_bcrypt_hash():
    hashed = security.hash_password("supersecret")

    assert isinstance(hashed, str)
    # Bcrypt hashes are identifiable by their prefix; we don't pin a version
    # (2a vs 2b) so the assertion accepts either.
    assert hashed.startswith("$2")
    # Nor should the plaintext ever appear in the digest.
    assert "supersecret" not in hashed


def test_hash_password_is_salt_randomised():
    # Same input → different hashes (different salts), both verify.
    h1 = security.hash_password("same")
    h2 = security.hash_password("same")

    assert h1 != h2
    assert security.verify_password("same", h1)
    assert security.verify_password("same", h2)


def test_verify_password_round_trip():
    hashed = security.hash_password("correct horse battery staple")

    assert security.verify_password("correct horse battery staple", hashed)


def test_verify_password_rejects_wrong_plain():
    hashed = security.hash_password("original")

    assert not security.verify_password("different", hashed)


def test_verify_password_with_malformed_hash_returns_false():
    # Returning False (rather than raising) lets the auth flow produce a
    # single 401 without distinguishing "no such user" / "wrong password"
    # / "broken DB row".
    assert not security.verify_password("any", "not-a-real-bcrypt-hash")


# --- JWT -------------------------------------------------------------------


def test_create_access_token_encodes_subject():
    token = security.create_access_token(subject="user-123")

    assert isinstance(token, str)
    claims = jwt.decode(
        token, settings.SECRET_KEY, algorithms=[settings.JWT_ALGORITHM]
    )
    assert claims["sub"] == "user-123"
    assert "iat" in claims and "exp" in claims


def test_decode_token_round_trips_subject():
    token = security.create_access_token(subject="abc")

    claims = security.decode_token(token)

    assert claims is not None
    assert claims["sub"] == "abc"


def test_decode_token_rejects_tampered_signature():
    token = security.create_access_token(subject="abc")
    tampered = token[:-3] + "xxx"

    assert security.decode_token(tampered) is None


def test_decode_token_rejects_wrong_secret():
    token = jwt.encode({"sub": "x"}, "a-different-secret", algorithm="HS256")

    assert security.decode_token(token) is None


def test_decode_token_rejects_expired_token():
    # Issue a token that expired one second ago.
    token = security.create_access_token(
        subject="x", expires_delta=timedelta(seconds=-1)
    )

    assert security.decode_token(token) is None


def test_decode_token_rejects_garbage():
    assert security.decode_token("not-a-jwt") is None


def test_decode_token_rejects_empty_string():
    assert security.decode_token("") is None


def test_decode_token_rejects_none_like_string():
    # A hand-crafted but structurally invalid token still yields None.
    assert security.decode_token("a.b.c") is None


def test_access_token_expiry_is_configurable():
    # Issuing a 30s token yields an ``exp`` roughly 30s from now (not the
    # default 24h). The bounds are loose to avoid brittleness on slow CI:
    # we only want to assert the custom delta is in effect, not measure time.
    before = datetime.now(timezone.utc)
    token = security.create_access_token(
        subject="x", expires_delta=timedelta(seconds=30)
    )
    claims = security.decode_token(token)

    assert claims is not None
    exp = datetime.fromtimestamp(claims["exp"], tz=timezone.utc)
    delta = (exp - before).total_seconds()
    assert delta >= 29  # ~30s expiry
    assert delta <= 35