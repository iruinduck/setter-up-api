from typing import Optional

from motor.motor_asyncio import AsyncIOMotorClient, AsyncIOMotorDatabase

from app.core.config import settings


class DatabaseManager:
    """Holds the shared async MongoDB client and database handle.

    The connection is established once during the FastAPI lifespan startup
    and closed on shutdown. Route handlers and repository functions access the
    database exclusively through the :func:`get_database` dependency so that no
    handler ever instantiates its own client.
    """

    client: Optional[AsyncIOMotorClient] = None
    database: Optional[AsyncIOMotorDatabase] = None

    @classmethod
    def connect(cls) -> None:
        # A short serverSelectionTimeoutMS keeps startup snappy in dev when
        # Mongo is down: ensure_indexes logs a warning within ~3s instead of
        # blocking for the default 30s. Per-request queries still respect the
        # same timeout and surface clean errors to handlers.
        cls.client = AsyncIOMotorClient(
            settings.MONGODB_URL, serverSelectionTimeoutMS=5000
        )
        cls.database = cls.client[settings.MONGODB_DB_NAME]

    @classmethod
    def disconnect(cls) -> None:
        if cls.client is not None:
            cls.client.close()
            cls.client = None
            cls.database = None


async def get_database() -> AsyncIOMotorDatabase:
    """Dependency that yields the application's MongoDB database handle.

    Raises ``RuntimeError`` if the database has not been initialized (i.e. the
    lifespan did not run) so handlers surface a server-side error rather than
    silently operating on ``None``.
    """
    if DatabaseManager.database is None:
        raise RuntimeError("Database connection is not initialized")
    return DatabaseManager.database