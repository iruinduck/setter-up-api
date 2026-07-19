from contextlib import asynccontextmanager

from fastapi import FastAPI

from app.api.router import api_router
from app.core.config import settings
from app.core.database import DatabaseManager
from app.core.indexes import ensure_indexes


@asynccontextmanager
async def lifespan(app: FastAPI):
    # Establish the MongoDB connection once per process lifetime.
    DatabaseManager.connect()
    await ensure_indexes(DatabaseManager.database)
    try:
        yield
    finally:
        DatabaseManager.disconnect()


def create_app() -> FastAPI:
    app = FastAPI(
        title=settings.APP_NAME,
        lifespan=lifespan,
        openapi_url=f"{settings.API_V1_PREFIX}/openapi.json",
        docs_url=f"{settings.API_V1_PREFIX}/docs",
        redoc_url=f"{settings.API_V1_PREFIX}/redoc",
    )
    app.include_router(api_router, prefix=settings.API_V1_PREFIX)
    return app


app = create_app()