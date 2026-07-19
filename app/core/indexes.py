from logging import getLogger

from pymongo.errors import ConnectionFailure

from motor.motor_asyncio import AsyncIOMotorDatabase

logger = getLogger(__name__)


async def ensure_indexes(db: AsyncIOMotorDatabase) -> None:
    """Create indexes for known query patterns.

    Idempotent — MongoDB ``create_index`` is a no-op if the index already
    exists. New domains should append their indexes here as they land so the
    dev/test databases stay aligned with ``database_design.md``.

    A connection failure here is logged, not fatal, so the app still boots in
    dev without Mongo running; the first DB-backed request will then surface
    the connection error to the handler (and from there to a clean HTTP 503).
    """
    try:
        await db.users.create_index("homes", name="users_homes_idx")
        # Unique email index backs both the "find user by email" query and the
        # "duplicate registration" 409 path. Created with sparse behavior by
        # default — every user document has an email, so sparse is not needed.
        await db.users.create_index(
            "email", name="users_email_unique", unique=True
        )
        await db.lists.create_index("home_id", name="lists_home_id_idx")
        # Unique category name: backs the "find by name" lookup and the
        # duplicate-name 409 path. Kept unique to prevent drifting synonyms
        # (two "Comida" entries) that would otherwise break expenses' display.
        await db.categories.create_index(
            "name", name="categories_name_unique", unique=True
        )
        # Expenses support several access patterns (see database_design.md):
        #   - by list     → expenses.list_id
        #   - by payer    → expenses.paid_by
        #   - by debtor   → expenses.divided_by.user_id
        #   - by category → expenses.categories
        # Each gets its own index so the corresponding filter is index-backed.
        await db.expenses.create_index("list_id", name="expenses_list_id_idx")
        await db.expenses.create_index("paid_by", name="expenses_paid_by_idx")
        await db.expenses.create_index(
            "divided_by.user_id", name="expenses_divided_by_user_id_idx"
        )
        await db.expenses.create_index(
            "categories", name="expenses_categories_idx"
        )
        logger.info("Database indexes ensured")
    except ConnectionFailure as exc:
        logger.warning("Could not ensure indexes (DB unreachable): %s", exc)