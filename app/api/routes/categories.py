from fastapi import APIRouter, Depends, status
from motor.motor_asyncio import AsyncIOMotorDatabase

from app.api.deps import get_current_user, get_db
from app.schemas.category import (
    CategoryCreate,
    CategoryResponse,
    CategoryUpdate,
)
from app.services import categories as categories_service

router = APIRouter(prefix="/categories", tags=["categories"])


@router.post(
    "",
    response_model=CategoryResponse,
    status_code=status.HTTP_201_CREATED,
    summary="Create a category",
    dependencies=[Depends(get_current_user)],
)
async def create_category(
    payload: CategoryCreate,
    db: AsyncIOMotorDatabase = Depends(get_db),
) -> CategoryResponse:
    return await categories_service.create_category(db, payload)


@router.get(
    "",
    response_model=list[CategoryResponse],
    status_code=status.HTTP_200_OK,
    summary="List all categories (alphabetical)",
    dependencies=[Depends(get_current_user)],
)
async def list_categories(
    db: AsyncIOMotorDatabase = Depends(get_db),
) -> list[CategoryResponse]:
    return await categories_service.list_categories(db)


@router.get(
    "/{category_id}",
    response_model=CategoryResponse,
    status_code=status.HTTP_200_OK,
    summary="Get a category by id",
    dependencies=[Depends(get_current_user)],
)
async def get_category(
    category_id: str,
    db: AsyncIOMotorDatabase = Depends(get_db),
) -> CategoryResponse:
    return await categories_service.get_category(db, category_id)


@router.patch(
    "/{category_id}",
    response_model=CategoryResponse,
    status_code=status.HTTP_200_OK,
    summary="Partially update a category",
    dependencies=[Depends(get_current_user)],
)
async def update_category(
    category_id: str,
    payload: CategoryUpdate,
    db: AsyncIOMotorDatabase = Depends(get_db),
) -> CategoryResponse:
    return await categories_service.update_category(db, category_id, payload)


@router.delete(
    "/{category_id}",
    status_code=status.HTTP_204_NO_CONTENT,
    summary="Delete a category",
    dependencies=[Depends(get_current_user)],
)
async def delete_category(
    category_id: str,
    db: AsyncIOMotorDatabase = Depends(get_db),
) -> None:
    await categories_service.delete_category(db, category_id)