from fastapi import APIRouter, Depends, Response, status
from motor.motor_asyncio import AsyncIOMotorDatabase

from app.api.deps import get_current_user, get_db
from app.schemas.home import HomeCreate, HomeResponse, HomeUpdate
from app.schemas.user import UserResponse
from app.services import homes as homes_service

router = APIRouter(prefix="/homes", tags=["homes"])


@router.post(
    "",
    response_model=HomeResponse,
    status_code=status.HTTP_201_CREATED,
    summary="Create a household",
)
async def create_home(
    payload: HomeCreate,
    db: AsyncIOMotorDatabase = Depends(get_db),
) -> HomeResponse:
    return await homes_service.create_home(db, payload)


@router.get(
    "",
    response_model=list[HomeResponse],
    status_code=status.HTTP_200_OK,
    summary="List all households",
)
async def list_homes(
    db: AsyncIOMotorDatabase = Depends(get_db),
) -> list[HomeResponse]:
    return await homes_service.list_homes(db)


@router.get(
    "/{home_id}",
    response_model=HomeResponse,
    status_code=status.HTTP_200_OK,
    summary="Get a household by id",
)
async def get_home(
    home_id: str,
    db: AsyncIOMotorDatabase = Depends(get_db),
) -> HomeResponse:
    return await homes_service.get_home(db, home_id)


@router.patch(
    "/{home_id}",
    response_model=HomeResponse,
    status_code=status.HTTP_200_OK,
    summary="Partially update a household",
)
async def update_home(
    home_id: str,
    payload: HomeUpdate,
    db: AsyncIOMotorDatabase = Depends(get_db),
) -> HomeResponse:
    return await homes_service.update_home(db, home_id, payload)


@router.delete(
    "/{home_id}",
    status_code=status.HTTP_204_NO_CONTENT,
    summary="Delete a household",
)
async def delete_home(
    home_id: str,
    db: AsyncIOMotorDatabase = Depends(get_db),
) -> None:
    await homes_service.delete_home(db, home_id)


@router.get(
    "/{home_id}/members",
    response_model=list[UserResponse],
    status_code=status.HTTP_200_OK,
    summary="List the members of a household",
    dependencies=[Depends(get_current_user)],
)
async def list_home_members(
    home_id: str,
    db: AsyncIOMotorDatabase = Depends(get_db),
) -> list[UserResponse]:
    return await homes_service.list_home_members(db, home_id)


@router.post(
    "/{home_id}/members/{user_id}",
    status_code=status.HTTP_201_CREATED,
    summary="Add a user to a household (idempotent)",
    dependencies=[Depends(get_current_user)],
)
async def add_home_member(
    home_id: str,
    user_id: str,
    response: Response,
    db: AsyncIOMotorDatabase = Depends(get_db),
) -> None:
    # 201 when the membership was created, 200 when it already existed. Returning
    # a body would defeat the no-content semantics; clients key off status only.
    added = await homes_service.add_member(db, home_id, user_id)
    if not added:
        response.status_code = status.HTTP_200_OK


@router.delete(
    "/{home_id}/members/{user_id}",
    status_code=status.HTTP_204_NO_CONTENT,
    summary="Remove a user from a household (idempotent)",
    dependencies=[Depends(get_current_user)],
)
async def remove_home_member(
    home_id: str,
    user_id: str,
    db: AsyncIOMotorDatabase = Depends(get_db),
) -> None:
    await homes_service.remove_member(db, home_id, user_id)