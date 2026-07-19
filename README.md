# Setter Up API

A FastAPI + MongoDB backend for managing **shared household expenses**. Users belong to households, households contain expense lists, lists contain expenses, and each expense is categorized and split among the household members.

> **Stack** — Python 3.12+, FastAPI (async), Motor (async MongoDB driver), Pydantic v2, JWT auth with bcrypt-hashed passwords.

---

## Table of contents

- [What this is](#what-this-is)
- [Domain model](#domain-model)
- [Architecture](#architecture)
- [Project layout](#project-layout)
- [HTTP API](#http-api)
- [Authentication](#authentication)
- [Configuration](#configuration)
- [Running locally](#running-locally)
- [Testing](#testing)
- [Documentation](#documentation)

---

## What this is

Setter Up is a small REST API that lets a group of people who share a household track who paid for what and how the cost is split. The data model is deliberately tiny — five collections — and the membership rules are enforced in application code rather than via foreign keys (MongoDB has none).

Typical flow with the API:

1. A user **registers** (`POST /api/v1/auth/register`) and **logs in** (`POST /api/v1/auth/login`) to obtain a JWT.
2. They **create a household** (`POST /api/v1/homes`) and **add members** to it (`POST /api/v1/homes/{home_id}/members/{user_id}`). Membership lives only on the user side, as `users.homes`.
3. Any member of the household can **create lists** inside it (`POST /api/v1/homes/{home_id}/lists`) — e.g. "Weekly groceries", "Trip".
4. Any member can **create categories** in the shared catalog (`POST /api/v1/categories`) — e.g. "Food", "Transport".
5. Inside a list, members **create expenses** (`POST /api/v1/lists/{list_id}/expenses`) with a `paid_by`, an array of `categories` and an embedded `divided_by: [{user_id, total}]` that records how the cost is split.
6. Expenses can be **fetched**, **updated** (`PATCH`) or **deleted**. Accessing an expense in a household the caller does not belong to returns **404, not 403** — existence is never disclosed across household boundaries.

---

## Domain model

Five collections, all reference-based except `divided_by`, which is embedded because it carries per-user totals and is always read together with the expense.

| Collection | Holds | Notes |
|---|---|---|
| `users` | `{ name, email, password_hash, homes: [ObjectId] }` | The `homes` array is the **only** place household ↔ user membership is stored. |
| `homes` | `{ name }` | Lightweight — does **not** store its own member list. Membership is queried inversely from `users.homes`. |
| `lists` | `{ name, home_id }` | One list belongs to exactly one household. |
| `categories` | `{ name }` | Small, stable shared catalog. `name` is unique. |
| `expenses` | `{ description, total, date, list_id, categories[], paid_by, divided_by[] }` | `divided_by` is **embedded**: `[{user_id, total}]`. |

### Invariants encoded in the service layer

- A user can only act on resources inside a household they belong to.
- `paid_by` and every `divided_by[i].user_id` must be a member of the expense's household.
- `divided_by` entries must have unique `user_id`s.
- Every `categories` id must exist.
- Missing references and foreign-owned resources both return **404**, never 403 — so the existence of someone else's household/list/expense is never leaked.
- `categories` and `divided_by` are **replaced wholesale** on update — pass `[]` to clear them.
- Dates are normalized to UTC `datetime` before storage so the BSON Date round-trip is lossless.

---

## Architecture

Four layers, one direction of dependency:

```
HTTP request
   │
   ▼
┌──────────────────────────────────────────┐
│ FastAPI router  (app/api/routes/*.py)    │  thin: parse body, call service, return response model
└──────────────────────────────────────────┘
   │  Depends(get_db)  Depends(get_current_user)
   ▼
┌──────────────────────────────────────────┐
│ Service         (app/services/*.py)       │  authorization, business rules, ObjectId conversion,
│                                          │  no-leak 404s, HTTPException mapping, UTC date
└──────────────────────────────────────────┘
   │  plain dict in / dict out
   ▼
┌──────────────────────────────────────────┐
│ Repository      (app/repositories/*.py)   │  Motor CRUD on one collection, serialize_doc on the way out
└──────────────────────────────────────────┘
   │  async I/O
   ▼
┌──────────────────────────────────────────┐
│ MongoDB (Motor async client)              │
└──────────────────────────────────────────┘
```

- **Routes** are thin: declare response model + status code, call the service. No Mongo queries here.
- **Services** are the only layer that raises `HTTPException`, converts `str` ids to `ObjectId`, drops explicit `None` fields on partial update and validates referential integrity.
- **Repositories** are one module per collection. Round-trips go through `serialize_doc` (`_id` → `id`, `ObjectId` → `str`, `datetime` → ISO 8601). Invalid `ObjectId` strings never raise — they return `None`/`False`/`[]` and the service maps them to 404.
- **Schemas** are Pydantic v2 models, one per domain. A shared `PyObjectId` (`app/schemas/common.py`) accepts `str` or `ObjectId` and always returns `str`.
- **Core** contains configuration, the Motor database manager singleton, security helpers (bcrypt + JWT) and index creation.

---

## Project layout

```
setter-up-api/
├─ app/
│  ├─ api/
│  │  ├─ deps.py            # get_db, get_current_user (Bearer JWT)
│  │  ├─ router.py           # aggregates all routers into one
│  │  └─ routes/             # auth, health, users, homes, lists, categories, expenses
│  ├─ services/              # one module per domain — business logic & authorization
│  ├─ repositories/          # one module per collection — Motor CRUD
│  │  └─ base.py             # serialize_doc / serialize_value
│  ├─ schemas/               # Pydantic v2 models + common.PyObjectId
│  └─ core/
│     ├─ config.py           # Settings (pydantic-settings)
│     ├─ database.py         # DatabaseManager singleton + get_database dependency
│     ├─ security.py         # bcrypt + JWT helpers
│     ├─ indexes.py          # ensure_indexes(db) — idempotent on startup
│     └─ deps.py             # get_db + get_current_user
├─ tests/
│  ├─ conftest.py            # fixtures + test helpers
│  ├─ unit/                  # schemas, repositories, services — no FastAPI, no network
│  └─ integration/           # ASGI + mongomock — wiring layer
├─ docs/                     # hand-curated HTML documentation (no build step)
├─ AGENTS.md                 # role, conventions, what NOT to do
├─ TESTING.md                # authoritative testing strategy
├─ main.py                   # thin entrypoint re-exporting app.main:app
├─ requirements.txt
├─ pytest.ini                # asyncio_mode = auto
└─ docker-compose.yml        # local MongoDB
```

---

## HTTP API

All routes are mounted under **`/api/v1`**.

### Health

| Method | Path | Auth |
|---|---|---|
| `GET` | `/health` | — |
| `GET` | `/health/db` | — |

### Auth

| Method | Path | Auth | Status |
|---|---|---|---|
| `POST` | `/auth/register` | — | 201, 409, 422 |
| `POST` | `/auth/login` | — | 200, 401, 422 |

### Users — all require auth

| Method | Path | Status |
|---|---|---|
| `POST` | `/users` | 201, 409, 422 |
| `GET` | `/users` | 200 |
| `GET` | `/users/me` | 200, 401 |
| `GET` | `/users/{user_id}` | 200, 404 |
| `PATCH` | `/users/{user_id}` | 200, 403, 404, 409, 422 |
| `DELETE` | `/users/{user_id}` | 204, 403, 404 |

`PATCH` and `DELETE` enforce `_ensure_self` — a user can only modify their own profile.

### Homes

Plain CRUD is unauthenticated; member management requires auth.

| Method | Path | Auth | Status |
|---|---|---|---|
| `POST` | `/homes` | — | 201, 422 |
| `GET` | `/homes` | — | 200 |
| `GET` | `/homes/{home_id}` | — | 200, 404 |
| `PATCH` | `/homes/{home_id}` | — | 200, 404, 422 |
| `DELETE` | `/homes/{home_id}` | — | 204, 404 |
| `GET` | `/homes/{home_id}/members` | Bearer | 200, 404 |
| `POST` | `/homes/{home_id}/members/{user_id}` | Bearer | 201 (added), 200 (already member), 404 |
| `DELETE` | `/homes/{home_id}/members/{user_id}` | Bearer | 204, 404 |

### Lists — all require auth

| Method | Path | Status |
|---|---|---|
| `POST` | `/homes/{home_id}/lists` | 201, 403, 404, 422 |
| `GET` | `/homes/{home_id}/lists` | 200, 403, 404 |
| `GET` | `/lists/{list_id}` | 200, 404 |
| `PATCH` | `/lists/{list_id}` | 200, 404, 422 |
| `DELETE` | `/lists/{list_id}` | 204, 404 |

### Categories — all require auth

| Method | Path | Status |
|---|---|---|
| `POST` | `/categories` | 201, 409, 422 |
| `GET` | `/categories` | 200 |
| `GET` | `/categories/{category_id}` | 200, 404 |
| `PATCH` | `/categories/{category_id}` | 200, 404, 409, 422 |
| `DELETE` | `/categories/{category_id}` | 204, 404 |

### Expenses — all require auth

| Method | Path | Status |
|---|---|---|
| `POST` | `/lists/{list_id}/expenses` | 201, 400, 404, 422 |
| `GET` | `/lists/{list_id}/expenses` | 200, 404 |
| `GET` | `/expenses/{expense_id}` | 200, 404 |
| `PATCH` | `/expenses/{expense_id}` | 200, 400, 404, 422 |
| `DELETE` | `/expenses/{expense_id}` | 204, 404 |

The service layer enforces, on both create and update:

| Rule | Status | Detail |
|---|---|---|
| `paid_by` not a household member | 400 | `paid_by must be a member of the household` |
| Any `divided_by[i].user_id` not a household member | 400 | `divided_by entries must be members of the household` |
| Repeated `divided_by` user_id | 400 | `divided_by entries must have unique user_ids` |
| Any `categories` id does not exist | 400 | `One or more categories do not exist` |
| List / expense not found **or** not a member | 404 | `List not found` / `Expense not found` |

The full reference, with response models per endpoint, lives in [`docs/api.html`](./docs/api.html).

---

## Authentication

JWT bearer. Login returns:

```json
{ "access_token": "<jwt>", "token_type": "bearer", "user_id": "<string>" }
```

Pass the token on every authenticated request:

```
Authorization: Bearer <jwt>
```

The `get_current_user` dependency in `app/api/deps.py` validates the token, decodes the `sub` claim, looks up the user by id, and raises `401 Could not validate credentials` (with `WWW-Authenticate: Bearer`) for:

- Missing or malformed `Authorization` header.
- Expired or invalid signature.
- A `sub` claim that no longer maps to an existing user.

Passwords are hashed with bcrypt (`settings.BCRYPT_ROUNDS`, 12 in production, 4 in tests).

---

## Configuration

Settings are loaded from `.env` via `pydantic-settings` (single source of truth: `app/core/config.py`).

| Env var | Default | Notes |
|---|---|---|
| `APP_NAME` | `Setter Up API` | Surfaced in `/health` and the OpenAPI title. |
| `MONGODB_URL` | `mongodb://localhost:27017` | `serverSelectionTimeoutMS=5000` is added in `DatabaseManager.connect`. |
| `MONGODB_DB_NAME` | `setter_up_dev` | Database name selected on the Motor client. |
| `API_V1_PREFIX` | `/api/v1` | Global router prefix. |
| `SECRET_KEY` | `dev-insecure-secret-change-me` | HMAC secret for JWT. **Override in production.** |
| `JWT_ALGORITHM` | `HS256` | JWT signing algorithm. |
| `ACCESS_TOKEN_EXPIRE_MINUTES` | `1440` (24h) | Default JWT `exp` delta. |
| `BCRYPT_ROUNDS` | `12` | bcrypt cost factor. Lowered to 4 in tests. |

Minimal `.env`:

```env
APP_NAME=Setter Up API
MONGODB_URL=mongodb://localhost:27017
MONGODB_DB_NAME=setter_up_dev
API_V1_PREFIX=/api/v1
SECRET_KEY=please-change-me-in-production
```

See [`docs/config.html`](./docs/config.html) for the full reference.

---

## Running locally

```bash
# 1 — Start a local MongoDB
docker compose up -d

# 2 — Create a virtual environment and install dependencies
python -m venv venv
source venv/bin/activate
pip install -r requirements.txt

# 3 — Run the app
uvicorn main:app --reload

# 4 — Open the interactive docs
open http://127.0.0.1:8000/api/v1/docs
```

The startup lifespan wires the Motor client via `DatabaseManager`, calls `ensure_indexes` (idempotent — fails silently on `ConnectionFailure` so the app still boots without Mongo), and mounts the API router under `/api/v1`.

---

## Testing

The suite uses `pytest` with `pytest-asyncio` (`asyncio_mode = auto`). Layers:

- **Unit tests** (`tests/unit/`) — the bulk. Per-layer coverage: schemas, repositories, services, core. No FastAPI, no network. Services monkeypatch repositories with `AsyncMock`; repositories use `mongomock-motor` via the `test_db` fixture.
- **Integration tests** (`tests/integration/`) — wiring through the ASGI app using `httpx.ASGITransport` + `mongomock-motor`. Status codes, response model shape, 401 vs 403 vs 404 ordering, no raw `ObjectId` leaking into JSON.

A live Mongo is **never** required for tests. The `test_db` fixture wires `mongomock-motor` and runs `ensure_indexes` so the unique indexes on `users.email` and `categories.name` are enforced — the duplicate-key paths reproduce real behaviour.

```bash
pytest -q                       # full suite
pytest tests/unit -q            # unit only
pytest tests/integration -q     # integration only
pytest -x -q --tb=short         # fail-fast on first failure
```

Current budget: **sub-second locally**. The full suite of 378 tests runs in ~1.3s. Bcrypt is lowered to 4 rounds via the autouse `_fast_bcrypt` fixture — never assert on hash cost.

See [`TESTING.md`](./TESTING.md) and [`docs/testing.html`](./docs/testing.html) for the full strategy, layer contracts, fixtures and the new-domain checklist.

---

## Documentation

Hand-curated HTML documentation lives under [`docs/`](./docs/). Open [`docs/index.html`](./docs/index.html) in a browser to navigate — no build step required.

| Page | Content |
|---|---|
| `docs/index.html` | Overview, four-layer split, domain map, quick facts. Start here. |
| `docs/architecture.html` | Layer responsibilities, request flow, membership model. |
| `docs/config.html` | Every `Settings` field, sample `.env`, local Mongo, run command. |
| `docs/api.html` | HTTP Endpoints Reference — every route, response model, auth requirement and status code matrix. |
| `docs/schemas.html` | Pydantic v2 schemas inventory (one section per domain). |
| `docs/repositories.html` | One row per repository function with return shapes and invariants. |
| `docs/services.html` | One row per service function, the `HTTPException`s it raises, and validation rules. |
| `docs/core.html` | `config.py`, `DatabaseManager`, `security.py` (bcrypt + JWT), `deps.py`. |
| `docs/indexes.html` | Indexes `ensure_indexes` creates and what access pattern each backs. |
| `docs/database.html` | HTML rendering of `docs/database_design.md` — NoSQL schema rationale. |
| `docs/testing.html` | HTML summary of `TESTING.md` — pyramid, layer contracts, fixtures, new-domain checklist. |
| `docs/database_design.md` | Original Markdown design doc — the source of truth for the DB schema. |

When the docs and the code disagree, **the code wins**. Update the relevant HTML file whenever the API surface changes.