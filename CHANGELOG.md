# Changelog

All notable changes to this project are documented here
(Keep a Changelog format, date version until 1.0.0).

## Unreleased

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
