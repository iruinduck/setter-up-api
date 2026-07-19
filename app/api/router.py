from fastapi import APIRouter

from app.api.routes import (
    auth,
    categories,
    expenses,
    health,
    homes,
    lists,
    users,
)

api_router = APIRouter()
api_router.include_router(health.router)
api_router.include_router(auth.router)
api_router.include_router(users.router)
api_router.include_router(homes.router)
api_router.include_router(lists.homes_router)
api_router.include_router(lists.lists_router)
api_router.include_router(categories.router)
api_router.include_router(expenses.lists_router)
api_router.include_router(expenses.expenses_router)