# Changelog

All notable changes to this project are documented here
(Keep a Changelog format, date version until 1.0.0).

## Unreleased

### 2026-12-15 — Phase 4: stock engine API
- Atomic posting per §4.5: payload validation, Idempotency-Key replay
  (single transaction per key under races), stock-row ensure + ordered
  FOR UPDATE locks (deadlock-free), insufficient-stock 409 listing EVERY
  short line with available quantity, per-type per-day locked counter
  (IN/OUT-YYYYMMDD-NNNN), balance_after per line, audit in-transaction.
- Void: mandatory reason, posted-only, reverses stock with negative
  guard, card projects original + reversing row dated voided_at (§5.3).
- Endpoints: POST /transactions/stock-in|stock-out (+Idempotency-Key),
  POST /transactions/{id}/void, GET /transactions (type/status/warehouse/
  item/date/search filters), GET /transactions/{id},
  GET /items/{id}/stock-card, GET /stock, /stock/availability,
  /stock/low, /stock/low/count.
- T-414: admins with a valid bearer see reconciliation_drift in
  /health/ready; anonymous callers never do.
- Tests: threaded no-oversell and single-winner idempotency, randomised
  120-operation ledger reconciliation (zero drift), full RBAC checks.
  99/99 green incl. lint + mypy.

### 2026-12-15 — Phase 3: master data API
- Categories & warehouses: paginated/filtered lists, create/detail/patch/
  delete with unique code+name conflicts, FR in-use delete protections.
- Items: SKU/barcode uniqueness, inactive-category rejection, SKU lock
  once transactions exist (FR-ITEM-06), delete only without transactions;
  list with total_stock (aggregated), low_stock flag, trigram search over
  sku/name/barcode, sort allow-list incl. total_stock; detail returns
  stock per warehouse and the ten most recent movements.
- Field-level audit diffs for every master-data change (T-305).
- Quantities serialised as fixed-point strings (Numeric(14,3)) per §6.1.
- Gate: 81/81 tests (12 new master-data cases), lint, mypy, live 401.

### 2026-12-15 — Phase 2: auth and access control
- POST /auth/login (Argon2id, uniform errors + timing equalisation,
  5-failure/15-minute lockout, success/failure audit), /auth/refresh
  (rotating HttpOnly SameSite=Strict cookie on /api/v1/auth path, SHA-256
  storage, family reuse-detection, Origin check), /auth/logout,
  /auth/me, /auth/change-password (policy checks, revokes other sessions,
  must_change_password gate on every business route).
- Access JWT HS256 15 min carrying user id + session id; iat-based session
  kill after password change; permissions always read from DB per request.
- Users API (list/search/sort allow-list/paging, create, detail, patch,
  reset-password) with self-deactivation, self-demotion and
  last-active-admin protections; admin-set passwords force change.
- Roles API: permission catalogue, custom-role CRUD, Admin role
  immutable, system roles undeletable, in-use roles conflict.
- Deny-by-default enforcement: every non-public route must declare a
  permission; unit test walks the router tree to prove it (T-208), plus
  401/403 matrix integration tests. Gate green: 71/71 tests, lint, mypy.
- Fixes: client host sanitisation for INET columns (test clients broke
  inserts); security state (lock counters, family revocation) now
  committed before error responses so request rollback cannot undo it.

### 2026-12-15 — Phase 1: database and backend core
- Restricted application DB role `inventory_app` created by migration
  0006 per REQUIREMENTS 5.3: no DELETE on audit_logs/stock_transactions/
  stock_transaction_lines, UPDATE on stock_transactions limited to void
  columns, SELECT on alembic_version, default privileges for future
  (owner-created) tables.
- Owner credentials are provided only to the one-shot migrate container;
  the API connects as `inventory_app` (T-108, 9 grant tests).
- `make migrate` / `make revision` now run through the migrate service;
  dev containers run as the host uid so bind-mounted caches stay writable.
- Migrations: CHECK constraint names aligned with the metadata naming
  convention (they were being double-prefixed); enums use
  `create_type=False`.
- Fixed mypy findings in pagination/passwords; applied ruff format across
  app and tests. Gate: lint, typecheck, 45/45 tests, health green.

### 2026-12-14 — Phase 0: foundation
- Compose stack: postgres 16 (internal net only), one-shot migrate,
  FastAPI backend (dev target hot reload), nginx serving the built SPA
  with /api proxy; single loopback published port.
- FastAPI app factory, pydantic-settings with fail-fast secret
  validation, structured JSON logging with request ids, uniform error
  envelope, Alembic 0001-0005 (ACL, master data, stock engine, audit),
  idempotent seed, pytest + ruff + mypy configuration.
- Vite + React + TypeScript + Vitest scaffold; ESLint/Prettier;
  Makefile task surface; .env.example documented.
- Verification fixes: Makefile test target credential interpolation,
  vitest/vite major alignment (vitest ^3 with vite ^6), documented that
  published ports are dropped for internal-network-only containers.
