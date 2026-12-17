# Changelog

All notable changes to this project are documented here
(Keep a Changelog format, date version until 1.0.0).

## Unreleased

### 2026-12-17 — Item photos (post v1.0.0)
- Optional photo per item, shown as a thumbnail in the item list and on
  the detail page, picked in "Tambah/Ubah Barang" with live preview.
  `PUT/GET/DELETE /api/v1/items/{id}/photo` (manage/view permissions
  respectively; base64 JSON body, server sniffs magic bytes and rejects
  non-images, type lies, >700 KB and invalid base64 with the 400
  envelope; ETag + private cache). Frontend downscales to
  JPEG-1024px via canvas before upload, so photos also fit the proxy's
  1 MB request-size limit.
- Storage: new `item_photos` table (migration `0007_item_photos`,
  bytea, CASCADE with the item) — photos are inside the database, so
  `scripts/backup.sh`/`restore.sh` cover them with no ops change.
  `ItemOut.has_photo` added (list query joins the photo row; no N+1).
  Photo set/delete recorded in `audit_logs` (FR-AUD-01).
- Verified: backend 127/127 (4 new photo tests incl. RBAC, sniffing,
  replace, cascade) + ruff + mypy; frontend lint/tsc/24 tests/build +
  full E2E suite re-run green; live UI smoke uploaded a real image
  through the form and it renders on the detail page and as a list
  thumbnail (data: URLs — blob: URLs are broken in headless Chromium on
  this host); `item_photos` confirmed present in a fresh pg_dump TOC.

### 2026-12-17 — Username policy relaxed (post v1.0.0)
- "Tambah Pengguna" no longer rejects usernames for character-class
  reasons: `UserCreate.username` drops the `^[a-z0-9][a-z0-9._-]{2,49}$`
  pattern for free text 1-50 chars with surrounding whitespace stripped
  (stricter rules stay: unique case-insensitively via the citext column,
  length bounded by the DB column). Frontend schema mirrors it
  (required + max 50, trimmed); the `usernamePattern` locale string is
  removed; user guide updated. Regression test
  `test_username_is_free_text` covers create-with-spaces/mixed-case,
  trim, 409 on case-duplicate, and login with the stored name
  (backend 123/123). Live: API smoke + UI smoke on the rebuilt stack
  created "Rudi Opsi Baru" with zero validation errors; both smoke
  users left deactivated (no user-delete route by design).

### 2026-12-17 — Phase 8: hardening & release (T-801..T-808)
- Playwright E2E suite (`frontend/e2e/inventory.spec.ts`, T-801): 11 serial
  tests over REQUIREMENTS §9 flows — login, category/item creation, stock-in,
  stock-out with live availability, insufficient-stock race guard (form kept
  open while the balance is drained via `POST /api/v1/transactions/stock-out`,
  FR-TRX-04), void with mandatory reason, low-stock screen, xlsx export
  download, viewer deep-link 403 + Users-menu absence, logout (FR-AUTH-05,
  FR-PERM-02). Verified twice green: dev stack and the T-808 clean-tree run.
  `bash e2e/setup-user.sh` bootstraps throwaway e2e-admin/e2e-viewer with
  gitignored creds (`frontend/e2e/.e2e-creds.json`).
- Security review vs §8 (`docs/security-review.md`, T-802): every control
  checked against code and/or live — headers (CSP/nosniff/DENY/same-origin/
  Permissions-Policy, server_tokens off), auth rate limit (6×401 then 503 on
  a burst), rotation+reuse-revoke, lockout, deny-by-default route walk,
  export sanitising, no XSS sinks, redacted logging; found+fixed nginx
  rootfs/root issues (see T-804).
- Dependency audit (T-803): `npm audit` 0 vulnerabilities; `pip-audit`
  against the production container's installed set (51 packages) — no known
  vulnerabilities; images pinned to exact patch versions (postgres
  16.16-alpine, python 3.12.16-slim, node 22.24.0-alpine,
  nginx 1.27.5-alpine).
- Container hardening verified against the PRODUCTION render (`docker
  compose -f docker-compose.yml config`) and live `docker inspect` (T-804):
  nginx non-root 101:101, backend/nginx/migrate read-only rootfs,
  `cap_drop: ALL`, `no-new-privileges`, tmpfs `/tmp`; only 127.0.0.1:8080
  published; db confined to internal network (NFR-05).
- Backup/restore (T-805, NFR-06): `scripts/backup.sh` (pg_dump -Fc, TOC
  verification, sha256 sidecar); `scripts/restore.sh` defaults to a
  throwaway-project fresh-volume restore with per-table row-count comparison
  against the live stack, `--into-stack` behind explicit confirmation.
  Tested live: 988 KB dump, restore OK, all six compared tables matched.
- Performance on the volume data set (T-806, NFR-02): 5,071 items / 10,122
  transactions / 41,953 lines / 13,305 stock levels — every read endpoint
  p95 ≤ 226 ms (budget 500 ms); EXPLAIN shows transaction listing on
  `ix_trx_date` (0.4 ms), item search 16 ms, low-stock aggregate 15 ms —
  no additional indexes needed at this volume.
- Documentation (T-807, FR-DOC-01): README rewritten (requirements, install,
  `.env` reference, commands, upgrade, development, layout, security notes);
  `docs/operations.md` (backup, restore + quarterly fresh-volume test, admin
  password recovery, account unlock, logs/health/audit, cron example,
  troubleshooting table, security posture); `docs/user-guide.md` (per-menu
  walkthrough, role matrix, daily workflow, v1 non-goals).
- Clean-tree release run (T-808): pristine content tree → full
  `docker compose -f docker-compose.yml up -d --build` on a fresh volume
  (migrate+seed bootstrap, health/ready at head, served bundle matches the
  host build) → all suites green from the clone: backend 122/122, frontend
  24/24 + lint + tsc + build, E2E 11/11.
- Remaining for release close-out (T-809): commit, CHANGELOG, tag v1.0.0
  (M4).

### 2026-12-16 — Phase 7: frontend feature screens (T-701..T-717)
- Master data screens (T-701, T-702): Categories and Warehouses —
  DataTable + create/edit modal (RHF + Zod mirroring server patterns),
  deactivate/activate (FR-CAT-02, FR-WH-02), delete with 409→"deactivate
  instead" guard (FR-CAT-03, FR-WH-03); warehouse detail shows that
  warehouse's stock grid + scoped export (FR-WH-04).
- Items (T-703..T-705): list with search (SKU/name/barcode), category/
  active/low-stock filters synced to the URL, export honouring filters
  (FR-ITEM-02, FR-EXP-01); create/edit form with server field-error
  mapping incl. the SKU-locked hint (FR-ITEM-01/06); detail shows stock
  per warehouse, recent movements and a stock-card tab with date/
  warehouse filters and stock-card export (FR-ITEM-03, FR-HIST-03,
  FR-EXP-05), plus deactivate/delete actions (FR-ITEM-04/05).
- Stock forms (T-706, T-707): shared StockFormPage — header + line grid
  reusing ItemSelect/QuantityInput, idempotency key minted once per form
  session and replayed on retry (FR-TRX-09), future dates blocked
  (FR-TRX-06), duplicate/incomplete-line checks (FR-TRX-05); OUT shows
  live availability per line and maps INSUFFICIENT_STOCK details to an
  alert naming item + available qty (FR-TRX-04, FR-TRX-10).
- History (T-708, T-709): transaction list with type/warehouse/status/
  date-range/search URL filters, export disabled without a date range
  (FR-HIST-01, FR-EXP-03); detail with lines, void info, and the
  reason-mandatory void dialog (FR-TRX-08).
- Stock screens (T-710, T-711): current-stock grid with filters/export
  (FR-EXP-02); low-stock screen with shortage column (sortable) and
  category filter (FR-ALERT-02/04); badge count invalidates after every
  post/void (FR-ALERT-03).
- Dashboard (T-712): summary cards, 30-day in/out chart, latest-10
  transactions, top-10 low-stock and warehouse/category distribution
  bars — hand-rolled SVG (no chart dependency) (FR-DASH-01..05).
- Admin (T-713..T-716): users table with create/edit drawer, reset
  password, activate/deactivate (self-edit guarded); roles list + 16-code
  permission matrix (Admin immutable, system hint); audit browser with
  user/action/entity/date filters and JSON changes popover (FR-AUD-02);
  profile page with own permissions and change-password form.
- Backend contract fixes found by wiring screens: _Ser models emitted
  untyped JSON-schema properties (a "*" field_serializer erases types) —
  __get_pydantic_json_schema__ now restores string/integer/date/array/
  $ref types so openapi-typescript produces real types (0 unknown
  response fields; docs/openapi.json, schema.d.ts, docs/api.md
  regenerated). /stock/low gained total_stock/shortage sort aliases.
- Tests (T-717): 5 new vitest cases — Stock Out form posts
  Idempotency-Key + fixed-point quantities, reuses the same key across
  retries, renders the per-line shortage alert, blocks incomplete
  header; ItemsPage hides create/export/edit affordances for view-only
  users and shows them when granted. Full suite 24/24 (3× consecutive
  runs), frontend lint/typecheck/build clean; backend 122/122 with
  ruff/format/mypy clean.
- Live smoke on the rebuilt stack (:8080, volume data set): dashboard
  cards 4.911/8/393/93 + SVG chart + distribution bars render; items
  list→detail→stock-card tab; stock-out over-issue blocked with
  "Tersedia: 0" alert (FR-TRX-04/10); real stock-in posted as
  IN-20261216-0001 → auto-redirect to detail → void via reason dialog
  → status Dibatalkan with reason/timestamp; transactions/stock/
  low-stock/categories/warehouses/users/roles/audit/profile all render
  with server data; audit log captured the smoke's own post+void.
  nginx/Dockerfile npm ci hardened with cache mount + retry flags after
  registry ECONNRESET broke two image builds.

### 2026-12-16 — Phase 6: frontend foundation
- Stack installed and configured (T-601): Ant Design 6, React Router 7,
  TanStack Query 5, React Hook Form 7 + Zod 4 with @hookform/resolvers 7,
  Axios; vitest bumped to 5 to clear two critical advisories (tinypool) —
  npm audit clean. Form fields go through a RhfTextField bridge
  (useController, controlled): antd v6 removed the Controller export and
  the uncontrolled `register` spread silently never reached the RHF store
  in the built bundle — caught by browser smoke, locked down by a
  LoginPage wiring regression test.
- OpenAPI → TypeScript pipeline (T-602): scripts/export_openapi.sh dumps
  docs/openapi.json via app.openapi() (no DB needed); `npm run gen:api`
  regenerates src/api/generated/schema.d.ts (openapi-typescript, 39 paths).
  Hand-written api/types.ts adds PagedList + ErrorEnvelope conveniences.
- API client (T-603, src/api/client.ts): access token in memory only,
  bearer header with expiry skew, single-flight /auth/refresh on 401 with
  one replay per request (auth endpoints excluded), onUnauthenticated
  listener for session teardown, ApiError normalisation (code, status,
  fieldErrors from VALIDATION_ERROR details, request_id).
- Auth (T-604): AuthProvider (user, can(), login/logout/change-password,
  /auth/me bootstrap restores sessions via the cookie refresh), login page
  and forced change-password flow gated by RequirePasswordChange.
- Guards and status pages (T-605): RequireAuth (remembers target route),
  RequirePermission → 403 page, 404 catch-all.
- Layout (T-606): collapsible light sidebar built from one nav model
  (src/app/nav.tsx) filtered by permission; top bar with user menu and
  low-stock badge fed by /stock/low/count every 60 s.
- Shared pieces for Phase 7: DataTable (T-607 — server pagination,
  sorting, page/size/sort kept in the URL, TanStack Query with signal
  cancellation), ItemSelect, QuantityInput, ConfirmDialog, ExportButton
  (Content-Disposition download), PageHeader (T-608).
- Error handling and i18n (T-609): global ErrorBoundary, notification
  bridge (notify.ts + NotifyBridge), QueryCache/MutationCache onError,
  all UI text in src/lib/locale.ts (id-ID), antd locale id_ID.
- Routes wired in App.tsx with permission-gated placeholders per module.
- Tests (T-610): 19 new vitest cases — bearer attach, single-flight
  refresh across concurrent 401s, replay-once (no loop), session teardown,
  error envelope mapping, all three guards, and LoginPage submit wiring.
  Frontend lint, typecheck, build (vendor/antd/data chunks) clean.
- Backend test hardening: integration suites now derive "today" from
  app_timezone via _today_local() instead of the container's UTC
  date.today() — the two diverge between 00:00 and 07:00 WIB and broke
  2 date-asserting tests in that window (122/122 green after the fix).
- Live smoke on the compose stack at :8080: login → permission-filtered
  sidebar + low-stock badge, reload keeps the session via the cookie
  refresh, logout → /login and deep links bounce back; a wrong password
  renders the normalised error envelope.

### 2026-12-15 — Phase 5: dashboard and export API (M2)
- Dashboard endpoints (dashboard:view): /dashboard/summary cards,
  /dashboard/movements?days=1..90 zero-filled daily in/out series,
  /dashboard/recent-transactions (latest 10 with line aggregates and
  poster username), /dashboard/stock-distribution by warehouse and by
  category. All figures live from the ledger; nothing stored (FR-DASH-01..05).
- Excel writer service (app/services/excel.py): write-only openpyxl
  workbook, bold header with frozen A2 pane, typed number/date/bool cells
  (Decimal→float, aware datetimes normalised to naive UTC),
  formula-injection apostrophe prefix on `= + - @` strings (§8),
  Info metadata sheet (report, generation time UTC+local, user, filters,
  row count), EXPORT_MAX_ROWS cap (default 100 000) enforced as a clean
  400 EXPORT_ROW_LIMIT before any file ships (T-502, FR-EXP-06/07).
- Export endpoints (report:export AND the view permission): /exports/items,
  /exports/stock, /exports/transactions (one row per line, date range
  required), /exports/low-stock, /exports/stock-card/{item_id} — filters
  mirror their JSON list counterparts (FR-EXP-01..05).
- GET /audit-logs: paged audit browsing with user_id/action/entity_type/
  date filters, newest first (T-507, FR-AUD-02; audit:view).
- Refactor: shared reporting queries + stock-card event builder moved to
  app/services/reporting.py; /items/{id}/stock-card and api/stock/low now
  consume them (behaviour unchanged).
- Docs: every endpoint carries a summary+description; `make docs-api`
  exports OpenAPI to docs/api.md including x-permissions derived from the
  live dependency tree and fails on undocumented routes (T-510, M2).
- Tooling: `make seed-demo` / `make seed-volume` (app/seed_demo.py) build
  consistent demo/volume data (chunked inserts under psycopg's 65535-param
  limit, ledger-mirrored balance_after, negative-safe voids);
  scripts/perf_check.py measures NFR-02 latencies. On 5k items / 10k
  transactions / 41k lines: list + dashboard p95 ≤ 130 ms; 30-day
  transaction export ≈ 11 s (openpyxl-bound, under the 60 s proxy timeout).
- Test-hygiene fixture `scope` added to tests/integration/conftest.py:
  Phase 5 tests purge the rows they commit so the older global-assert
  suites stay order-independent.
- Gate: 122/122 tests green (23 new: dashboard figures vs fixtures,
  xlsx reopened and verified, sanitising, row cap, permission AND),
  ruff + mypy clean.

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
