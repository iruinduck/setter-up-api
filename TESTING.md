# Testing strategy

This document is the authoritative reference for how the Setter Up API is
tested. AGENTS.md points here for the testing section. New code must follow
the same conventions — code review should reject untested or
improperly-layered additions.

## Goals

A change is "tested" only when **all three layers** below are covered for the
new code path. The full suite must run in under ~2 seconds locally so it can
be invoked in a pre-commit hook without friction.

## Test pyramid

```
            ┌─────────────┐
            │  e2e / API  │   (future: HTTP contract layer — not yet wired)
            └─────────────┘
          ┌───────────────────┐
          │  integration (ASGI│   tests/integration/ — FastAPI via httpx
          │  + mongomock)     │              ASGITransport, full stack
          └───────────────────┘
        ┌─────────────────────────┐
        │  unit (per layer)      │   tests/unit/ — no FastAPI, no network
        │  services · repos ·    │
        │  schemas · core        │
        └─────────────────────────┘
```

- **Unit tests** are the bulk. They assert one contract per test, run in
  isolation, and never touch the FastAPI app object or the network.
- **Integration tests** assert the wiring of layers (router → service →
  repository → database) end-to-end through the ASGI app, using an in-memory
  `mongomock-motor` Mongo. They are intentionally fewer and higher-level.

## Layer contracts (what each layer must verify)

### `app/core/`

Pure functions. Unit-test without any external state.

- `security.hash_password` / `verify_password`: round-trip success, wrong
  password returns `False`, malformed hash does not raise, JWT encode/decode
  round-trips, expired or malformed tokens decode to `None`.
- `database.DatabaseManager`: connect/disconnect lifecycle (mock the motor
  client).
- `indexes.ensure_indexes`: idempotent, swallows `ConnectionFailure` without
  raising.

### `app/schemas/`

Validation boundaries. Unit-test with `Model.model_validate({...})` /
`pytest.raises(ValidationError)`. Cover:

- Required-field rejection.
- Length/format boundaries (min/max length, `EmailStr`, `ObjectId` validity).
- For update models: explicit `None` is accepted by the schema (it is the
  service that drops it — never let the schema silently reject it).
- `PyObjectId` (`schemas/common.py`): accepts `str` and `ObjectId`, rejects
  garbage, always returns `str` at the boundary.

### `app/repositories/`

The data-access layer. **Unit tests use `mongomock-motor` directly (no
FastAPI)** via the shared `test_db` fixture. Each repository test:

- Verifies the query is what we expect (document round-trips, `_id`/`ObjectId`
  serialization handled by `serialize_doc`).
- Covers every invalid-id path with an explicit assertion (`None`/`False`/
  `[]` for invalid `ObjectId` strings — never silently 500).
- Covers the DuplicateKey path (`users.email` unique index): insert a doc,
  insert a second one with the same email, assert `DuplicateKeyError`.
- Asserts collections are left in the expected state (e.g. after
  `$push`/`$pull` the array contents are exactly what we expect — not just
  `True`/`False`).

The shared `test_db` fixture calls `ensure_indexes` (see `conftest.py`) so the
unique index is enforced and `DuplicateKeyError` reproduces real behavior.

### `app/services/`

Business logic. Unit tests **monkeypatch the repositories** with `AsyncMock`
and assert:

- The right repo function is called with the right arguments (e.g. that
  `password` becomes `password_hash` on the way down).
- HTTP exceptions are raised with the exact status code and detail (`404`
  vs `409` vs `403`) — the contract a route handler relies on.
- Idempotency / membership orchestration produces the expected side effect
  and the expected return shape.
- **No-leak decisions** are encoded as tests: e.g. a non-member asking for a
  list by id must surface as 404 (not 403), so list existence is not leaked
  across household boundaries. This invariant lives in the service; write a
  test that would fail if the service ever changed the code to 403.

Services never split a single business rule across two functions — if a test
needs to cover it, it covers exactly one.

### `app/api/routes/` (integration tests only)

The route layer is thin. Integration tests assert HTTP-level wiring:

- Status codes, response model shape, headers for auth (401 vs 403 vs 404).
- Their relative order: an unauthenticated request never reaches the
  membership check; a missing-home request never reaches the membership 404
  (see the leak invariant above).
- Round-trips through Pydantic response models — no raw `ObjectId` / `datetime`
  leaking into JSON.

Integration tests do **not** re-verify business-logic edge cases already
covered by service unit tests. They verify wiring and HTTP semantics only.

## Conventions

### Naming and structure

- Test files mirror `app/`: `tests/unit/services/test_users_service.py`
  corresponds to `app/services/users.py`.
- Test function names describe a behavior, not an implementation: `patching_a_user_with_a_null_name_is_a_noop`,
  not `test_update_user_none`. The reader should not have to open the source
  to understand what failed.
- One assertion contract per test. A test that fails should point at one
  clause. If you find yourself writing `and` between assertions that test
  different behaviors, split.
- AAA: arrange, act, assert — in that order, separated by a blank line. No
  "teardown" code relying on prior tests.
- No shared mutable state across tests. Each test sets up the data it needs;
  the `test_db` fixture drops the mock DB on teardown via `disconnect()`.

### Speed

- The bcrypt cost is lowered to 4 in tests via the autouse `_fast_bcrypt`
  fixture in `tests/conftest.py`. Production stays at 12. Never assert on the
  hash cost from a test.
- The whole suite currently targets sub-second execution. If a test pushes
  the suite past ~3 seconds, it is a bug — investigate before merging.

### Mocking discipline

- **Services**: patch `app.services.<module>.<repo_module>.<function>` with
  `AsyncMock`. Always assert call args; an unasserted mock is dead weight.
- **Repositories**: do not mock Motor. Use `mongomock-motor` via `test_db`. We
  *want* the query shape to be exercised — mocking Motor turns a real test
  into a tautology.
- **AsyncMock return values** must match the shape produced by
  `serialize_doc` (dicts with string `id`, `home_id`, etc.) because that is
  what services expect from repos.
- Never mock `datetime.now` or `ObjectId` generation — both are reliable and
  testing them produces nothing of value.

### What to never do

- Do not run unit tests against a live Mongo instance. If `mongomock-motor`
  is missing a feature your test needs, write the test as an integration test
  against a dockerized Mongo (CI-only), not against prod.
- Do not silence `pytest` warnings globally to make the suite green. If a
  deprecation appears, fix the code, do not blank the warning.
- Do not skip tests with `pytest.mark.skip` in committed code. A skipped test
  is a broken contract.
- Do not catch and re-raise `Exception` in a test to "make sure it raises".
  Assert on the specific exception class (`HTTPException`, `DuplicateKeyError`,
  `ValidationError`).

## Commands

```bash
# Full suite (unit + integration)
pytest -q

# Unit tests only
pytest tests/unit -q

# Integration tests only
pytest tests/integration -q

# Single layer
pytest tests/unit/services -q

# Verbose, with locals on failure
pytest -x -q --tb=short
```

`pytest.ini` sets `asyncio_mode = auto` and `testpaths = tests`; new packages
under `tests/` are picked up automatically as long as they have `__init__.py`.

## Checklist when adding a new domain

When you implement the CRUD for a new collection (e.g. `expenses`), append
the same shape on three layers:

1. **Schemas** (`tests/unit/test_schemas.py`):
   - Create / update models reject invalid input.
   - Update models accept explicit `None` (the service drops them).
   - Response model round-trips a `dict` produced by `serialize_doc`.

2. **Repository** (`tests/unit/repositories/test_<domain>_repo.py`):
   - create → returns serialized doc, `_id` aliased to `id`, `ObjectId`s
     stringified.
   - get → missing id is `None`; invalid id is `None` (or `False`/`[]`).
   - list or list_by_parent → only docs for that parent are returned.
   - update → returns updated doc; field is actually mutated in the DB.
   - delete → returns `True` once, `False` for missing/invalid id.

3. **Service** (`tests/unit/services/test_<domain>_service.py`):
   - create → passes the right dict to the repo (no plaintext password, no
     injected ids).
   - get → raises `HTTPException(404)` for missing / invalid.
   - update → drops explicit nulls, only sends changed fields.
   - delete → raises `404` when missing.
   - **One test per business rule** (e.g. membership authorization,
     no-leak-to-non-members, ownership check).

4. **Route wiring** (`tests/integration/test_<domain>.py`):
   - Happy path through the ASGI app.
   - 401 (no auth), 403 (non-member), 404 (missing), 422 (validation).
   - No raw `ObjectId` in the JSON response.

5. **Index** in `core/indexes.py` for any new filtered field, mirrored in
   `database_design.md`. The repo test should not depend on the index, but
   the integration suite exercises it via `ensure_indexes` in `test_db`.

If layer (1), (2) or (3) is missing, the PR is not ready.