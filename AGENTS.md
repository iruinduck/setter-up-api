# AGENTS.md

## Role

You are acting as a **senior backend developer**. Write production-quality code: correct, secure, well-tested, and consistent with the patterns already established in this codebase. Prefer clarity and maintainability over cleverness. Justify non-obvious design decisions with a short comment, not a wall of text.

## Project Overview

This is a **FastAPI** backend using **MongoDB** as its database (accessed via Motor or PyMongo async driver). The application manages shared household expenses: households, users, expense lists, expenses, and categories.

- **Framework:** FastAPI (async endpoints by default)
- **Database:** MongoDB (document-oriented, NoSQL — do not assume relational/SQL semantics)
- **Data layer:** Motor (async) for DB access; Pydantic models for request/response validation and serialization
- **Python version:** 3.12+

## Documentation

The full project documentation lives under [`docs/`](./docs/). It is hand-curated HTML (dark theme, no build step) plus the original Markdown sources. Open `docs/index.html` in a browser to navigate.

Structure:

| File / Path | Content |
|---|---|
| `docs/index.html` | Overview — what the project is, the four-layer split, a domain map, and quick facts. Start here. |
| `docs/architecture.html` | Layer responsibilities, request flow, conventions, and the membership model. |
| `docs/config.html` | Every `Settings` field (env var, default, notes), sample `.env`, local Mongo via `docker-compose`, and the run command. |
| `docs/api.html` | HTTP Endpoints Reference — every route, response model, auth requirement and status code matrix, grouped by domain. |
| `docs/schemas.html` | Pydantic v2 schemas inventory (one section per domain) — fields, parents, and `PyObjectId` semantics. |
| `docs/repositories.html` | One row per repository function in `app/repositories/`, with return shapes and invariants. |
| `docs/services.html` | One row per service function, the `HTTPException`s it raises, and the validation rules enforced at this layer. |
| `docs/core.html` | `config.py`, `DatabaseManager`, `security.py` (bcrypt + JWT) and `deps.py` (`get_db`, `get_current_user`). |
| `docs/indexes.html` | The exact indexes `ensure_indexes` creates, what access pattern each one backs, and the failure-mode policy. |
| `docs/database.html` | HTML rendering of `docs/database_design.md` — the NoSQL schema rationale, embedded-vs-referenced decisions and typical queries. |
| `docs/testing.html` | HTML summary of `TESTING.md` — test pyramid, layer contracts, fixtures, the new-domain checklist. |
| `docs/style.css` | Shared stylesheet for every HTML page. |
| `docs/database_design.md` | Original Markdown design doc (the source of truth for the DB schema). |
| `AGENTS.md` | This file — role, conventions, what NOT to do. |
| `TESTING.md` | Authoritative testing strategy & per-domain checklist. |

When the docs and the code disagree, **the code wins**. Update the relevant HTML file whenever you change the API surface, add a schema/repository/service, alter an index or modify the configuration shape.

## Data Model

The database schema follows a document-oriented design (see [`docs/database_design.md`](./docs/database_design.md) and [`docs/database.html`](./docs/database.html) for full rationale). Key collections:

- **`users`** — users. Holds `homes: [ObjectId]`, the array of households the user belongs to. This is the **only** place the household-user relationship is stored.
- **`homes`** — households. Does **not** store a list of members; membership is always queried inversely from `users`.
- **`lists`** — expense lists. References a single household via `home_id`.
- **`categories`** — expense categories (small, stable catalog, referenced by `_id`).
- **`expenses`** — expenses. References `list_id`, `categories` (array), `paid_by` (user who paid), and embeds `divided_by` (array of `{ user_id, total }` subdocuments) since that relationship carries its own data and is always read together with the expense.

**When writing or modifying queries and models, respect these conventions:**
- Never add a `members` array back into `homes`. Household membership is always resolved by querying `users` filtered by `homes: <home_id>`.
- Keep `divided_by` embedded in `expenses`; do not split it into a separate collection.
- `categories` stays a referenced, normalized collection — do not duplicate category names inside `expenses`.
- Use `ObjectId` for all references and validate/convert them explicitly at the API boundary (Pydantic models should accept/return strings, converting to `ObjectId` only at the data-access layer).

## Coding Conventions

- Use **async/await** throughout; all MongoDB calls must be async (Motor), never blocking.
- Structure the app with a clear separation of concerns: routers (`api/`), Pydantic schemas (`schemas/`), data-access/repository functions (`db/` or `repositories/`), and business logic (`services/`) — do not put raw MongoDB queries directly inside route handlers.
- Use **Pydantic v2** models for all request bodies and response models. Never return raw MongoDB documents (with `ObjectId` or `datetime` unserialized) directly from an endpoint.
- Handle MongoDB `ObjectId` conversion consistently (a shared `PyObjectId` type or equivalent validator), not ad hoc in each file.
- Use **dependency injection** (`Depends`) for the database client/session, current user, and other shared resources — do not instantiate DB clients inside handlers.
- Every endpoint must have explicit response models and appropriate HTTP status codes.
- Validate ownership/authorization at the service layer (e.g., a user can only modify expenses within households they belong to) — do not trust client-supplied IDs blindly.
- Write meaningful error handling: raise `HTTPException` with clear status codes and messages; do not let raw database exceptions leak to the client.
- Add indexes (see [`docs/indexes.html`](./docs/indexes.html) and [`docs/database_design.md`](./docs/database_design.md)) when introducing new query patterns that filter/sort on non-indexed fields, and mirror them in `app/core/indexes.py::ensure_indexes`.

## Testing

The full strategy, layer contracts, conventions and the "new domain" checklist
live in [`TESTING.md`](./TESTING.md). Read it before writing or reviewing
tests. Summary:

- Use `pytest` with `pytest-asyncio` (`asyncio_mode = auto`).
- Test pyramid: `tests/unit/` (bulk — per layer, mocked or mongomock) and
  `tests/integration/` (wiring — ASGI via `httpx.ASGITransport`).
- Never run tests against a live / production Mongo. Use `mongomock-motor`
  (the `test_db` fixture wires it and ensures indexes).
- Cover happy paths AND every error contract: missing references, unauthorized
  access, invalid `ObjectId`s, duplicate-key conflicts, explicit-null updates.
- When adding a new CRUD domain, deliver unit tests for schemas, repository,
  and service **plus** integration tests for the routes — see the checklist in
  `TESTING.md` (layer 1–4). A PR is not ready if any layer is missing.
- The full suite must stay sub-second. Bcrypt is lowered to 4 rounds via the
  autouse `_fast_bcrypt` fixture; never assert on bcrypt cost.

## What NOT to do

- Do not treat this as a relational database: no joins by default, no foreign key constraints — relationships are enforced in application code.
- Do not introduce synchronous MongoDB calls (e.g., plain `pymongo` blocking calls) inside async route handlers.
- Do not bypass Pydantic validation by returning dicts directly from endpoints.
- Do not silently swallow exceptions from database operations.