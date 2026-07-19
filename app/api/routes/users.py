from fastapi import APIRouter, Depends, HTTPException, status
from motor.motor_asyncio import AsyncIOMotorDatabase

from app.api.deps import get_current_user, get_db
from app.schemas.user import UserCreate, UserResponse, UserUpdate
from app.services import users as users_service

router = APIRouter(prefix="/users", tags=["users"])


def _ensure_self(current_user: dict, user_id: str) -> None:
    """Authorization guard for self-only mutations.

    No role system exists in this iteration; we restrict mutating endpoints to
    the owner so an authenticated user cannot tamper with someone else's
    account. Revisit when admin roles land.
    """
    if current_user["id"] != user_id:
        raise HTTPException(
            status_code=status.HTTP_403_FORBIDDEN,
            detail="Cannot modify another user",
        )


@router.post(
    "",
    response_model=UserResponse,
    status_code=status.HTTP_201_CREATED,
    summary="Create a user",
    dependencies=[Depends(get_current_user)],
)
async def create_user(
    payload: UserCreate,
    db: AsyncIOMotorDatabase = Depends(get_db),
) -> UserResponse:
    return await users_service.create_user(db, payload)


@router.get(
    "",
    response_model=list[UserResponse],
    status_code=status.HTTP_200_OK,
    summary="List all users",
    dependencies=[Depends(get_current_user)],
)
async def list_users(
    db: AsyncIOMotorDatabase = Depends(get_db),
) -> list[UserResponse]:
    return await users_service.list_users(db)


@router.get(
    "/me",
    response_model=UserResponse,
    status_code=status.HTTP_200_OK,
    summary="Get the current authenticated user",
)
async def get_current_user_profile(
    current_user: dict = Depends(get_current_user),
) -> UserResponse:
    return current_user


@router.get(
    "/{user_id}",
    response_model=UserResponse,
    status_code=status.HTTP_200_OK,
    summary="Get a user by id",
    dependencies=[Depends(get_current_user)],
)
async def get_user(
    user_id: str,
    db: AsyncIOMotorDatabase = Depends(get_db),
) -> UserResponse:
    return await users_service.get_user(db, user_id)


@router.patch(
    "/{user_id}",
    response_model=UserResponse,
    status_code=status.HTTP_200_OK,
    summary="Partially update the current user",
)
async def update_user(
    user_id: str,
    payload: UserUpdate,
    db: AsyncIOMotorDatabase = Depends(get_db),
    current_user: dict = Depends(get_current_user),
) -> UserResponse:
    _ensure_self(current_user, user_id)
    return await users_service.update_user(db, user_id, payload)


@router.delete(
    "/{user_id}",
    status_code=status.HTTP_204_NO_CONTENT,
    summary="Delete the current user",
)
async def delete_user(
    user_id: str,
    db: AsyncIOMotorDatabase = Depends(get_db),
    current_user: dict = Depends(get_current_user),
) -> None:
    _ensure_self(current_user, user_id)
    await users_service.delete_user(db, user_id)