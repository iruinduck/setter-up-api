from datetime import datetime, timedelta, timezone
from typing import Any

import bcrypt
import jwt
from jwt import InvalidTokenError

from app.core.config import settings


def hash_password(plain: str) -> str:
    """Return a bcrypt hash of ``plain``.

    The hash is stored as a ``str`` (utf-8) so it can be persisted directly in a
    MongoDB document without manual encoding at the call site.
    """
    hashed = bcrypt.hashpw(plain.encode("utf-8"), bcrypt.gensalt(rounds=settings.BCRYPT_ROUNDS))
    return hashed.decode("utf-8")


def verify_password(plain: str, hashed: str) -> bool:
    """Constant-time comparison of ``plain`` against a stored bcrypt hash.

    Returns ``False`` on any mismatch (including malformed hashes) instead of
    raising, so the auth flow can translate to a generic 401 without
    distinguishing "user not found" from "wrong password".
    """
    try:
        return bcrypt.checkpw(plain.encode("utf-8"), hashed.encode("utf-8"))
    except ValueError:
        return False


def create_access_token(subject: str, expires_delta: timedelta | None = None) -> str:
    """Issue a signed JWT for ``subject`` (the user id as ``str``).

    The ``exp``/``iat`` claims follow JWT convention. Callers should not embed
    sensitive data — the token is base64url, not encrypted.
    """
    now = datetime.now(timezone.utc)
    expire = now + (expires_delta or timedelta(minutes=settings.ACCESS_TOKEN_EXPIRE_MINUTES))
    payload: dict[str, Any] = {
        "sub": subject,
        "iat": now,
        "exp": expire,
    }
    return jwt.encode(payload, settings.SECRET_KEY, algorithm=settings.JWT_ALGORITHM)


def decode_token(token: str) -> dict[str, Any] | None:
    """Verify signature and expiry; return claims or ``None``.

    A single failure path (bad signature, expired, malformed) keeps callers
    free of try/except blocks; they just treat ``None`` as "unauthorized".
    """
    try:
        return jwt.decode(token, settings.SECRET_KEY, algorithms=[settings.JWT_ALGORITHM])
    except InvalidTokenError:
        return None