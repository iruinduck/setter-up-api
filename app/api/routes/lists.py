from fastapi import APIRouter, Depends, status
from motor.motor_asyncio import AsyncIOMotorDatabase

from app.api.deps import get_current_user, get_db
from app.schemas.list import ListCreate, ListResponse, ListUpdate
from app.services import lists as lists_service

# Routes for ``lists`` are split across two prefixes:
#
#   /homes/{home_id}/lists  — collection operations scoped to a household
#   /lists/{list_id}         — individual list operations
#
# The split mirrors how clients use the API: list collections are always
# browsed "within" a home, while single-list operations are addressed by id.
homes_router = APIRouter(prefix="/homes", tags=["lists"])
lists_router = APIRouter(prefix="/lists", tags=["lists"])


@homes_router.post(
    "/{home_id}/lists",
    response_model=ListResponse,
    status_code=status.HTTP_201_CREATED,
    summary="Create a list in a household",
)
async def create_list(
    home_id: str,
    payload: ListCreate,
    db: AsyncIOMotorDatabase = Depends(get_db),
    current_user: dict = Depends(get_current_user),
) -> ListResponse:
    return await lists_service.create_list(db, home_id, payload, current_user)


@homes_router.get(
    "/{home_id}/lists",
    response_model=list[ListResponse],
    status_code=status.HTTP_200_OK,
    summary="List all lists in a household",
)
async def list_lists_by_home(
    home_id: str,
    db: AsyncIOMotorDatabase = Depends(get_db),
    current_user: dict = Depends(get_current_user),
) -> list[ListResponse]:
    return await lists_service.list_lists_by_home(db, home_id, current_user)


@lists_router.get(
    "/{list_id}",
    response_model=ListResponse,
    status_code=status.HTTP_200_OK,
    summary="Get a list by id",
)
async def get_list(
    list_id: str,
    db: AsyncIOMotorDatabase = Depends(get_db),
    current_user: dict = Depends(get_current_user),
) -> ListResponse:
    return await lists_service.get_list(db, list_id, current_user)


@lists_router.patch(
    "/{list_id}",
    response_model=ListResponse,
    status_code=status.HTTP_200_OK,
    summary="Partially update a list",
)
async def update_list(
    list_id: str,
    payload: ListUpdate,
    db: AsyncIOMotorDatabase = Depends(get_db),
    current_user: dict = Depends(get_current_user),
) -> ListResponse:
    return await lists_service.update_list(db, list_id, payload, current_user)


@lists_router.delete(
    "/{list_id}",
    status_code=status.HTTP_204_NO_CONTENT,
    summary="Delete a list",
)
async def delete_list(
    list_id: str,
    db: AsyncIOMotorDatabase = Depends(get_db),
    current_user: dict = Depends(get_current_user),
) -> None:
    await lists_service.delete_list(db, list_id, current_user)