from pydantic import BaseModel, EmailStr, Field

from app.schemas.common import PyObjectId


class LoginRequest(BaseModel):
    email: EmailStr
    password: str = Field(min_length=1)


class TokenResponse(BaseModel):
    """JWT bearer response issued by ``POST /auth/login``.

    ``user`` is embedded so the client can populate its in-memory session
    without an extra round-trip to ``GET /users/me``.
    """
    access_token: str
    token_type: str = "bearer"
    user_id: PyObjectId


class RegisterResponse(BaseModel):
    """Returned by ``POST /auth/register``.

    Registration deliberately does NOT issue a token: clients must log in
    afterwards. Keeps the auth surface minimal and avoids "auto-login" semancs
    that would diverge from the login path.
    """
    id: PyObjectId
    email: EmailStr