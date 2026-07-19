from fastapi import APIRouter, Depends, status
from motor.motor_asyncio import AsyncIOMotorDatabase

from app.api.deps import get_current_user, get_db
from app.schemas.expense import (
    ExpenseCreate,
    ExpenseResponse,
    ExpenseUpdate,
)
from app.services import expenses as expenses_service

# Mirrors ``lists``: collection operations are addressed within a list, while
# single-expense operations are addressed by id.
lists_router = APIRouter(prefix="/lists", tags=["expenses"])
expenses_router = APIRouter(prefix="/expenses", tags=["expenses"])


@lists_router.post(
    "/{list_id}/expenses",
    response_model=ExpenseResponse,
    status_code=status.HTTP_201_CREATED,
    summary="Create an expense in a list",
)
async def create_expense(
    list_id: str,
    payload: ExpenseCreate,
    db: AsyncIOMotorDatabase = Depends(get_db),
    current_user: dict = Depends(get_current_user),
) -> ExpenseResponse:
    return await expenses_service.create_expense(
        db, list_id, payload, current_user
    )


@lists_router.get(
    "/{list_id}/expenses",
    response_model=list[ExpenseResponse],
    status_code=status.HTTP_200_OK,
    summary="List all expenses in a list",
)
async def list_expenses_by_list(
    list_id: str,
    db: AsyncIOMotorDatabase = Depends(get_db),
    current_user: dict = Depends(get_current_user),
) -> list[ExpenseResponse]:
    return await expenses_service.list_expenses_by_list(
        db, list_id, current_user
    )


@expenses_router.get(
    "/{expense_id}",
    response_model=ExpenseResponse,
    status_code=status.HTTP_200_OK,
    summary="Get an expense by id",
)
async def get_expense(
    expense_id: str,
    db: AsyncIOMotorDatabase = Depends(get_db),
    current_user: dict = Depends(get_current_user),
) -> ExpenseResponse:
    return await expenses_service.get_expense(db, expense_id, current_user)


@expenses_router.patch(
    "/{expense_id}",
    response_model=ExpenseResponse,
    status_code=status.HTTP_200_OK,
    summary="Partially update an expense",
)
async def update_expense(
    expense_id: str,
    payload: ExpenseUpdate,
    db: AsyncIOMotorDatabase = Depends(get_db),
    current_user: dict = Depends(get_current_user),
) -> ExpenseResponse:
    return await expenses_service.update_expense(
        db, expense_id, payload, current_user
    )


@expenses_router.delete(
    "/{expense_id}",
    status_code=status.HTTP_204_NO_CONTENT,
    summary="Delete an expense",
)
async def delete_expense(
    expense_id: str,
    db: AsyncIOMotorDatabase = Depends(get_db),
    current_user: dict = Depends(get_current_user),
) -> None:
    await expenses_service.delete_expense(db, expense_id, current_user)