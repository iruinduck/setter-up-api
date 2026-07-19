from fastapi import APIRouter, Depends, status
from motor.motor_asyncio import AsyncIOMotorDatabase
from pydantic import BaseModel

from app.api.deps import get_db
from app.core.config import settings

router = APIRouter(prefix="/health", tags=["health"])


class HealthResponse(BaseModel):
    status: str
    app: str


class DatabaseHealthResponse(BaseModel):
    status: str
    database: str


@router.get(
    "",
    response_model=HealthResponse,
    status_code=status.HTTP_200_OK,
    summary="Application health",
)
async def health() -> HealthResponse:
    return HealthResponse(status="ok", app=settings.APP_NAME)


@router.get(
    "/db",
    response_model=DatabaseHealthResponse,
    status_code=status.HTTP_200_OK,
    summary="Database connectivity health",
)
async def health_db(db: AsyncIOMotorDatabase = Depends(get_db)) -> DatabaseHealthResponse:
    # The `ping` command is the canonical lightweight check that the MongoDB
    # server is reachable and responsive without issuing a real query.
    await db.command("ping")
    return DatabaseHealthResponse(status="ok", database=db.name)