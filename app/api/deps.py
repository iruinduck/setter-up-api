from fastapi import Depends, HTTPException, status
from fastapi.security import HTTPAuthorizationCredentials, HTTPBearer
from motor.motor_asyncio import AsyncIOMotorDatabase

from app.core.database import get_database
from app.core.security import decode_token
from app.repositories import users as users_repo

# `auto_error=False` lets us return a single, consistent 401 with our own
# detail message for both "missing Authorization header" and "bad token",
# rather than FastAPI's default "Not authenticated" 403-shaped response.
_bearer = HTTPBearer(auto_error=False)


async def get_db(db: AsyncIOMotorDatabase = Depends(get_database)) -> AsyncIOMotorDatabase:
    """Convenience re-export of the database dependency for handlers.

    Handlers should depend on this (or directly on :func:`get_database`)
    instead of importing the global handle. Keeps the DI graph explicit and
    the DB swappable for tests.
    """
    return db


async def get_current_user(
    db: AsyncIOMotorDatabase = Depends(get_db),
    credentials: HTTPAuthorizationCredentials | None = Depends(_bearer),
) -> dict:
    """Resolve the authenticated user from a Bearer JWT.

    Raises 401 on missing/malformed/expired tokens and on tokens whose ``sub``
    no longer maps to a user (e.g. user deleted). Returning the full user dict
    keeps handler response models consistent with the rest of the app.
    """
    _unauthorized = HTTPException(
        status_code=status.HTTP_401_UNAUTHORIZED,
        detail="Could not validate credentials",
        headers={"WWW-Authenticate": "Bearer"},
    )

    if credentials is None or credentials.scheme.lower() != "bearer":
        raise _unauthorized

    claims = decode_token(credentials.credentials)
    if claims is None:
        raise _unauthorized

    user_id = claims.get("sub")
    if not isinstance(user_id, str):
        raise _unauthorized

    user = await users_repo.get_user(db, user_id)
    if user is None:
        # Token valid but user gone — treat as unauthorized rather than 404 so
        # we don't leak user existence to whoever holds an old token.
        raise _unauthorized
    return user