# TASKS — Local Inventory Management System

Status: PLAN — awaiting approval. Nothing below has been started.

See REQUIREMENTS.md for the requirement IDs (FR-*, NFR-*) referenced here.

Legend
- [ ] not started   [~] in progress   [x] done
- Size: S = up to half a day, M = about one day, L = two to three days
- Each task is done only when its tests pass and the code is linted.

---

## Roadmap

| Phase | Name | Outcome | Depends on | Est. |
|-------|------|---------|------------|------|
| 0 | Foundation | Empty stack runs with one command; tooling in place | approval | 2 d |
| 1 | Database and backend core | Schema migrated and seeded; error handling, logging, config | 0 | 3 d |
| 2 | Auth and access control | Login, sessions, users, roles, permission enforcement | 1 | 4 d |
| 3 | Master data API | Categories, warehouses, items | 2 | 3 d |
| 4 | Stock engine API | Stock in, stock out, void, history, stock card, low stock | 3 | 5 d |
| 5 | Dashboard and export API | Dashboard figures, Excel exports, audit browsing | 4 | 3 d |
| 6 | Frontend foundation | App shell, auth flow, shared components | 2 | 4 d |
| 7 | Frontend features | All screens | 3, 4, 5, 6 | 9 d |
| 8 | Hardening and release | End-to-end tests, security review, backup, docs, v1.0.0 | 7 | 4 d |

Total: about 37 working days for one developer. Phase 6 can run in
parallel with phases 3 to 5.

Milestones
- M1 (end of phase 2): API login works, permissions enforced, tests green.
- M2 (end of phase 5): complete backend, fully documented in OpenAPI.
- M3 (end of phase 7): feature-complete application.
- M4 (end of phase 8): v1.0.0 released.

---

## Phase 0 — Foundation

- [x] T-001 (S) Initialise git repository, `.gitignore`, `.editorconfig`, README skeleton
- [x] T-002 (S) Create directory layout from REQUIREMENTS.md section 4.4
- [x] T-003 (S) `.env.example` with every variable documented; startup validation list
- [x] T-004 (M) Backend skeleton: `pyproject.toml` with pinned dependencies, FastAPI app factory, `/api/v1/health`
- [x] T-005 (S) Backend Dockerfile: multi-stage, non-root user, healthcheck
- [x] T-006 (M) Frontend skeleton: Vite + React + TypeScript, ESLint, Prettier, Vitest
- [x] T-007 (M) nginx image: build frontend stage, `nginx.conf` with SPA fallback, `/api/` proxy, gzip, security headers, auth rate limit
- [x] T-008 (M) `docker-compose.yml`: db, migrate, backend, nginx; two networks; volume; healthchecks; loopback-only port; hardening options (NFR-01)
- [x] T-009 (S) `docker-compose.override.yml` for development with hot reload
- [x] T-010 (S) Backend tooling: ruff, mypy, pytest configuration, test database fixture
- [x] T-011 (S) Makefile (or task script): up, down, logs, test, lint, migrate, seed
- [ ] T-012 (S) Verify: clean clone + `.env` + `docker compose up -d` serves the placeholder page and health endpoint

## Phase 1 — Database and backend core

- [ ] T-101 (S) Settings module (pydantic-settings); refuse to start on weak or missing secrets (NFR-11)
- [ ] T-102 (S) SQLAlchemy engine, session dependency, declarative base, naming convention for constraints
- [ ] T-103 (S) Alembic setup; migration 0001: extensions `citext`, `pg_trgm`
- [ ] T-104 (M) Models + migration: roles, permissions, role_permissions, users, refresh_tokens
- [ ] T-105 (M) Models + migration: categories, warehouses, items
- [ ] T-106 (M) Models + migration: stock_levels, stock_transactions, stock_transaction_lines, transaction_counters, enums, CHECK constraints
- [ ] T-107 (S) Model + migration: audit_logs
- [ ] T-108 (S) Database roles: owner for migrations, restricted application role; grants as in section 5.3
- [ ] T-109 (M) Idempotent seed: permission catalogue, four system roles, initial admin from environment (FR-AUTH-06, FR-ROLE-01)
- [ ] T-110 (M) Error framework: exception classes, handlers, uniform error body with request ID
- [ ] T-111 (S) Structured JSON logging, request ID middleware, sensitive field redaction (NFR-07)
- [ ] T-112 (S) Pagination, sorting (allow-list), and filter helpers; common response schemas
- [ ] T-113 (S) Readiness endpoint: DB reachable and migrations at head
- [ ] T-114 (S) Test: migrations upgrade from empty and downgrade to base cleanly

## Phase 2 — Auth and access control

- [ ] T-201 (S) Password service: Argon2id hash and verify, password policy
- [ ] T-202 (S) Token service: access JWT create and verify; refresh token generate and hash
- [ ] T-203 (M) POST /auth/login with lockout, uniform errors, timing equalisation (FR-AUTH-01, FR-AUTH-05)
- [ ] T-204 (M) POST /auth/refresh with rotation and reuse detection; Origin check (FR-AUTH-03)
- [ ] T-205 (S) POST /auth/logout; GET /auth/me (FR-AUTH-02)
- [ ] T-206 (S) POST /auth/change-password; enforce `must_change_password` gate (FR-AUTH-04, FR-AUTH-08)
- [ ] T-207 (M) `current_user` and `require_permission` dependencies; deny by default
- [ ] T-208 (S) Test: every non-public route declares a permission
- [ ] T-209 (M) Users API: list, create, detail, patch, reset password; self and last-admin protections (FR-USER-01..04, FR-AUTH-07)
- [ ] T-210 (M) Roles API: permission catalogue, role CRUD, system role protection (FR-ROLE-02..04)
- [ ] T-211 (M) Audit service and hooks for auth, user, and role events (FR-AUD-01)
- [ ] T-212 (M) Integration tests for the whole auth and RBAC surface, including 401/403 matrix per role

## Phase 3 — Master data API

- [ ] T-301 (M) Categories API with in-use delete protection (FR-CAT-01..03)
- [ ] T-302 (M) Warehouses API with in-use delete protection (FR-WH-01..03)
- [ ] T-303 (M) Items API: create, detail, patch, delete rules, SKU lock after first transaction (FR-ITEM-01, 04, 05, 06)
- [ ] T-304 (M) Items list: pagination, sort, trigram search, filters, total stock column, low-stock filter (FR-ITEM-02)
- [ ] T-305 (S) Audit hooks for master data changes with field-level diff
- [ ] T-306 (M) Integration tests for master data, including uniqueness and conflict cases

## Phase 4 — Stock engine API

- [ ] T-401 (S) Transaction number generator with locked daily counter (FR-TRX-02)
- [ ] T-402 (L) `StockService.post()`: validation, row creation, ordered locking, balance update, `balance_after`, single DB transaction (FR-TRX-01, 03, 05, 06, 07)
- [ ] T-403 (S) POST /transactions/stock-in
- [ ] T-404 (M) POST /transactions/stock-out with insufficient-stock error listing all short lines (FR-TRX-04)
- [ ] T-405 (S) Idempotency-Key handling (FR-TRX-09)
- [ ] T-406 (M) POST /transactions/{id}/void with reversal and negative-stock guard (FR-TRX-08)
- [ ] T-407 (M) GET /transactions (filters, search) and GET /transactions/{id} (FR-HIST-01, 02)
- [ ] T-408 (M) GET /items/{id}/stock-card with running balance and void rows (FR-HIST-03)
- [ ] T-409 (S) GET /stock, GET /stock/availability, warehouse stock view (FR-WH-04, FR-TRX-10)
- [ ] T-410 (S) GET /stock/low and /stock/low/count (FR-ALERT-01..04)
- [ ] T-411 (S) Audit hooks for post and void
- [ ] T-412 (M) Concurrency tests: no oversell, no deadlock, idempotent retry (NFR-04)
- [ ] T-413 (M) Integrity test: randomised in/out/void sequence, balances equal ledger sum (NFR-03)
- [ ] T-414 (S) Reconciliation query exposed in readiness details for admins

## Phase 5 — Dashboard and export API

- [ ] T-501 (M) Dashboard endpoints: summary, movements, recent transactions, distribution (FR-DASH-01..05)
- [ ] T-502 (M) Excel writer utility: write-only workbook, typed cells, frozen header, metadata sheet, formula-injection sanitising, row cap (FR-EXP-06, 07)
- [ ] T-503 (S) Export: items (FR-EXP-01)
- [ ] T-504 (S) Export: current stock (FR-EXP-02)
- [ ] T-505 (S) Export: transactions (FR-EXP-03)
- [ ] T-506 (S) Export: low stock and stock card (FR-EXP-04, 05)
- [ ] T-507 (S) GET /audit-logs (FR-AUD-02)
- [ ] T-508 (M) Tests: dashboard figures against fixtures; exported files reopened and checked
- [ ] T-509 (S) Seed script for realistic demo data and a volume data set; check list endpoints against NFR-02
- [ ] T-510 (S) Export OpenAPI to `docs/api.md`; review every endpoint description and example (M2)

## Phase 6 — Frontend foundation

- [ ] T-601 (S) Install and configure Ant Design, React Router, TanStack Query, React Hook Form, Zod, Axios
- [ ] T-602 (S) Generate TypeScript API types from OpenAPI; script to regenerate
- [ ] T-603 (M) API client: bearer header, single-flight refresh, error normalisation
- [ ] T-604 (M) AuthProvider, login page, forced change-password page, logout
- [ ] T-605 (S) Route guards: authenticated, permission-based; 403 and 404 pages
- [ ] T-606 (M) App layout: sidebar filtered by permission, top bar, user menu, low-stock badge
- [ ] T-607 (M) Shared `DataTable` with server pagination, sorting, and URL-synced filters
- [ ] T-608 (S) Shared components: `ItemSelect`, `QuantityInput`, `ConfirmDialog`, `ExportButton`, `PageHeader`
- [ ] T-609 (S) Global error boundary and notification handling; locale file for UI text
- [ ] T-610 (M) Unit tests for API client refresh logic and guards

## Phase 7 — Frontend features

- [ ] T-701 (M) Categories screen
- [ ] T-702 (M) Warehouses screen and warehouse detail with stock
- [ ] T-703 (M) Items list with search, filters, export
- [ ] T-704 (M) Item form (create and edit)
- [ ] T-705 (M) Item detail: stock per warehouse, stock card tab
- [ ] T-706 (L) Stock In form: header, line grid, item search, idempotency key, validation
- [ ] T-707 (M) Stock Out form: reuse line grid, available quantity, insufficient-stock error display
- [ ] T-708 (M) Transaction history list with filters and export
- [ ] T-709 (M) Transaction detail with void dialog
- [ ] T-710 (S) Current stock screen with export
- [ ] T-711 (S) Low-stock screen with export; badge refresh after postings
- [ ] T-712 (L) Dashboard: cards, movement chart, recent transactions, low-stock list, distribution
- [ ] T-713 (M) Users screen: list, create, edit, reset password, activate/deactivate
- [ ] T-714 (M) Roles screen with permission matrix
- [ ] T-715 (S) Audit log screen
- [ ] T-716 (S) Profile and change password
- [ ] T-717 (M) Component tests for forms and permission-dependent rendering

## Phase 8 — Hardening and release

- [ ] T-801 (L) Playwright end-to-end suite covering the flows in REQUIREMENTS.md section 9
- [ ] T-802 (M) Security review against section 8: headers, cookie flags, rate limit, lockout, permission matrix, export sanitising
- [ ] T-803 (S) Dependency audit (`pip-audit`, `npm audit`), pin image versions
- [ ] T-804 (S) Container hardening check: non-root, read-only filesystem, dropped capabilities, no published DB port
- [ ] T-805 (M) `scripts/backup.sh` and `scripts/restore.sh`; restore tested on a fresh volume (NFR-06)
- [ ] T-806 (S) Performance check with the volume data set; add indexes where the query plans need them (NFR-02)
- [ ] T-807 (M) Documentation: README (install, configure, run, upgrade), `docs/operations.md` (backup, restore, password recovery, troubleshooting), user guide
- [ ] T-808 (S) Full run from a clean clone on Ubuntu 24; all suites green
- [ ] T-809 (S) Update CHANGELOG.md, tag v1.0.0 (M4)

---

## Backlog (after v1)

- Warehouse transfer document
- Stock adjustment / stock opname
- Per-warehouse minimum stock
- Bulk item import from Excel
- Unit cost and stock valuation
- Supplier and customer master data
- Barcode scanning in the entry forms
- Email or chat notification for low stock
- TLS and LAN deployment profile
- Scheduled automatic backups
